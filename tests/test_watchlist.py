"""End-to-end watchlist checks with synthetic companies and no market requests."""

from dataclasses import replace

import pandas as pd
import pytest
from openpyxl import load_workbook
from typer.testing import CliRunner

import indiequity as ie
from indiequity import cli, screener

runner = CliRunner()


@pytest.fixture
def requests(monkeypatch, mock_indian_smallcap):
    """Keep the calculations real and record every request the feed would receive."""
    calls = []

    def fetch(symbol, **kwargs):
        calls.append(symbol)
        if symbol == "DOWN.NS":
            raise ConnectionError("Source unavailable")
        return replace(mock_indian_smallcap, symbol=symbol)

    monkeypatch.setattr(screener, "fetch_company_data", fetch)
    return calls


def test_watchlist_keeps_exchange_and_ignores_portfolio_columns(tmp_path, requests):
    source = tmp_path / "watch.csv"
    source.write_text(
        "\ufeffInstrument,Exchange,Qty,Notes\n"
        ' tcs ,NSE,10,"private, note"\n'
        "TCS.NS,,5,other\nTCS,BSE,15,x\n\nM&M,NSE,3,y\n",
        encoding="utf-8",
    )
    assert ie.read_watchlist(source) == ["TCS.NS", "TCS.BO", "M&M.NS"]
    output = tmp_path / "reports" / "check.csv"
    result = runner.invoke(
        cli.app, ["screen", "--watchlist", str(source), "-e", str(output)]
    )
    assert result.exit_code == 0, result.output
    assert requests == ["TCS.NS", "TCS.BO", "M&M.NS"]
    rows = pd.read_csv(output)
    assert rows["Symbol"].tolist() == requests
    assert rows["Period"].tolist() == ["2024-03-31"] * 3
    assert rows["Status"].tolist() == ["PASS"] * 3
    assert "private" not in output.read_text(encoding="utf-8")
    assert "Qty" not in rows.columns


def test_inline_list_keeps_errors_and_deduplicates(tmp_path, requests):
    output = tmp_path / "mixed.xlsx"
    result = runner.invoke(
        cli.app,
        [
            "screen",
            "--symbols",
            "nse:tcs,down,TCS.NS,BSE:500325, BAJAJ-AUTO",
            "--export",
            str(output),
        ],
    )
    assert result.exit_code == 0, result.output
    assert requests == ["TCS.NS", "DOWN.NS", "500325.BO", "BAJAJ-AUTO.NS"]
    rows = pd.read_excel(output, keep_default_na=False)
    assert rows["Status"].tolist() == ["PASS", "ERROR", "PASS", "PASS"]
    assert "Source unavailable" in rows.at[1, "Notes"]
    assert rows.at[1, "Period"] == ""
    assert rows.at[1, "Market Cap (₹ Cr)"] == ""


@pytest.mark.parametrize(
    "args",
    [
        ["--symbols", ""],
        ["--symbols", "TCS,,INFY"],
        ["--symbols", "ABC.US"],
        ["--symbols", "NSE:TCS.BO"],
        ["--symbols", "TCS,=1+1"],
        ["--symbols", "TCS", "--universe", "smallcap"],
        ["--demo", "--symbols", "TCS"],
        ["--preset", "high-compoundr"],
        ["--universe", "nifty5O"],
        ["--export", "unsupported.pdf"],
    ],
)
def test_input_errors_never_screen_a_default_list(args, requests):
    result = runner.invoke(cli.app, ["screen", *args])
    assert result.exit_code == 2, result.output
    assert requests == []


