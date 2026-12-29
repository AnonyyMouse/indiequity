"""
Command Line Interface (CLI) for indiequity using Typer and Rich.

Commands:
- indiequity quote <ticker>
- indiequity ratios <ticker> [--json]
- indiequity dupont <ticker>
- indiequity dcf <ticker> [--growth ...] [--wacc ...] [--scenarios | --reverse] [--json]
- indiequity filings [HISTORY] [--as-of ... --sources ... | --demo]
- indiequity screen [--preset ...]
- indiequity export <ticker>
- indiequity chart <ticker>
"""

import csv
import json
import math
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Annotated

import pandas as pd
import typer
from rich import print as rprint
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text

from indiequity.charts import plot_dcf_waterfall, plot_dupont_5stage
from indiequity.config import (
    CRORE_DIVISOR,
    DEFAULT_TERMINAL_GROWTH_RATE,
    format_crores,
    format_percentage,
    format_share_price,
)
from indiequity.data import FinancialProfile, fetch_company_data
from indiequity.dcf import (
    ForecastAssumptions,
    calculate_dcf,
    calculate_residual_income_valuation,
    reverse_dcf,
    run_scenario_analysis,
)
from indiequity.dupont import decompose_dupont_3stage, decompose_dupont_5stage
from indiequity.export import (
    export_screener_to_csv,
    export_screener_to_excel,
    export_to_excel,
)
from indiequity.filings import _read_events, demo_filings, filings_asof
from indiequity.json_output import report_json
from indiequity.ratios import calculate_ratios
from indiequity.screener import (
    NIFTY_50_TICKERS,
    NIFTY_SMALLCAP_PRESET,
    SCREEN_PRESETS,
    StockScreener,
    preset_summary,
)
from indiequity.watchlist import parse_symbols, read_watchlist

app = typer.Typer(
    name="indiequity",
    help="Indian Equity Research Toolkit for fundamental analysis, DuPont, screening, and DCF valuation.",
    add_completion=False,
)
console = Console()


def version_callback(value: bool):
    """Callback to print version and exit."""
    if value:
        import indiequity
        rprint(f"[bold cyan]indiequity[/bold cyan] version [bold green]{indiequity.__version__}[/bold green]")
        raise typer.Exit()


@app.callback()
def main(
    version: bool | None = typer.Option(
        None,
        "--version",
        "-v",
        help="Show indiequity version and exit.",
        callback=version_callback,
        is_eager=True,
    ),
):
    """Indian Equity Research Toolkit for fundamental analysis, DuPont, screening, and DCF valuation."""


@app.command()
def quote(symbol: str = typer.Argument(..., help="NSE or BSE stock ticker (e.g. 'TATAMOTORS' or 'ITC')")):
    """Display quick market profile and key figures for an Indian stock."""
    with _analysis(symbol, False) as profile:
        ratios = calculate_ratios(profile)

    content = f"""[bold white]Company:[/bold white] {profile.company_name} ({profile.symbol})
[bold white]Sector / Industry:[/bold white] {profile.sector} | {profile.industry}
[bold white]Current Share Price:[/bold white] {format_share_price(profile.current_price)}
[bold white]Market Capitalization:[/bold white] {format_crores(ratios.market_cap)}
[bold white]Enterprise Value:[/bold white] {format_crores(ratios.enterprise_value)}
[bold white]Beta:[/bold white] {profile.beta if profile.beta is not None else 'N/A'}
[bold white]ROE / ROCE / ROIC:[/bold white] {format_percentage(ratios.roe)} / {format_percentage(ratios.roce)} / {format_percentage(ratios.roic)}
[bold white]Debt to Equity:[/bold white] {f'{ratios.debt_to_equity:.2f}' if ratios.debt_to_equity is not None else 'N/A'} (Total with Leases: {f'{ratios.total_debt_to_equity:.2f}' if ratios.total_debt_to_equity is not None else 'N/A'})
[bold white]Free Cash Flow (Reported):[/bold white] {format_crores(ratios.free_cash_flow_reported)}"""

    console.print(Panel(content, title=f"[bold green]🇮🇳 {profile.symbol} Profile[/bold green]", border_style="cyan"))


