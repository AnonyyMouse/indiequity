"""
Unit tests for financial ratios calculation in indiequity.ratios.
"""

import pytest

from indiequity.data import FinancialProfile
from indiequity.ratios import calculate_ratios


def test_calculate_ratios(mock_indian_smallcap: FinancialProfile):
    """Verify calculated financial metrics match accounting hand-calculations."""
    ratios = calculate_ratios(mock_indian_smallcap)

    # Basic company identity
    assert ratios.symbol == "BHARATPRE.NS"
    assert ratios.company_name == "Bharat Precision Ltd"

    # 1. Return on Equity (ROE): Net Income / Total Equity = 157.2 Cr / 600 Cr = 26.2%
    assert ratios.roe is not None
    assert pytest.approx(ratios.roe, rel=1e-3) == 0.262

    # 2. Return on Capital Employed (ROCE):
    # EBIT / (Total Assets - Current Liabilities) = 240 Cr / (1000 Cr - 200 Cr) = 240 / 800 = 30.0%
    assert ratios.roce is not None
    assert pytest.approx(ratios.roce, rel=1e-3) == 0.300

    # 3. Debt to Equity (D/E): Total Debt / Total Equity = 200 Cr / 600 Cr = 0.333
    assert ratios.debt_to_equity is not None
    assert pytest.approx(ratios.debt_to_equity, rel=1e-3) == 0.3333

    # 4. Interest Coverage Ratio: EBIT / Interest Expense = 240 Cr / 30 Cr = 8.0x
    assert ratios.interest_coverage is not None
    assert pytest.approx(ratios.interest_coverage, rel=1e-3) == 8.0

    # 5. Free Cash Flow (FCF) & FCF Yield:
    # FCF = CFO - CapEx = 220 Cr - 70 Cr = 150 Cr (1.5 billion INR)
    # FCF Yield = FCF / Market Cap = 150 Cr / 1,500 Cr = 10.0%
    assert pytest.approx(ratios.free_cash_flow, rel=1e-3) == 1_500_000_000.0
    assert ratios.fcf_yield is not None
    assert pytest.approx(ratios.fcf_yield, rel=1e-3) == 0.100

    # 6. EV / EBITDA:
    # EV = 1,650 Cr, EBITDA = 240 + 40 = 280 Cr -> EV/EBITDA = 1,650 / 280 = 5.8928
    assert ratios.ev_to_ebitda is not None
    assert pytest.approx(ratios.ev_to_ebitda, rel=1e-3) == 5.8928

    # 7. Margins & Turnover
    assert pytest.approx(ratios.operating_margin, rel=1e-3) == 0.200  # 240 / 1200
    assert pytest.approx(ratios.net_profit_margin, rel=1e-3) == 0.131  # 157.2 / 1200
    assert pytest.approx(ratios.asset_turnover, rel=1e-3) == 1.200  # 1200 / 1000


def test_assets_use_reported_total(mock_indian_smallcap: FinancialProfile):
    """Current assets are a subset of total assets, never their substitute."""
    ratios = calculate_ratios(mock_indian_smallcap)
    assert ratios.total_assets == 10_000_000_000
    assert ratios.working_capital.current_assets == 4_000_000_000

    mock_indian_smallcap.balance_sheet = mock_indian_smallcap.balance_sheet.drop(
        "Total Assets"
    )
    missing = calculate_ratios(mock_indian_smallcap)
    assert missing.total_assets is None
    assert missing.asset_turnover is None
    assert missing.roce is None


@pytest.mark.parametrize("expense", [None, 0.0])
def test_undefined_coverage(
    mock_indian_smallcap: FinancialProfile, expense: float | None
):
    """An absent or zero denominator cannot support a numeric multiple."""
    if expense is None:
        mock_indian_smallcap.income_stmt = mock_indian_smallcap.income_stmt.drop(
            "Interest Expense"
        )
    else:
        mock_indian_smallcap.income_stmt.loc["Interest Expense"] = expense
    assert calculate_ratios(mock_indian_smallcap).interest_coverage is None


@pytest.mark.parametrize(
    "cash, investments, expected_cash, expected_investments",
    [
        (400, 100, 400, 100),
        (None, 100, 400, 100),
        (400, None, 400, 100),
        (None, None, 500, 0),
        (0, 500, 0, 500),
    ],
)
def test_combined_cash_line_counted_once_in_both_years(
    mock_indian_smallcap: FinancialProfile,
    cash: int | None,
    investments: int | None,
    expected_cash: int,
    expected_investments: int,
):
    """Identical balance sheets must produce zero change in working capital."""
    bs = mock_indian_smallcap.balance_sheet
    bs.loc["Cash Cash Equivalents And Short Term Investments"] = 500
    for label, value in [
        ("Cash And Cash Equivalents", cash),
        ("Other Short Term Investments", investments),
    ]:
        if value is None:
            bs = bs.drop(label)
        else:
            bs.loc[label] = value
    bs["2023-03-31"] = bs["2024-03-31"]
    mock_indian_smallcap.balance_sheet = bs

    result = calculate_ratios(mock_indian_smallcap)
    assert result.capital_structure.cash_and_equivalents == expected_cash
    assert result.capital_structure.short_term_investments == expected_investments
    assert result.capital_structure.total_cash_and_liquid_assets == 500
    assert result.working_capital.change_in_operating_nwc == 0