@pytest.mark.parametrize(
    "csv_text",
    [
        "",
        "Symbol\n",
        "Name,Quantity\nPRIVATE,20\n",
        "Symbol,Exchange\nTCS,NYSE\n",
        "Symbol,Exchange\nTCS.BO,NSE\n",
        "Symbol,Ticker\nTCS,INFY\n",
        "Symbol,Exchange\nTCS,NSE\n, BSE\n",
        "Symbol,Exchange\nTCS,NSE\nINFY\n",
        'Symbol,Exchange\n"unclosed,NSE\n',
    ],
)
def test_validate_whole_watchlist_before_fetch(csv_text, tmp_path, requests):
    source = tmp_path / "watch.csv"
    source.write_text(csv_text, encoding="utf-8")
    result = runner.invoke(cli.app, ["screen", "--watchlist", str(source)])
    assert result.exit_code == 2, result.output
    assert requests == []


def test_never_overwrite_input_file(tmp_path, requests):
    source = tmp_path / "watch.csv"
    source.write_text("Symbol\nTCS\n")
    result = runner.invoke(
        cli.app, ["screen", "--watchlist", str(source), "-e", str(source)]
    )
    assert result.exit_code == 2
    assert requests == []
    assert source.read_text() == "Symbol\nTCS\n"


def test_offline_demo_includes_decisions_and_real_excel_filters(tmp_path, requests):
    path = tmp_path / "demo.xlsx"
    result = runner.invoke(cli.app, ["screen", "--demo", "--export", str(path)])
    assert result.exit_code == 0, result.output
    assert requests == []
    assert "synthetic" in result.stdout.lower()
    df = pd.read_excel(path)
    assert df["Status"].tolist() == ["PASS", "FAIL", "MISSING"]
    assert df["Passed"].tolist() == [True, False, False]
    assert "D/E" in df.at[1, "Notes"]
    assert pd.isna(df.at[2, "D/E"])
    assert "unavailable" in df.at[2, "Notes"]
    workbook = load_workbook(path)
    sheet = workbook.worksheets[0]
    assert sheet.freeze_panes and sheet.auto_filter.ref == sheet.dimensions
    assert workbook["Screen guide"]["A1"].value
    workbook.close()


def test_no_success_when_every_lookup_fails(tmp_path, requests):
    output = tmp_path / "failed.csv"
    result = runner.invoke(cli.app, ["screen", "--symbols", "DOWN", "-e", str(output)])
    assert result.exit_code == 1
    assert pd.read_csv(output).at[0, "Status"] == "ERROR"


@pytest.mark.parametrize("debt", [None, float("nan"), float("inf"), -1.0])
def test_partial_debt_does_not_establish_a_ratio_or_ev(mock_indian_smallcap, debt):
    bs = mock_indian_smallcap.balance_sheet.drop(index="Long Term Debt")
    bs.loc["Total Debt"] = debt
    profile = replace(mock_indian_smallcap, balance_sheet=bs, raw_info={})
    ratios = ie.calculate_ratios(profile)
    assert ratios.debt_to_equity is ratios.total_debt_to_equity is None
    assert ratios.enterprise_value is ratios.ev_to_ebitda is None
    assert ie.StockScreener().screen_profiles([profile]).at[0, "Status"] == "MISSING"
    profile.raw_info["enterpriseValue"] = 16_500_000_000
    assert ie.calculate_ratios(profile).ev_to_ebitda == pytest.approx(16.5 / 2.8)


def test_zero_debt_and_complete_breakdown_are_usable(mock_indian_smallcap):
    bs = mock_indian_smallcap.balance_sheet.drop(index="Total Debt")
    profile = replace(mock_indian_smallcap, balance_sheet=bs)
    assert ie.calculate_ratios(profile).debt_to_equity == pytest.approx(1 / 3)
    bs.loc["Current Debt"] = -1
    assert ie.calculate_ratios(profile).debt_to_equity is None
    bs.loc["Long Term Debt"] = bs.loc["Current Debt"] = 0
    assert ie.calculate_ratios(profile).debt_to_equity == 0
    profile.balance_sheet = bs.drop(index=["Current Debt", "Long Term Debt"])
    profile.balance_sheet.loc["Total Debt"] = 0
    assert ie.calculate_ratios(profile).debt_to_equity == 0
    assert ie.StockScreener().screen_profiles([profile]).at[0, "Status"] == "PASS"