@contextmanager
def _analysis(symbol: str, as_json: bool) -> Iterator[FinancialProfile]:
    """Keep progress and errors off stdout when a script requests JSON."""
    status = nullcontext() if as_json else console.status(f"Analyzing {symbol}...")
    try:
        with status:
            profile = fetch_company_data(symbol)
            if profile.income_stmt.empty or profile.balance_sheet.empty:
                raise ValueError(f"Missing income statement or balance sheet for {symbol}.")
            profile = profile.aligned()
            yield profile
        if not as_json:
            for warning in profile.data_quality_warnings:
                typer.echo(f"Warning: {warning}", err=True)
    except (ValueError, OSError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(code=1) from exc


@app.command()
def ratios(
    symbol: str = typer.Argument(..., help="Stock ticker symbol"),
    as_json: bool = typer.Option(False, "--json", help="Write one JSON object to stdout."),
):
    """Compute and display comprehensive fundamental financial ratios."""
    with _analysis(symbol, as_json) as profile:
        r = calculate_ratios(profile)
    if as_json:
        typer.echo(report_json(profile, "ratios", r))
        return

    for warning in r.warnings:
        if warning not in profile.data_quality_warnings:
            typer.echo(f"Warning: {warning}", err=True)
    table = Table(title=f"Fundamental Ratios: {profile.company_name} ({profile.symbol})", show_header=True, header_style="bold magenta")
    table.add_column("Financial Metric", style="cyan")
    table.add_column("Value (Indian Reporting)", style="bold white", justify="right")
    table.add_column("Benchmark / Standard", style="dim")

    table.add_row("Return on Invested Capital (ROIC)", format_percentage(r.roic), "> 15.0% (Economic Value Added)")
    table.add_row("Return on Capital Employed (ROCE)", format_percentage(r.roce), "> 18.0% (Quality Compounder)")
    table.add_row("Return on Equity (ROE)", format_percentage(r.roe), "> 15.0% (Shareholder profitability)")
    table.add_row("Interest-Bearing Debt to Equity", f"{r.debt_to_equity:.2f}" if r.debt_to_equity is not None else "N/A", "< 0.50 (Conservative leverage)")
    table.add_row("Total Debt + Leases to Equity", f"{r.total_debt_to_equity:.2f}" if r.total_debt_to_equity is not None else "N/A", "Includes lease obligations")
    table.add_row("Interest Coverage Ratio", f"{r.interest_coverage:.1f}x" if r.interest_coverage is not None else "N/A", "> 3.0x (Solvency buffer)")
    table.add_row("Operating Working Capital (NWC)", format_crores(r.working_capital.operating_nwc), "Excludes cash and borrowings")
    table.add_row("Change in Operating NWC (ΔNWC)", format_crores(r.working_capital.change_in_operating_nwc), "Annual cash outflow into working capital")
    table.add_row("Free Cash Flow Yield", format_percentage(r.fcf_yield), "> 3.0% (Strong cash generation)")
    table.add_row("EV / EBITDA", f"{r.ev_to_ebitda:.2f}x" if r.ev_to_ebitda is not None else "N/A", "< 15.0x (Reasonable multiple)")
    table.add_row("Operating Profit Margin", format_percentage(r.operating_margin), "Core business pricing power")
    table.add_row("Net Profit Margin", format_percentage(r.net_profit_margin), "Net margin after taxes & interest")

    console.print(table)


@app.command()
def dupont(
    symbol: str = typer.Argument(..., help="Stock ticker symbol"),
    stages: int = typer.Option(5, "--stages", "-s", help="DuPont stages (3 or 5)"),
):
    """Decompose Return on Equity (ROE) into operational efficiency, turnover, and leverage."""
    with _analysis(symbol, False) as profile:
        if stages == 3:
            d3 = decompose_dupont_3stage(profile)
        else:
            d5 = decompose_dupont_5stage(profile)

    if stages == 3:
        table = Table(title=f"3-Stage DuPont ROE Decomposition: {profile.symbol}", header_style="bold blue")
        table.add_column("DuPont Stage", style="cyan")
        table.add_column("Formula", style="dim")
        table.add_column("Value", style="bold green", justify="right")

        table.add_row("1. Net Profit Margin", "Net Income / Revenue", format_percentage(d3.net_profit_margin))
        table.add_row("2. Asset Turnover", "Revenue / Total Assets", f"{d3.asset_turnover:.2f}x")
        table.add_row("3. Equity Multiplier", "Total Assets / Total Equity", f"{d3.equity_multiplier:.2f}x")
        table.add_row("Resulting Calculated ROE", "Product of (1 x 2 x 3)", format_percentage(d3.calculated_roe))
        console.print(table)
        console.print(f"[bold yellow]Diagnosis:[/bold yellow] {d3.interpretation}")
    else:
        table = Table(title=f"5-Stage DuPont ROE Decomposition: {profile.symbol}", header_style="bold blue")
        table.add_column("DuPont Factor", style="cyan")
        table.add_column("Definition", style="dim")
        table.add_column("Multiplier / %", style="bold green", justify="right")

        table.add_row("1. Tax Burden", "Net Income / EBT (Tax efficiency)", f"{d5.tax_burden:.2f}x")
        table.add_row("2. Interest Burden", "EBT / EBIT (Interest drag)", f"{d5.interest_burden:.2f}x")
        table.add_row("3. Operating Margin", "EBIT / Revenue (Pricing power)", format_percentage(d5.operating_margin))
        table.add_row("4. Asset Turnover", "Revenue / Total Assets (Asset velocity)", f"{d5.asset_turnover:.2f}x")
        table.add_row("5. Financial Leverage", "Total Assets / Total Equity (Leverage)", f"{d5.equity_multiplier:.2f}x")
        table.add_row("Resulting Calculated ROE", "Product of 5 factors", format_percentage(d5.calculated_roe))
        console.print(table)
        console.print(f"[bold yellow]Diagnosis:[/bold yellow] {d5.interpretation}")


@app.command()
def dcf(
    symbol: str = typer.Argument(..., help="Stock ticker symbol"),
    growth: float | None = typer.Option(None, "--growth", "-g", help="Annual growth rate (e.g. 0.12 for 12%)"),
    wacc: float | None = typer.Option(None, "--wacc", "-w", help="Discount rate override (e.g. 0.12 for 12%)"),
    terminal_growth: float = typer.Option(DEFAULT_TERMINAL_GROWTH_RATE, "--terminal-growth", "-t", help="Perpetual growth rate"),
    years: int = typer.Option(5, "--years", "-y", help="Forecast years (5 or 10)"),
    scenarios: bool = typer.Option(False, "--scenarios", help="Run Bear, Base, and Bull valuation scenarios"),
    reverse: bool = typer.Option(False, "--reverse", help="Run Reverse DCF solving for market-implied growth"),
    as_json: bool = typer.Option(False, "--json", help="Write one JSON object to stdout."),
):
    """Run discounted cash flow or the residual income model for lenders."""
    if reverse and scenarios:
        raise typer.BadParameter("Choose either --reverse or --scenarios.")
    if years not in (5, 10):
        raise typer.BadParameter("--years must be 5 or 10.")
    if any(v is not None and not math.isfinite(v) for v in (growth, wacc, terminal_growth)):
        raise typer.BadParameter("Growth and discount rates must be finite.")
    if (reverse or scenarios) and years != 5:
        raise typer.BadParameter("Reverse and scenario analyses use five years.")
    if reverse and growth is not None:
        raise typer.BadParameter("--reverse solves for growth. Omit --growth.")
    if scenarios and (wacc is not None or terminal_growth != DEFAULT_TERMINAL_GROWTH_RATE):
        raise typer.BadParameter("--scenarios sets its own WACC and terminal growth.")

    with _analysis(symbol, as_json) as profile:
        if profile.is_financial_institution():
            if reverse or scenarios or growth is not None or wacc is not None:
                raise typer.BadParameter(
                    "Lenders use residual income. Omit --reverse, --scenarios, --growth and --wacc."
                )
            mode = "residual_income"
            result = calculate_residual_income_valuation(
                profile, forecast_years=years, terminal_growth_rate=terminal_growth
            )
        elif reverse:
            mode = "reverse"
            result = reverse_dcf(profile, wacc=wacc, terminal_growth_rate=terminal_growth)
        elif scenarios:
            mode = "scenarios"
            result = run_scenario_analysis(profile, base_growth=growth)
        else:
            mode = "dcf"
            assumptions = ForecastAssumptions(
                forecast_years=years,
                revenue_growth_rates=[growth] * years if growth is not None else None,
                wacc_override=wacc,
                terminal_growth_rate=terminal_growth,
            )
            result = calculate_dcf(profile, forecast_years=years, assumptions=assumptions)

    if as_json:
        typer.echo(report_json(profile, mode, result))
        return

    if mode == "residual_income":
        console.print(f"[bold yellow]⚠️ {profile.company_name} is a Financial Institution ({profile.sector} / {profile.industry}).[/bold yellow]")
        console.print("[dim]Industrial FCFF/WACC DCF cannot be applied to banks/NBFCs because debt is operating funding. Running Residual Income Model (RIM)...[/dim]")
        rim = result

        table = Table(title=f"Residual Income Valuation: {profile.company_name} ({profile.symbol})", header_style="bold blue")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="bold white", justify="right")
        table.add_row("Current Share Price", f"₹{rim.current_share_price:,.2f}")
        table.add_row("Book Value per Share", f"₹{rim.book_value_per_share:,.2f}")
        table.add_row("Normalized ROE", format_percentage(rim.normalized_roe))
        table.add_row("Cost of Equity (Ke)", format_percentage(rim.cost_of_equity))
        table.add_row("Sustainable Growth (g)", format_percentage(rim.sustainable_growth_rate))
        table.add_row("Justified P/B Multiple", f"{rim.justified_pb_ratio:.2f}x")
        table.add_row("Justified Share Price", f"₹{rim.justified_price_per_share:,.2f}")
        table.add_row("Intrinsic Value (RIM)", f"₹{rim.intrinsic_value_per_share:,.2f}")
        table.add_row("Margin of Safety", f"{rim.margin_of_safety_pct * 100:+.1f}%")
        console.print(table)
        return

    if mode == "reverse":
        res = result
        rev_table = Table(title=f"Reverse DCF: Market-Implied Expectations for {profile.symbol}", header_style="bold magenta")
        rev_table.add_column("Metric", style="cyan")
        rev_table.add_column("Value", style="bold white", justify="right")
        rev_table.add_row("Current Market Price", f"₹{res['market_price']:,.2f}")
        rev_table.add_row("Implied 5-Year Revenue CAGR", str(res["implied_5y_cagr_pct"]))
        rev_table.add_row("Market Expectation Assessment", str(res["market_expectation_assessment"]))
        console.print(rev_table)
        return

    if mode == "scenarios":
        scen_results = result
        s_table = Table(title=f"Scenario Valuation Analysis: {profile.symbol}", header_style="bold green")
        s_table.add_column("Scenario", style="bold cyan")
        s_table.add_column("WACC", justify="right")
        s_table.add_column("Term Growth (g)", justify="right")
        s_table.add_column("Intrinsic Value (₹)", justify="right", style="bold white")
        s_table.add_column("Current Price (₹)", justify="right")
        s_table.add_column("Margin of Safety", justify="right")

        for name, r in scen_results.items():
            col = "green" if r.bridge.margin_of_safety_pct >= 0 else "red"
            s_table.add_row(
                name,
                format_percentage(r.wacc),
                format_percentage(r.terminal_growth_rate),
                f"₹{r.bridge.intrinsic_value_per_share:,.2f}",
                f"₹{r.bridge.current_share_price:,.2f}",
                f"[{col}]{r.bridge.margin_of_safety_pct * 100:+.1f}%[/{col}]",
            )
        console.print(s_table)
        return

    res = result
    # 1. Forecast Schedule Table
    f_table = Table(title=f"{years}-Year Explicit Financial Forecasts: {profile.symbol}", header_style="bold cyan")
    f_table.add_column("Year", justify="center")
    f_table.add_column("Rev Growth", justify="right")
    f_table.add_column("Revenue (₹ Cr)", justify="right")
    f_table.add_column("EBIT Margin", justify="right")
    f_table.add_column("NOPAT (₹ Cr)", justify="right")
    f_table.add_column("CapEx (₹ Cr)", justify="right")
    f_table.add_column("ΔNWC (₹ Cr)", justify="right")
    f_table.add_column("FCFF (₹ Cr)", justify="right", style="bold white")
    f_table.add_column("PV FCFF (₹ Cr)", justify="right")

    for f in res.annual_forecasts:
        f_table.add_row(
            f"Yr {f.year}",
            f"{f.revenue_growth * 100:.1f}%",
            f"₹{f.revenue / CRORE_DIVISOR:,.1f}",
            f"{f.operating_margin * 100:.1f}%",
            f"₹{f.nopat / CRORE_DIVISOR:,.1f}",
            f"₹{f.capex / CRORE_DIVISOR:,.1f}",
            f"₹{f.change_in_nwc / CRORE_DIVISOR:,.1f}",
            f"₹{f.fcff / CRORE_DIVISOR:,.1f}",
            f"₹{f.pv_fcff / CRORE_DIVISOR:,.1f}",
        )
    console.print(f_table)

    # 2. Enterprise-to-Equity Bridge
    b = res.bridge
    b_table = Table(title=f"Enterprise Value to Equity Value Bridge: {profile.company_name} ({profile.symbol})", header_style="bold green")
    b_table.add_column("Valuation Bridge Component", style="cyan")
    b_table.add_column("Value (₹ Cr / ₹ Per Share)", style="bold white", justify="right")

    b_table.add_row("Present Value of Explicit Forecasts", format_crores(b.sum_pv_fcff))
    b_table.add_row(f"Present Value of Terminal Value ({b.terminal_value_pct_of_ev * 100:.1f}% of EV)", format_crores(b.pv_terminal_value))
    b_table.add_row("Implied Enterprise Value", format_crores(b.enterprise_value))
    b_table.add_row("(+) Total Liquid Cash & Short-Term Investments", format_crores(b.total_liquid_assets))
    b_table.add_row("(-) Total Interest-Bearing Debt", format_crores(-b.total_interest_bearing_debt))
    b_table.add_row("(-) Capital Lease Obligations", format_crores(-b.lease_liabilities))
    b_table.add_row("(-) Non-Controlling (Minority) Interest", format_crores(-b.minority_interest))
    b_table.add_row("Implied Equity Value", format_crores(b.implied_equity_value))
    b_table.add_row("Diluted Shares Outstanding", f"{b.diluted_shares / 10_000_000:,.2f} Cr shares")
    b_table.add_row("---", "---")
    b_table.add_row("[bold]Intrinsic Value per Share[/bold]", f"[bold yellow]₹{b.intrinsic_value_per_share:,.2f}[/bold yellow]")
    b_table.add_row("Current Share Price", f"₹{b.current_share_price:,.2f}")
    upside_color = "green" if b.margin_of_safety_pct >= 0 else "red"
    b_table.add_row("Margin of Safety (Implied Upside/Downside)", f"[{upside_color}]{b.margin_of_safety_pct * 100:+.1f}%[/{upside_color}]")
    console.print(b_table)

    # 3. Sensitivity Matrix
    sens_table = Table(title="2D Sensitivity Matrix: Intrinsic Value per Share (₹)", header_style="bold magenta")
    sens_table.add_column("WACC \\ g", style="bold cyan")
    for col in res.sensitivity_table.columns:
        sens_table.add_column(str(col), justify="right")

    for idx, row in res.sensitivity_table.iterrows():
        row_vals = [f"₹{v:,.2f}" if str(v) != "nan" else "N/A" for v in row]
        sens_table.add_row(str(idx), *row_vals)

    console.print(sens_table)

    for w in res.warnings:
        if w not in profile.data_quality_warnings:
            console.print(f"[bold yellow]⚠️ Note:[/bold yellow] [dim]{w}[/dim]")


