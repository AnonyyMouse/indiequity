"""
Data export module for Indian equity research (Excel and CSV).

Exports multi-tab, styled financial analysis workbooks (.xlsx) using openpyxl,
including actual sorted financial statements, capital structure reconciliation,
detailed forecast schedules, DuPont breakdowns, DCF models, and sensitivity matrices.
"""

from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from indiequity.config import (
    CRORE_DIVISOR,
    format_crores,
    format_percentage,
    format_share_price,
)
from indiequity.data import FinancialProfile
from indiequity.dcf import DCFResult
from indiequity.dupont import DuPont3Stage, DuPont5Stage
from indiequity.ratios import RatioMetrics
from indiequity.screener import SCREEN_PRESETS, preset_summary


def export_to_excel(
    profile: FinancialProfile,
    ratios: RatioMetrics,
    dupont3: DuPont3Stage,
    dupont5: DuPont5Stage,
    dcf: DCFResult | None,
    output_path: str,
) -> str:
    """
    Export comprehensive equity research report into a multi-tab Excel workbook.

    Worksheet tabs:
    1. Overview & Ratios
    2. DuPont Analysis
    3. DCF Valuation & Bridge
    4. Explicit Forecast Schedule
    5. Balance Sheet & Statements
    """
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    # Styling constants
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=14, bold=True, color="1F4E78")
    bold_font = Font(name="Calibri", size=11, bold=True)
    regular_font = Font(name="Calibri", size=11)

    # --- TAB 1: Overview & Ratios ---
    ws_ratios = wb.active
    ws_ratios.title = "Overview & Ratios"

    ws_ratios["A1"] = f"{profile.company_name} ({profile.symbol})"
    ws_ratios["A1"].font = title_font
    ws_ratios["A2"] = f"Sector: {profile.sector} | Industry: {profile.industry} | Fiscal period: {ratios.period_date}"
    ws_ratios["A2"].font = regular_font

    cs = ratios.capital_structure
    wc = ratios.working_capital

    ratios_data = [
        ("Market Capitalization", format_crores(cs.market_cap)),
        ("Current Share Price", format_share_price(profile.current_price)),
        ("Enterprise Value", format_crores(cs.enterprise_value)),
        ("Total Revenue", format_crores(ratios.revenue)),
        ("Operating Profit (EBIT)", format_crores(ratios.ebit)),
        ("NOPAT (EBIT x (1-t))", format_crores(ratios.nopat)),
        ("Net Income", format_crores(ratios.net_income)),
        ("---", "---"),
        ("Return on Invested Capital (ROIC)", format_percentage(ratios.roic)),
        ("Return on Capital Employed (ROCE)", format_percentage(ratios.roce)),
        ("Return on Equity (ROE)", format_percentage(ratios.roe)),
        ("Interest-Bearing Debt to Equity", f"{ratios.debt_to_equity:.2f}" if ratios.debt_to_equity is not None else "N/A"),
        ("Total Debt + Leases to Equity", f"{ratios.total_debt_to_equity:.2f}" if ratios.total_debt_to_equity is not None else "N/A"),
        ("Interest Coverage Ratio", f"{ratios.interest_coverage:.1f}x" if ratios.interest_coverage is not None else "N/A"),
        ("Operating Working Capital (NWC)", format_crores(wc.operating_nwc)),
        ("Change in Operating NWC (ΔNWC)", format_crores(wc.change_in_operating_nwc)),
        ("FCF Yield (Reported)", format_percentage(ratios.fcf_yield)),
        ("EV / EBITDA", f"{ratios.ev_to_ebitda:.2f}x" if ratios.ev_to_ebitda is not None else "N/A"),
        ("Operating Margin", format_percentage(ratios.operating_margin)),
        ("Net Profit Margin", format_percentage(ratios.net_profit_margin)),
    ]

    ws_ratios.append([])
    ws_ratios.append(["Metric / Financial Item", "Value (Indian Reporting Standard)"])
    h_row = ws_ratios.max_row
    for col in range(1, 3):
        ws_ratios.cell(row=h_row, column=col).fill = header_fill
        ws_ratios.cell(row=h_row, column=col).font = header_font

    for item, val in ratios_data:
        ws_ratios.append([item, val])
        r = ws_ratios.max_row
        ws_ratios.cell(row=r, column=1).font = regular_font
        ws_ratios.cell(row=r, column=2).font = bold_font

    for warning in ratios.warnings:
        ws_ratios.append(["Data quality", warning])
        cell = ws_ratios.cell(ws_ratios.max_row, 2)
        cell.alignment = Alignment(wrap_text=True)
        ws_ratios.row_dimensions[cell.row].height = 55

    # --- TAB 2: DuPont Analysis ---
    ws_dupont = wb.create_sheet(title="DuPont Analysis")
    ws_dupont["A1"] = f"DuPont ROE Decomposition: {profile.symbol}"
    ws_dupont["A1"].font = title_font

    ws_dupont.append([])
    ws_dupont.append(["3-Stage DuPont Component", "Value", "Meaning"])
    h = ws_dupont.max_row
    for col in range(1, 4):
        ws_dupont.cell(row=h, column=col).fill = header_fill
        ws_dupont.cell(row=h, column=col).font = header_font

    for r in [
        ("Net Profit Margin", f"{dupont3.net_profit_margin * 100:.2f}%", "Operating & Pricing Profitability"),
        ("Asset Turnover", f"{dupont3.asset_turnover:.2f}x", "Asset Efficiency in generating Revenue"),
        ("Equity Multiplier", f"{dupont3.equity_multiplier:.2f}x", "Financial Leverage (Assets / Equity)"),
        ("Resulting ROE (Product)", f"{dupont3.calculated_roe * 100:.2f}%", dupont3.interpretation),
    ]:
        ws_dupont.append(list(r))

    ws_dupont.append([])
    ws_dupont.append(["5-Stage DuPont Component", "Value", "Meaning"])
    h2 = ws_dupont.max_row
    for col in range(1, 4):
        ws_dupont.cell(row=h2, column=col).fill = header_fill
        ws_dupont.cell(row=h2, column=col).font = header_font

    for r in [
        ("Tax Burden (NI / EBT)", f"{dupont5.tax_burden:.2f}x", "Portion of pre-tax profit retained after tax"),
        ("Interest Burden (EBT / EBIT)", f"{dupont5.interest_burden:.2f}x", "Portion of operating profit retained after debt cost"),
        ("Operating Margin (EBIT / Rev)", f"{dupont5.operating_margin * 100:.2f}%", "Pricing power and operational efficiency"),
        ("Asset Turnover (Rev / Assets)", f"{dupont5.asset_turnover:.2f}x", "Asset utilization velocity"),
        ("Financial Leverage (Assets / Equity)", f"{dupont5.equity_multiplier:.2f}x", "Balance sheet leverage multiple"),
        ("Resulting ROE (Product)", f"{dupont5.calculated_roe * 100:.2f}%", dupont5.interpretation),
    ]:
        ws_dupont.append(list(r))

    # --- TAB 3: DCF Valuation & Bridge ---
    if dcf is not None:
        ws_dcf = wb.create_sheet(title="DCF Valuation")
        ws_dcf["A1"] = f"{dcf.model_type}: {profile.symbol}"
        ws_dcf["A1"].font = title_font

        b = dcf.bridge
        ws_dcf.append([])
        ws_dcf.append(["Enterprise-to-Equity Bridge Component", "Amount"])
        h = ws_dcf.max_row
        for col in range(1, 3):
            ws_dcf.cell(row=h, column=col).fill = header_fill
            ws_dcf.cell(row=h, column=col).font = header_font

        bridge_rows = [
            ("Present Value of Explicit Cash Flows", format_crores(b.sum_pv_fcff)),
            (f"Present Value of Terminal Value ({b.terminal_value_pct_of_ev * 100:.1f}% of EV)", format_crores(b.pv_terminal_value)),
            ("Implied Enterprise Value", format_crores(b.enterprise_value)),
            ("(+) Total Liquid Cash & Short-Term Investments", format_crores(b.total_liquid_assets)),
            ("(-) Total Interest-Bearing Debt", format_crores(-b.total_interest_bearing_debt)),
            ("(-) Capital Lease Obligations", format_crores(-b.lease_liabilities)),
            ("(-) Non-Controlling (Minority) Interests", format_crores(-b.minority_interest)),
            ("Implied Equity Value", format_crores(b.implied_equity_value)),
            ("Diluted Shares Outstanding", f"{b.diluted_shares / 10_000_000:,.2f} Cr shares"),
            ("Intrinsic Value per Share", f"₹{b.intrinsic_value_per_share:,.2f}"),
            ("Current Market Price", f"₹{b.current_share_price:,.2f}"),
            ("Margin of Safety (Implied Upside/Downside)", f"{b.margin_of_safety_pct * 100:+.2f}%"),
            ("Applied WACC", format_percentage(dcf.wacc)),
            ("Cost of Equity (Ke)", format_percentage(dcf.cost_of_equity)),
            ("Terminal Growth Rate (g)", format_percentage(dcf.terminal_growth_rate)),
            ("Terminal ROIC", format_percentage(dcf.terminal_roic)),
            ("Terminal Reinvestment Rate", format_percentage(dcf.terminal_reinvestment_rate)),
        ]
        for item, val in bridge_rows:
            ws_dcf.append([item, val])

        # Sensitivity Table
        ws_dcf.append([])
        ws_dcf.append(["2D Sensitivity Matrix: Intrinsic Value per Share (₹)"])
        ws_dcf.cell(row=ws_dcf.max_row, column=1).font = bold_font

        sens = dcf.sensitivity_table
        ws_dcf.append(["WACC \\ g"] + list(sens.columns))
        grid_head = ws_dcf.max_row
        for c in range(1, len(sens.columns) + 2):
            ws_dcf.cell(row=grid_head, column=c).fill = header_fill
            ws_dcf.cell(row=grid_head, column=c).font = header_font

        for idx, row in sens.iterrows():
            ws_dcf.append([str(idx)] + [f"₹{val:,.2f}" if pd.notna(val) else "N/A" for val in row])

        # --- TAB 4: Explicit Forecast Schedule ---
        ws_sched = wb.create_sheet(title="Forecast Schedule")
        ws_sched["A1"] = f"Explicit Forecast Schedule: {profile.symbol}"
        ws_sched["A1"].font = title_font

        ws_sched.append([])
        headers = [
            "Year", "Revenue (₹ Cr)", "Growth", "Operating Margin",
            "EBIT (₹ Cr)", "Taxes (₹ Cr)", "NOPAT (₹ Cr)", "D&A (₹ Cr)",
            "CapEx (₹ Cr)", "ΔNWC (₹ Cr)", "FCFF (₹ Cr)", "Reinvestment",
            "Discount Factor", "PV FCFF (₹ Cr)"
        ]
        ws_sched.append(headers)
        h = ws_sched.max_row
        for c in range(1, len(headers) + 1):
            ws_sched.cell(row=h, column=c).fill = header_fill
            ws_sched.cell(row=h, column=c).font = header_font

        for f in dcf.annual_forecasts:
            ws_sched.append([
                f"Year {f.year}",
                round(f.revenue / CRORE_DIVISOR, 2),
                f"{f.revenue_growth * 100:.1f}%",
                f"{f.operating_margin * 100:.1f}%",
                round(f.ebit / CRORE_DIVISOR, 2),
                round(f.operating_taxes / CRORE_DIVISOR, 2),
                round(f.nopat / CRORE_DIVISOR, 2),
                round(f.depreciation_and_amortization / CRORE_DIVISOR, 2),
                round(f.capex / CRORE_DIVISOR, 2),
                round(f.change_in_nwc / CRORE_DIVISOR, 2),
                round(f.fcff / CRORE_DIVISOR, 2),
                round(f.reinvestment / CRORE_DIVISOR, 2),
                round(f.discount_factor, 4),
                round(f.pv_fcff / CRORE_DIVISOR, 2),
            ])

    # Auto-adjust column widths
    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 14)

    wb.save(output_path)
    return str(Path(output_path).resolve())


