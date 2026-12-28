"""Regression tests for #8. All dates and amounts are synthetic."""

import json
from types import SimpleNamespace
from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from typer.testing import CliRunner

import indiequity as ie
from indiequity import cli, screener


def _screen():
    return ie.StockScreener(ie.ScreenerCriteria(min_roe=0.20))


@pytest.fixture
def mismatch(mock_indian_smallcap):
    """Only March 2024 is common. The dates use different pandas label types."""
    p = mock_indian_smallcap
    p.income_stmt.loc["Net Income Common Stockholders"] = 10.0
    p.income_stmt["2025-03-31"] = p.income_stmt["2024-03-31"]
    p.income_stmt.loc["Net Income Common Stockholders", "2025-03-31"] = 30
    p.income_stmt = p.income_stmt.iloc[:, ::-1]
    p.balance_sheet.loc["Stockholders Equity"] = 100.0
    p.balance_sheet["2023-03-31"] = p.balance_sheet["2024-03-31"]
    p.balance_sheet.columns = pd.to_datetime(p.balance_sheet.columns)
    return p


def test_latest_shared_period_preserves_original_and_reaches_every_output(
    mismatch, monkeypatch, tmp_path
):
    p = mismatch
    r = ie.calculate_ratios(p)
    assert r.period_date == "2024-03-31"
    assert r.roe == pytest.approx(0.10)
    assert not _screen().evaluate(r)[0]
    assert any("2024-03-31" in w and "2025-03-31" in w for w in r.warnings)
    assert p.income_stmt.columns[0] == "2025-03-31"
    assert not p.data_quality_warnings
    three, five = ie.decompose_dupont_3stage(p), ie.decompose_dupont_5stage(p)
    assert three.actual_roe == five.actual_roe == pytest.approx(0.10)
    book = tmp_path / "audit.xlsx"
    ie.export_to_excel(p, r, three, five, None, str(book))
    sheet = openpyxl.load_workbook(book).active
    assert "2024-03-31" in sheet["A2"].value
    assert any("2025-03-31" in str(cell.value) for row in sheet for cell in row)
    monkeypatch.setattr(cli, "fetch_company_data", lambda symbol: p)
    result = CliRunner().invoke(cli.app, ["ratios", "EXAMPLE", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["result"]["roe"] == pytest.approx(0.10)
    assert data["period_end"] == r.period_date
    assert data["data_quality_warnings"] == r.warnings
    assert "2025-03-31" in CliRunner().invoke(cli.app, ["ratios", "EXAMPLE"]).output
    monkeypatch.setattr(screener, "fetch_company_data", lambda *a, **kw: p)
    row = _screen().screen(["EXAMPLE"]).iloc[0]
    assert not row["Passed"]
    assert "2024-03-31" in row["Notes"]


def test_feed_and_cache_agree_even_when_balance_is_newer(mismatch, tmp_path):
    p = mismatch
    p.income_stmt = p.income_stmt[["2024-03-31"]]
    p.balance_sheet[pd.Timestamp("2025-03-31")] = p.balance_sheet.iloc[:, 0]
    p.balance_sheet.loc["Stockholders Equity", pd.Timestamp("2025-03-31")] = 25
    source = SimpleNamespace(
        info=p.raw_info,
        financials=p.income_stmt,
        balance_sheet=p.balance_sheet,
        cashflow=p.cash_flow,
    )
    cache = ie.FinancialCache(str(tmp_path / "quotes.db"))
    with patch("indiequity.data.yf.Ticker", return_value=source) as ticker:
        for _ in range(2):
            company = ie.fetch_company_data("EXAMPLE", cache=cache)
            ratios = ie.calculate_ratios(company)
            assert ratios.period_date == "2024-03-31"
            assert ratios.roe == pytest.approx(0.1)
            assert any("2025-03-31" in w for w in ratios.warnings)
        assert ticker.call_count == 1


def test_no_overlap_cannot_pass_or_write_json(mismatch, monkeypatch):
    mismatch.income_stmt.columns = ["2026-03-31", "2025-03-31"]
    for operation in (
        ie.calculate_ratios,
        ie.decompose_dupont_3stage,
        ie.calculate_dcf,
        ie.calculate_residual_income_valuation,
    ):
        with pytest.raises(ValueError, match="No common fiscal"):
            operation(mismatch)
    monkeypatch.setattr(cli, "fetch_company_data", lambda symbol: mismatch)
    result = CliRunner().invoke(cli.app, ["ratios", "EXAMPLE", "--json"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "No common fiscal" in result.stderr
    monkeypatch.setattr(screener, "fetch_company_data", lambda *a, **kw: mismatch)
    row = _screen().screen(["EXAMPLE"]).iloc[0]
    assert not row["Passed"]
    assert "No common fiscal" in row["Notes"]


@pytest.mark.parametrize("empty", [True, False])
def test_missing_or_stale_cash_flow_cannot_drive_yield_or_dcf(
    mock_indian_smallcap, empty
):
    p = mock_indian_smallcap
    p.cash_flow.columns = ["2023-03-31"]
    if empty:
        p.cash_flow = pd.DataFrame()
    r = ie.calculate_ratios(p)
    assert r.roe == pytest.approx(0.262)
    assert r.fcf_yield is r.free_cash_flow is r.capex is r.operating_cash_flow is None
    assert r.ev_to_ebitda is None
    assert not ie.StockScreener(ie.ScreenerCriteria(min_fcf_yield=0)).evaluate(r)[0]
    with pytest.raises(ie.InvalidValuationInputError, match="cash flow"):
        ie.calculate_dcf(p)


def test_matching_zero_is_data_and_gaps_are_not_annual_changes(mock_indian_smallcap):
    p = mock_indian_smallcap
    p.balance_sheet["2022-03-31"] = p.balance_sheet["2024-03-31"] * 2
    p.cash_flow.loc["Capital Expenditure"] = 0
    p.cash_flow.loc["Operating Cash Flow"] = 0
    p.cash_flow["2025-03-31"] = 321
    p.cash_flow = p.cash_flow.iloc[:, ::-1]
    r = ie.calculate_ratios(p)
    assert r.capex == r.fcf_yield == 0
    assert r.working_capital.prev_operating_nwc is None
    assert r.working_capital.change_in_operating_nwc is None


def test_ambiguous_fiscal_labels_are_rejected(mismatch):
    mismatch.income_stmt.columns = ["2024-03-31", pd.Timestamp("2024-03-31")]
    with pytest.raises(ValueError, match="Duplicate fiscal"):
        ie.calculate_ratios(mismatch)


def test_unordered_and_timezone_aware_dates_use_local_fiscal_day(mock_indian_smallcap):
    p = mock_indian_smallcap
    p.income_stmt["2023-03-31"] = p.income_stmt.iloc[:, 0] * 2
    p.income_stmt = p.income_stmt.iloc[:, ::-1]
    p.balance_sheet.columns = [pd.Timestamp("2024-03-31", tz="Asia/Kolkata")]
    r = ie.calculate_ratios(p)
    assert r.roe == pytest.approx(0.262)
    assert r.period_date == "2024-03-31"


def test_missing_net_income_is_distinct_from_zero(mock_indian_smallcap):
    p = mock_indian_smallcap
    line = "Net Income Common Stockholders"
    p.income_stmt.loc[line] = float("nan")
    assert ie.calculate_ratios(p).roe is None
    with pytest.raises(ValueError, match="Missing DuPont inputs"):
        ie.decompose_dupont_5stage(p)
    p.income_stmt.loc[line] = 0.0
    assert ie.calculate_ratios(p).roe == 0.0


def test_bank_does_not_use_newer_income(mock_indian_bank):
    p = mock_indian_bank
    p.income_stmt["2025-03-31"] = p.income_stmt.iloc[:, 0] * 2
    p.income_stmt = p.income_stmt.iloc[:, ::-1]
    result = ie.calculate_residual_income_valuation(p)
    assert result.normalized_roe == pytest.approx(0.16)
    assert "2024-03-31" in result.warnings[0]


def test_undated_statement_cannot_be_silently_sorted(mismatch):
    mismatch.income_stmt.columns = ["TTM", "2024-03-31"]
    with pytest.raises(ValueError, match="Invalid fiscal date"):
        ie.calculate_ratios(mismatch)


def test_future_balance_does_not_set_valuation_date(mock_indian_smallcap):
    p = mock_indian_smallcap
    p.balance_sheet["2025-03-31"] = p.balance_sheet.iloc[:, 0] * 3
    p.balance_sheet = p.balance_sheet.iloc[:, ::-1]
    p.latest_period_date = "2025-03-31"
    result = ie.calculate_dcf(p)
    assert result.valuation_date == "2024-03-31"
    assert any("2025-03-31" in w for w in result.warnings)