@app.command()
def filings(
    history: Annotated[
        Path | None, typer.Argument(help="Local CSV of versioned filing receipts.")
    ] = None,
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Inclusive cutoff with UTC offset.")
    ] = None,
    sources: Annotated[
        str | None, typer.Option("--sources", help="Comma-separated feed names.")
    ] = None,
    demo: bool = typer.Option(False, "--demo", help="Replay synthetic NSE/BSE receipts."),
):
    """Print a filing snapshot as a JSON array, preserving CSV values as text."""
    if (history is None) != demo:
        raise typer.BadParameter("Supply one CSV file or use --demo.")
    if demo:
        if as_of is None:
            as_of = "2026-05-21T09:15:00+05:30"
        if sources is None:
            sources = "NSE,BSE"
    elif as_of is None or sources is None:
        raise typer.BadParameter("A CSV requires both --as-of and --sources.")
    try:
        if history is None:
            events = demo_filings()
        else:
            with history.open(encoding="utf-8-sig", newline="") as stream:
                events = _read_events(stream)
        snapshot = filings_asof(
            events, as_of, sources=[part.strip() for part in sources.split(",")]
        )
    except (csv.Error, ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc

    typer.echo(json.dumps(snapshot.to_dict("records"), ensure_ascii=False))


@app.command()
def screen(
    universe: str | None = typer.Option(
        None, "--universe", "-u", help="Example lists: smallcap (default) or nifty50."
    ),
    preset: str = typer.Option(
        "quality-smallcap",
        "--preset",
        "-p",
        help="quality-smallcap, deep-value or high-compounder.",
    ),
    symbols: str | None = typer.Option(
        None, "--symbols", "-s", help="Comma-separated symbols such as TCS,INFY,ITC.BO."
    ),
    watchlist: Annotated[
        Path | None,
        typer.Option(
            "--watchlist", "-w", help="UTF-8 CSV with Symbol and optional Exchange."
        ),
    ] = None,
    demo: bool = typer.Option(
        False,
        "--demo",
        help="Try three synthetic companies without a network connection.",
    ),
    export: Annotated[
        Path | None,
        typer.Option("--export", "-e", help="Save every result to .xlsx or .csv."),
    ] = None,
):
    """Screen your watchlist and see why each company passed or was excluded."""
    lists = {"smallcap": NIFTY_SMALLCAP_PRESET, "nifty50": NIFTY_50_TICKERS}
    preset = preset.strip().lower()
    if preset not in SCREEN_PRESETS:
        raise typer.BadParameter(
            "Choose " + ", ".join(SCREEN_PRESETS), param_hint="--preset"
        )
    if sum(x is not None for x in (universe, symbols, watchlist)) + demo > 1:
        raise typer.BadParameter(
            "Choose only one of --symbols, --watchlist, --demo or --universe."
        )
    if export and export.suffix.lower() not in {".xlsx", ".csv"}:
        raise typer.BadParameter("Use an .xlsx or .csv file.", param_hint="--export")
    try:
        if watchlist is not None:
            if export and export.exists() and watchlist.samefile(export):
                raise ValueError(
                    "Choose an export path different from the input watchlist."
                )
            tickers = read_watchlist(watchlist)
        elif symbols is not None:
            tickers = parse_symbols(symbols)
        else:
            key = "smallcap" if universe is None else universe.strip().lower()
            if key not in lists:
                raise ValueError("Choose smallcap or nifty50 for --universe.")
            tickers = lists[key]
    except (ValueError, OSError) as exc:
        raise typer.BadParameter(str(exc)) from exc

    screener = StockScreener(criteria=SCREEN_PRESETS[preset])
    if demo:
        from indiequity.demo import demo_profiles

        console.print(
            "Offline demo · synthetic companies · amounts in INR", style="cyan"
        )
        df = screener.screen_profiles(demo_profiles())
    else:
        with Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            console=console,
            transient=True,
        ) as progress:
            task = progress.add_task("Loading statements", total=len(tickers))

            def on_progress(cur: int, total: int, sym: str) -> None:
                progress.update(
                    task, description=f"{sym} ({cur}/{total})", completed=cur - 1
                )

            df = screener.screen(tickers, progress_callback=on_progress)

    _show_screen(df, preset)
    if export:
        try:
            if export.suffix.lower() == ".csv":
                export_screener_to_csv(df, str(export))
            else:
                export_screener_to_excel(df, str(export), preset=preset, demo=demo)
        except (ValueError, OSError) as exc:
            typer.echo(f"Could not write {export}: {exc}", err=True)
            raise typer.Exit(1) from exc
        console.print(f"Saved {export}", markup=False)
    if df.empty or df["Status"].eq("ERROR").all():
        typer.echo("No company could be evaluated. See the errors above.", err=True)
        raise typer.Exit(1)


