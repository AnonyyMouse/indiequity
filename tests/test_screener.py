"""
Unit tests for StockScreener and FinancialCache modules.
"""

import tempfile
from dataclasses import replace

import pandas as pd
import pytest
from indiequity.cache import FinancialCache
from indiequity.data import FinancialProfile
from indiequity.ratios import calculate_ratios
from indiequity.screener import (
    PRESET_QUALITY_SMALLCAP,
    ScreenerCriteria,
    StockScreener,
)


def test_financial_cache():
    """Verify SQLite caching stores, retrieves, and expires statement data."""
    with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
        cache = FinancialCache(db_path=tmp.name, ttl_seconds=3600)

        # Initially empty
        assert cache.get("TEST.NS") is None

        # Store test data
        info = {"longName": "Test Co", "currentPrice": 150.0}
        df_inc = pd.DataFrame({"2024": [100.0]}, index=["Revenue"])
        df_bal = pd.DataFrame({"2024": [200.0]}, index=["Total Assets"])
        df_cf = pd.DataFrame({"2024": [30.0]}, index=["Operating Cash Flow"])

        cache.set("TEST.NS", info, df_inc, df_bal, df_cf)

        # Retrieve and verify
        retrieved = cache.get("TEST.NS")
        assert retrieved is not None
        assert retrieved["info"]["longName"] == "Test Co"
        assert retrieved["income_stmt"].loc["Revenue"].iloc[0] == 100.0

        # Clear cache
        cache.clear()
        assert cache.get("TEST.NS") is None


def test_screener_evaluation_passes(mock_indian_smallcap: FinancialProfile):
    """Verify high-quality small-cap passes default quality criteria."""
    metrics = calculate_ratios(mock_indian_smallcap)
    screener = StockScreener(criteria=PRESET_QUALITY_SMALLCAP)

    passed, failures = screener.evaluate(metrics)
    assert passed is True
    assert len(failures) == 0


def test_screener_evaluation_fails_strict_criteria(mock_indian_smallcap: FinancialProfile):
    """Verify company fails when criteria are intentionally made stricter than its metrics."""
    metrics = calculate_ratios(mock_indian_smallcap)

    # Bharat Precision has ROCE = 30%, D/E = 0.33, Mcap = ₹1500 Cr
    strict_criteria = ScreenerCriteria(
        min_roce=0.35,              # Company is 30% -> Should FAIL
        max_debt_to_equity=0.20,    # Company is 0.33 -> Should FAIL
        max_market_cap_cr=1000.0,   # Company is 1500 Cr -> Should FAIL
    )
    screener = StockScreener(criteria=strict_criteria)
    passed, failures = screener.evaluate(metrics)

    assert passed is False
    assert len(failures) == 3
    assert any("ROCE" in f for f in failures)
    assert any("D/E" in f for f in failures)
    assert any("Mcap" in f for f in failures)


@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(("metric", "rule", "label"), [
    ("roce", "min_roce", "ROCE"),
    ("roe", "min_roe", "ROE"),
    ("debt_to_equity", "max_debt_to_equity", "D/E"),
    ("interest_coverage", "min_interest_coverage", "Interest Cov"),
    ("fcf_yield", "min_fcf_yield", "FCF Yield"),
    ("ev_to_ebitda", "max_ev_to_ebitda", "EV/EBITDA"),
    ("operating_margin", "min_operating_margin", "Operating Margin"),
])
def test_unavailable_metric_cannot_pass_an_active_filter(
    mock_indian_smallcap, value, metric, rule, label
):
    metrics = calculate_ratios(mock_indian_smallcap)
    setattr(metrics, metric, value)
    screen = StockScreener(ScreenerCriteria(**{rule: 0.0}))
    passed, reasons = screen.evaluate(metrics)
    assert not passed
    assert len(reasons) == 1
    assert reasons[0].startswith(f"{label} unavailable")
    assert "N/A <" not in reasons[0] and "N/A >" not in reasons[0]
    assert StockScreener(ScreenerCriteria()).evaluate(metrics) == (True, [])


def test_zero_and_exact_thresholds_remain_valid(mock_indian_smallcap):
    metrics = calculate_ratios(mock_indian_smallcap)
    metrics.roe = 0.0
    metrics.debt_to_equity = 0.5
    limits = ScreenerCriteria(min_roe=0.0, max_debt_to_equity=0.5)
    assert StockScreener(limits).evaluate(metrics) == (True, [])
    limits.min_roe = 0.1
    assert StockScreener(limits).evaluate(metrics) == (False, ["ROE 0.0% < 10.0%"])