_STATUS_COLORS = {
    "PASS": ("D7F3E8", "08664D"),
    "FAIL": ("FFE4DD", "A33121"),
    "MISSING": ("FFF1C5", "815000"),
    "ERROR": ("F0E6FB", "61358A"),
}


def _sheet_text(value: object) -> object:
    """Prevent supplier text from being interpreted as a spreadsheet expression."""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_screener_to_csv(screener_df: pd.DataFrame, output_path: str) -> str:
    """Write a UTF-8 CSV for Excel, preserving numeric fields and empty cells."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = screener_df.copy()
    for key in data.select_dtypes(include=["object", "string"]):
        data[key] = data[key].map(_sheet_text)
    data.to_csv(path, index=False, encoding="utf-8-sig")
    return str(path.resolve())


def _screen_guide(
    book: openpyxl.Workbook, frame: pd.DataFrame, preset: str | None, demo: bool
) -> None:
    """Explain the selected rules, data limitations and the four status labels."""
    sheet = book.create_sheet("Screen guide")
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1
    sheet.column_dimensions["A"].width = 21
    sheet.column_dimensions["B"].width = 76
    sheet.sheet_properties.tabColor = "13816B"
    sheet.merge_cells("A1:B1")
    title = sheet["A1"]
    title.value = "indiequity   /   Reading your watchlist"
    title.font = Font(name="Calibri", size=18, bold=True, color="FFFFFF")
    title.fill = PatternFill("solid", fgColor="123148")
    title.alignment = Alignment(vertical="center", indent=1)
    sheet.row_dimensions[1].height = 44

    def line(label: str, text: str, height: int = 40) -> None:
        number = sheet.max_row + 1
        fill, ink = _STATUS_COLORS.get(label, ("E5EFF6", "194562"))
        for col, value in enumerate((label, text), 1):
            cell = sheet.cell(number, col, value)
            cell.data_type = "s"
            cell.fill = PatternFill("solid", fgColor=fill if col == 1 else "F5F8FA")
            cell.font = Font(
                name="Calibri",
                size=11,
                bold=col == 1,
                color=ink if col == 1 else "203A4D",
            )
            cell.alignment = Alignment(
                horizontal="left", wrap_text=True, vertical="center", indent=1
            )
            cell.border = Border(bottom=Side(style="thin", color="FFFFFF"))
        sheet.row_dimensions[number].height = height

    if demo:
        line(
            "Offline demo",
            "Three synthetic companies have ₹400 crore of equity each. "
            "Debt is ₹100 crore, ₹300 crore and unreported. Compare D/E in the first tab.",
            52,
        )
    line("Screen", preset or "Custom criteria")
    if preset in SCREEN_PRESETS:
        line("Thresholds", preset_summary(preset), 52)
    if "Status" in frame:
        counts = frame["Status"].value_counts()
        line(
            "At export",
            "   ·   ".join(f"{key}  {counts.get(key, 0)}" for key in _STATUS_COLORS),
        )
    line("PASS", "All required inputs were available and met the selected thresholds.")
    line(
        "FAIL",
        "At least one reported value missed its threshold. See Notes for every reason.",
    )
    line(
        "MISSING",
        "No known value failed, but a required figure is missing. Check the statement.",
    )
    line(
        "ERROR",
        "The data could not be fetched or evaluated. Check the symbol and retry.",
    )
    line(
        "Period",
        "Income and balance sheets share this date. Prices can be newer. "
        "The filing may have become public much later.",
        52,
    )
    line(
        "Units",
        "Price is in rupees. Market cap is in ₹ crore. Percentage columns use 15 for 15%. "
        "Blank numeric cells indicate unavailable figures.",
        52,
    )
    line(
        "How to use",
        "Filter Status on the first tab. Check Notes even on passing rows. "
        "The screen compares values before rounding. PASS is not a trade recommendation.",
        56,
    )


def export_screener_to_excel(
    screener_df: pd.DataFrame,
    output_path: str,
    *,
    preset: str | None = None,
    demo: bool = False,
) -> str:
    """Keep a flat, filterable first sheet for Excel and pandas readers."""
    from openpyxl.utils import get_column_letter

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        screener_df.to_excel(writer, sheet_name="Screener Results", index=False)
        sheet = writer.sheets["Screener Results"]
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.tabColor = "123148"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_title_rows = "1:1"
        sheet.row_dimensions[1].height = 34
        widths = {
            "Symbol": 19,
            "Status": 15,
            "Period": 16,
            "Notes": 56,
            "Company": 32,
            "Sector": 23,
            "Passed": 12,
        }
        for col, heading in enumerate(sheet[1], start=1):
            sheet.column_dimensions[get_column_letter(col)].width = widths.get(
                heading.value, 17
            )
            heading.font = Font(name="Calibri", bold=True, color="FFFFFF")
            heading.fill = PatternFill("solid", fgColor="123148")
            heading.alignment = Alignment(
                horizontal="left", vertical="center", wrap_text=True, indent=1
            )
        for number, row in enumerate(sheet.iter_rows(min_row=2), start=2):
            height = 34
            for key, cell in zip(screener_df.columns, row):
                if cell.data_type in {"f", "e"}:
                    cell.data_type = "s"
                fill, ink = ("F0F6FA" if number % 2 else "FFFFFF"), "203A4D"
                if key == "Status":
                    fill, ink = _STATUS_COLORS.get(cell.value, (fill, ink))
                if key == "Notes" and cell.value:
                    height = max(
                        height, min(384, 18 * (len(str(cell.value)) // 44 + 1) + 8)
                    )
                if cell.data_type == "n" and cell.value is not None:
                    cell.number_format = "#,##0.00"
                cell.font = Font(
                    name="Calibri", color=ink, bold=key in {"Symbol", "Status"}
                )
                cell.fill = PatternFill("solid", fgColor=fill)
                cell.alignment = Alignment(
                    horizontal="right" if cell.data_type == "n" else "left",
                    vertical="center",
                    indent=1,
                    wrap_text=key in {"Notes", "Company", "Sector"},
                )
            sheet.row_dimensions[number].height = height
        _screen_guide(writer.book, screener_df, preset, demo)
    return str(path.resolve())


def export_to_csv(data: pd.DataFrame, output_path: str) -> str:
    """Export any tabular DataFrame to CSV."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(output_path, index=False)
    return str(Path(output_path).resolve())
