"""Exercise the actual command dispatcher against offline statement fixtures."""

import json

import pytest
from typer.testing import CliRunner

from indiequity import cli
from indiequity.data import BusinessCategory, FinancialProfile
from indiequity.dcf import calculate_dcf

runner = CliRunner()


@pytest.fixture
def company(
    monkeypatch: pytest.MonkeyPatch, mock_indian_smallcap: FinancialProfile
) -> FinancialProfile:
    """Substitute only the market feed. Keep calculations and formatting real."""
    monkeypatch.setattr(cli, "fetch_company_data", lambda symbol: mock_indian_smallcap)
    return mock_indian_smallcap


def _report(*args: str) -> dict:
    """Fail on ANSI escapes, non-standard numbers, or extra output on stdout."""
    result = runner.invoke(cli.app, [*args, "--json"])
    assert result.exit_code == 0, (result.output, result.exception)
    assert len(result.stdout.splitlines()) == 1
    return json.loads(result.stdout, parse_constant=pytest.fail)


def test_json_ratios(company: FinancialProfile):
    """Include raw numbers and warnings without leaking provider metadata."""
    company.data_quality_warnings.append("Check the share count")
    company.raw_info["unused"] = "not part of the report"
    company.income_stmt = company.income_stmt.drop("Interest Expense")
    report = _report("ratios", "BHARATPRE")
    assert report["schema_version"] == 1
    assert report["mode"] == "ratios"
    assert report["symbol"] == company.symbol
    assert report["period_end"] == "2024-03-31"
    assert report["currency"] == "INR"
    assert report["data_quality_warnings"] == ["Check the share count"]
    assert "unused" not in json.dumps(report)
    metrics = report["result"]
    assert metrics["roe"] == pytest.approx(0.262)
    assert metrics["total_assets"] == 10_000_000_000
    assert metrics["capital_structure"]["market_cap"] == company.market_cap
    assert metrics["interest_coverage"] is None


def test_unavailable_market_inputs_across_reports(company: FinancialProfile, tmp_path):
    """Missing equity value must not turn debt into a low EV/EBITDA multiple."""
    from openpyxl import load_workbook

    company.market_cap = 0
    company.current_price = 0
    company.raw_info.clear()
    metrics = _report("ratios", "BHARATPRE")["result"]
    for field in ("market_cap", "enterprise_value"):
        assert metrics["capital_structure"][field] is None
    assert metrics["ev_to_ebitda"] is None
    assert metrics["fcf_yield"] is None
    assert any("Market cap unavailable" in warning for warning in metrics["warnings"])

    quote = runner.invoke(cli.app, ["quote", "BHARATPRE"])
    assert quote.exit_code == 0, quote.output
    path = tmp_path / "report.xlsx"
    export = runner.invoke(cli.app, ["export", "BHARATPRE", "--output", str(path)])
    assert export.exit_code == 0, export.output
    book = load_workbook(path, read_only=True)
    try:
        rows = dict(book.worksheets[0].iter_rows(max_col=2, values_only=True))
        for label in ("Market Capitalization", "Enterprise Value", "Current Share Price"):
            assert rows[label] == "N/A"
            assert f"{label}: N/A" in quote.stdout
    finally:
        book.close()


def test_json_dcf(company: FinancialProfile):
    """A low discount rate produces undefined cells, which must be JSON null."""
    report = _report("dcf", "BHARATPRE", "--wacc", "0.06", "--years", "10")
    assert report["mode"] == "dcf"
    result = report["result"]
    expected = calculate_dcf(company, forecast_years=10, wacc=0.06)
    assert result["bridge"]["intrinsic_value_per_share"] == pytest.approx(
        expected.intrinsic_value_per_share
    )
    assert len(result["annual_forecasts"]) == 10
    table = result["sensitivity_table"]
    assert table["columns"] == list(expected.sensitivity_table.columns)
    assert table["index"] == list(expected.sensitivity_table.index)
    assert table["data"][0][-1] is None
    assert table["data"][2][2] == expected.sensitivity_table.iloc[2, 2]


def test_json_scenarios_and_reverse(company: FinancialProfile):
    """Retain nested forecasts and the numerical reverse valuation."""
    scenarios = _report("dcf", "BHARATPRE", "--scenarios", "--growth", "0.08")
    assert scenarios["mode"] == "scenarios"
    assert set(scenarios["result"]) == {"Bear", "Base", "Bull"}
    base = scenarios["result"]["Base"]
    assert base["annual_forecasts"][0]["revenue_growth"] == pytest.approx(0.08)
    reverse = _report("dcf", "BHARATPRE", "--reverse")
    assert reverse["mode"] == "reverse"
    assert reverse["result"]["recalculated_price"] == pytest.approx(
        company.current_price, rel=0.001
    )


def test_json_bank(monkeypatch: pytest.MonkeyPatch, mock_indian_bank: FinancialProfile):
    """Lenders use residual income and preserve the chosen forecast period."""
    monkeypatch.setattr(cli, "fetch_company_data", lambda symbol: mock_indian_bank)
    report = _report("dcf", "HINDCOMM", "--years", "10", "--terminal-growth", "0.03")
    assert report["mode"] == "residual_income"
    assert report["result"]["sustainable_growth_rate"] == pytest.approx(0.03)
    assert len(report["result"]["annual_forecasts"]) == 10
    assert "bridge" not in report["result"]


@pytest.mark.parametrize(
    "args",
    [
        ["--wacc", "0.04"],
        ["--reverse", "--scenarios"],
        ["--growth", "nan"],
        ["--years", "3"],
        ["--scenarios", "--wacc", "0.10"],
    ],
)
def test_invalid_dcf_has_clean_stdout(company: FinancialProfile, args: list[str]):
    """Errors must never look like a successful report to a downstream script."""
    result = runner.invoke(cli.app, ["dcf", "BHARATPRE", "--json", *args])
    assert result.exit_code != 0
    assert result.stdout == ""
    assert result.stderr


def test_unsupported_model_and_no_data(company: FinancialProfile):
    """Keep the unsupported-model reason and reject completely empty feeds."""
    company.business_category = BusinessCategory.CONGLOMERATE
    result = runner.invoke(cli.app, ["dcf", "BHARATPRE", "--json"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "MODEL_NOT_SUPPORTED" in result.stderr
    company.income_stmt = company.income_stmt.iloc[:0]
    result = runner.invoke(cli.app, ["ratios", "BHARATPRE", "--json"])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Missing income statement" in result.stderr


@pytest.mark.parametrize(
    "args, heading",
    [
        (["ratios"], "Fundamental Ratios"),
        (["dcf"], "Explicit Financial Forecasts"),
        (["dcf", "--scenarios"], "Scenario Valuation Analysis"),
        (["dcf", "--reverse"], "Reverse DCF"),
    ],
)
def test_default_is_still_a_table(
    company: FinancialProfile, args: list[str], heading: str
):
    """Ordinary invocations must still render a human-readable table."""
    result = runner.invoke(cli.app, [args[0], "BHARATPRE", *args[1:]])
    assert result.exit_code == 0
    assert heading in result.stdout