def test_unknown_and_failed_filters_both_explained(mock_indian_smallcap):
    profile = replace(mock_indian_smallcap, market_cap=0, current_price=0)
    profile.balance_sheet.loc["Total Debt"] = 3_001_000_000
    screen = ie.StockScreener()
    frame = screen.screen_profiles([profile, profile])
    assert list(screen.screen_profiles([]).columns) == list(frame.columns)
    assert frame["Status"].tolist() == ["FAIL", "FAIL"]
    assert "Mcap unavailable" in frame.at[0, "Notes"]
    assert "D/E > 0.50 before rounding" in frame.at[0, "Notes"]


def test_feed_text_stays_text_in_exports(tmp_path, mock_indian_smallcap):
    company = replace(mock_indian_smallcap, company_name="=1+2", sector="  @example")
    df = ie.StockScreener().screen_profiles([company])
    csv_path = ie.export_screener_to_csv(df, tmp_path / "safe.csv")
    saved = pd.read_csv(csv_path)
    assert saved.loc[0, "Company"] == "'=1+2"
    assert saved.loc[0, "Sector"] == "'  @example"
    assert df.loc[0, "Company"] == "=1+2"
    path = ie.export_screener_to_excel(df, tmp_path / "safe.xlsx")
    book = load_workbook(path)
    row = dict(zip(df.columns, book.worksheets[0][2]))
    assert row["Company"].data_type == "s" and row["Company"].value == "=1+2"
    assert row["ROE (%)"].data_type == "n"
    book.close()


def test_selected_filters_reach_the_workbook(tmp_path, requests):
    output = tmp_path / "value.xlsx"
    result = runner.invoke(
        cli.app, ["screen", "--demo", "-p", "deep-value", "-e", str(output)]
    )
    assert result.exit_code == 0, result.output
    assert requests == []
    book = load_workbook(output)
    guide = dict(book["Screen guide"].values)
    assert "EV/EBITDA ≤ 12.0x" in guide["Thresholds"]
    assert "FCF yield ≥ 4.0%" in guide["Thresholds"]
    assert "ROCE" not in guide["Thresholds"]
    book.close()


def test_missing_ebit_differs_from_reported_zero(mock_indian_smallcap):
    profile = mock_indian_smallcap
    profile.income_stmt = profile.income_stmt.drop(index=["EBIT", "Operating Income"])
    metrics = ie.calculate_ratios(profile)
    assert metrics.roce is metrics.interest_coverage is metrics.operating_margin is None
    assert metrics.ebitda is metrics.ev_to_ebitda is None
    assert ie.StockScreener().screen_profiles([profile]).at[0, "Status"] == "MISSING"
    profile.income_stmt.loc["EBIT"] = 0
    assert ie.StockScreener().screen_profiles([profile]).at[0, "Status"] == "FAIL"


def test_missing_current_liabilities_cannot_pass_roce(mock_indian_smallcap):
    profile = mock_indian_smallcap
    profile.balance_sheet = profile.balance_sheet.drop(index="Current Liabilities")
    row = ie.StockScreener().screen_profiles([profile]).iloc[0]
    assert row["Status"] == "MISSING"
    assert "ROCE unavailable" in row["Notes"]
    profile.balance_sheet.loc["Current Liabilities"] = 0
    assert ie.calculate_ratios(profile).roce == pytest.approx(0.24)


def test_documented_watchlist_and_filing_windows():
    from pathlib import Path
    from runpy import run_path

    docs = Path(__file__).resolve().parents[1] / "docs"
    assert ie.read_watchlist(docs / "watchlist.csv") == ["TCS.NS", "INFY.NS", "ITC.BO"]
    run_path(str(docs / "filing_windows.py"), run_name="__main__")