def _show_screen(df: pd.DataFrame, preset: str) -> None:
    """Keep decisions, reasons and reporting dates visible in a narrow terminal."""
    styles = {"PASS": "green", "FAIL": "red", "MISSING": "yellow", "ERROR": "magenta"}
    compact = console.width < 112
    console.print(preset_summary(preset), style="dim")
    table = Table(
        title=f"indiequity · {preset}", header_style="bold cyan", show_lines=not compact
    )
    table.add_column("Symbol", style="bold", max_width=18, overflow="fold")
    table.add_column("Status", no_wrap=True)
    table.add_column("Period", no_wrap=True)
    table.add_column("Mcap (₹ Cr)", justify="right", no_wrap=True)
    table.add_column("D/E", justify="right", no_wrap=True)
    table.add_column("ROCE", justify="right", no_wrap=True)
    if not compact:
        table.add_column("Notes", ratio=1)
    details = []
    for _, row in df.iterrows():
        status = row["Status"]
        de = f"{row['D/E']:.2f}" if pd.notna(row["D/E"]) else "N/A"
        roce = f"{row['ROCE (%)']:.1f}%" if pd.notna(row["ROCE (%)"]) else "N/A"
        period = row["Period"] if pd.notna(row["Period"]) else "N/A"
        value = row["Market Cap (₹ Cr)"]
        cap = f"{value:,.1f}" if pd.notna(value) else "N/A"
        cells = [
            Text(str(row["Symbol"])),
            Text(status, style=styles[status]),
            period,
            cap,
            de,
            roce,
        ]
        if not compact:
            cells.append(Text(str(row["Notes"])))
        elif row["Notes"] != "Meets all criteria":
            details.append(
                Text.assemble((str(row["Symbol"]), "bold"), "  ", str(row["Notes"]))
            )
        table.add_row(*cells)
    console.print(table)
    for note in details:
        console.print(note)
    counts = df["Status"].value_counts()
    console.print("  ·  ".join(f"{label} {counts.get(label, 0)}" for label in styles))