@pytest.mark.parametrize("cap", [0.0, -1.0, float("nan"), float("inf")])
def test_unavailable_market_cap_does_not_qualify_as_smallcap(mock_indian_smallcap, cap):
    metrics = calculate_ratios(mock_indian_smallcap)
    metrics.capital_structure.market_cap = cap
    for criteria in (ScreenerCriteria(max_market_cap_cr=5000),
                     ScreenerCriteria(min_market_cap_cr=0)):
        passed, reasons = StockScreener(criteria).evaluate(metrics)
        assert not passed
        assert reasons[0].startswith("Mcap unavailable")


@pytest.mark.parametrize("cap", [0.0, -1.0, float("nan"), float("inf")])
def test_missing_equity_value_cannot_look_like_a_low_multiple(mock_indian_smallcap, cap):
    """Net debt alone would imply a spurious 0.54x EV/EBITDA."""
    company = replace(mock_indian_smallcap, market_cap=cap, current_price=0, raw_info={})
    metrics = calculate_ratios(company)
    assert metrics.market_cap is None
    assert metrics.enterprise_value is None
    assert metrics.ev_to_ebitda is None
    assert metrics.fcf_yield is None
    passed, reasons = StockScreener(ScreenerCriteria(max_ev_to_ebitda=1)).evaluate(metrics)
    assert not passed
    assert reasons == ["EV/EBITDA unavailable (maximum 1.0x)"]


def test_missing_cap_preserves_independent_evidence(mock_indian_smallcap):
    """Price times shares can supply market cap. A reported EV stands on its own."""
    company = replace(mock_indian_smallcap, market_cap=0, raw_info={})
    derived = calculate_ratios(company)
    assert derived.market_cap == 15_000_000_000
    assert derived.enterprise_value == 16_500_000_000
    assert derived.fcf_yield == pytest.approx(0.1)

    company.current_price = 0
    company.raw_info["enterpriseValue"] = 16_500_000_000
    reported = calculate_ratios(company)
    assert reported.market_cap is None
    assert reported.ev_to_ebitda == pytest.approx(16.5 / 2.8)
    assert reported.fcf_yield is None


def test_mixed_screen_keeps_unknown_values_blank_in_excel(
    mock_indian_smallcap, monkeypatch, tmp_path
):

    from indiequity import screener
    from indiequity.export import export_screener_to_excel

    def fetch(symbol, **kwargs):
        if symbol == "ERROR":
            raise ValueError("No matching date")
        if symbol == "UNKNOWN":
            return replace(mock_indian_smallcap, symbol=symbol, market_cap=0, current_price=0)
        return mock_indian_smallcap

    monkeypatch.setattr(screener, "fetch_company_data", fetch)
    screen = StockScreener(ScreenerCriteria(max_market_cap_cr=5000))
    frame = screen.screen(["KNOWN", "UNKNOWN", "ERROR"])
    assert frame["Passed"].tolist() == [True, False, False]
    assert "Mcap unavailable" in frame.iloc[1]["Notes"]
    assert "No matching date" in frame.iloc[2]["Notes"]
    path = export_screener_to_excel(frame, str(tmp_path / "screen.xlsx"))
    saved = pd.read_excel(path)
    assert saved.loc[0, "Market Cap (₹ Cr)"] == 1500
    assert saved.loc[1:, ["Price (₹)", "Market Cap (₹ Cr)"]].isna().all().all()


def test_invalid_threshold_cannot_disable_a_filter(mock_indian_smallcap):
    metrics = calculate_ratios(mock_indian_smallcap)
    with pytest.raises(ValueError, match="ROE threshold must be finite"):
        StockScreener(ScreenerCriteria(min_roe=float("nan"))).evaluate(metrics)


def test_cli_market_cap_missing_in_a_mixed_screen(monkeypatch, mock_indian_smallcap):
    """Keep both the screener and the CLI formatter in the test."""
    from typer.testing import CliRunner
    from indiequity import cli, screener

    companies = {
        "ONE": replace(mock_indian_smallcap, symbol="ONE"),
        "TWO": replace(mock_indian_smallcap, symbol="TWO", market_cap=0, current_price=0),
    }
    monkeypatch.setattr(cli, "NIFTY_SMALLCAP_PRESET", list(companies))
    monkeypatch.setattr(screener, "fetch_company_data", lambda symbol, **kwargs: companies[symbol])
    result = CliRunner().invoke(cli.app, ["screen"])
    assert result.exit_code == 0, result.output
    assert "PASS 1" in result.stdout and "MISSING 1" in result.stdout
    assert "FAIL 0" in result.stdout and "Mcap unavailable" in result.stdout
    assert "₹nan" not in result.stdout.lower()
    assert "N/A" in result.stdout