@app.command()
def export(
    symbol: str = typer.Argument(..., help="Stock ticker symbol"),
    output: str = typer.Option(
        "research_report.xlsx", "--output", "-o", help="Output .xlsx file path"
    ),
):
    """Export complete equity research analysis into a formatted Excel workbook."""
    with _analysis(symbol, False) as profile:
        r = calculate_ratios(profile)
        d3 = decompose_dupont_3stage(profile)
        d5 = decompose_dupont_5stage(profile)
        dcf_res = calculate_dcf(profile) if not profile.is_financial_institution() else None
        path = export_to_excel(profile, r, d3, d5, dcf_res, output)

    console.print(f"[bold green]✅ Research report successfully exported to:[/bold green] [bold cyan]{path}[/bold cyan]")


@app.command()
def chart(
    symbol: str = typer.Argument(..., help="Stock ticker symbol"),
    chart_type: str = typer.Option("dcf", "--type", "-t", help="'dcf' or 'dupont'"),
    output: str = typer.Option("chart.png", "--output", "-o", help="Output PNG path"),
):
    """Generate and save publication-grade financial charts."""
    with _analysis(symbol, False) as profile:
        if chart_type.lower() == "dupont":
            d5 = decompose_dupont_5stage(profile)
            plot_dupont_5stage(d5, save_path=output)
        else:
            if profile.is_financial_institution():
                console.print("[bold red]Cannot render industrial DCF chart for financial institution.[/bold red]")
                return
            dcf_res = calculate_dcf(profile)
            plot_dcf_waterfall(dcf_res, save_path=output)

    console.print(f"[bold green]✅ Chart successfully saved to:[/bold green] [bold cyan]{output}[/bold cyan]")


if __name__ == "__main__":
    app()
