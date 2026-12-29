"""
Stock Screener module for Indian equities (NSE and BSE).

Provides customizable fundamental screening filters and built-in
strategy presets (e.g., 'Quality Smallcap', 'Deep Value', 'High Compounder')
across predefined Indian stock universes.
"""

from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from typing import TypeVar

import pandas as pd

from indiequity.config import CRORE_DIVISOR, positive_quote
from indiequity.data import FinancialProfile, fetch_company_data
from indiequity.ratios import RatioMetrics, calculate_ratios

# --- Built-in Indian Stock Universes ---
NIFTY_50_TICKERS: list[str] = [
    "RELIANCE", "TCS", "HDFCBANK", "BHARTIARTL", "ICICIBANK",
    "INFY", "ITC", "LT", "HINDUNILVR", "SBIN",
    "TATAMOTORS", "SUNPHARMA", "BAJFINANCE", "MARUTI", "HCLTECH",
    "NTPC", "ONGC", "TITAN", "AXISBANK", "ADANIENT",
    "KOTAKBANK", "POWERGRID", "COALINDIA", "TATASTEEL", "ASIANPAINT",
    "BAJAJFINSV", "ULTRACEMCO", "WIPRO", "NESTLEIND", "JSWSTEEL",
    "GRASIM", "TECHM", "BAJAJ-AUTO", "HINDALCO", "CIPLA",
    "DRREDDY", "DIVISLAB", "APOLLOHOSP", "EICHERMOT", "BRITANNIA",
    "BPCL", "HEROMOTOCO", "INDUSINDBK", "SBILIFE", "HDFCLIFE",
    "TATACONSUM", "SHRIRAMFIN", "TRENT", "BEL", "ADANIPORTS"
]

NIFTY_SMALLCAP_PRESET: list[str] = [
    "CAMS", "CDSL", "RADICO", "ANGELONE", "SONACOMS",
    "KPITTECH", "DEEPAKNTR", "ROUTE", "KNRCON", "HAPPSTMNDS",
    "FINEORG", "CENTURYPLY", "METROPOLIS", "BSOFT", "KAJARIACER",
    "EQUITASBNK", "CREDITACC", "JBCHEPHARM", "BLUEDART", "PRAJIND"
]


@dataclass
class ScreenerCriteria:
    """Configurable quantitative filters for fundamental equity screening."""
    min_roce: float | None = None              # e.g., 0.15 for 15%
    min_roe: float | None = None               # e.g., 0.15 for 15%
    max_debt_to_equity: float | None = None    # e.g., 0.5
    min_interest_coverage: float | None = None # e.g., 3.0x
    min_fcf_yield: float | None = None         # e.g., 0.03 for 3%
    max_ev_to_ebitda: float | None = None      # e.g., 15.0x
    min_market_cap_cr: float | None = None     # in ₹ Crores (e.g., 100.0)
    max_market_cap_cr: float | None = None     # in ₹ Crores (e.g., 5000.0)
    min_operating_margin: float | None = None  # e.g., 0.12 for 12%


# --- Industry Benchmark Presets ---
PRESET_QUALITY_SMALLCAP = ScreenerCriteria(
    min_roce=0.15,
    max_debt_to_equity=0.5,
    max_market_cap_cr=5000.0,
    min_interest_coverage=3.0,
)

PRESET_DEEP_VALUE = ScreenerCriteria(
    max_ev_to_ebitda=12.0,
    min_fcf_yield=0.04,
    max_debt_to_equity=0.8,
)

PRESET_HIGH_COMPOUNDER = ScreenerCriteria(
    min_roce=0.20,
    min_roe=0.18,
    max_debt_to_equity=0.4,
    min_operating_margin=0.15,
)

SCREEN_PRESETS = {
    "quality-smallcap": PRESET_QUALITY_SMALLCAP,
    "deep-value": PRESET_DEEP_VALUE,
    "high-compounder": PRESET_HIGH_COMPOUNDER,
}


def preset_summary(name: str) -> str:
    """Describe the selected filters in the terminal and workbook."""
    criteria = SCREEN_PRESETS[name]
    bounds = [
        ("ROCE ≥ {:.1%}", criteria.min_roce),
        ("ROE ≥ {:.1%}", criteria.min_roe),
        ("D/E ≤ {:.2f}", criteria.max_debt_to_equity),
        ("Interest cover ≥ {:.1f}x", criteria.min_interest_coverage),
        ("FCF yield ≥ {:.1%}", criteria.min_fcf_yield),
        ("EV/EBITDA ≤ {:.1f}x", criteria.max_ev_to_ebitda),
        ("Market cap ≥ ₹{:,.0f} Cr", criteria.min_market_cap_cr),
        ("Market cap ≤ ₹{:,.0f} Cr", criteria.max_market_cap_cr),
        ("Operating margin ≥ {:.1%}", criteria.min_operating_margin),
    ]
    return " · ".join(pattern.format(x) for pattern, x in bounds if x is not None)


def _market_cap_cr(metrics: RatioMetrics) -> float | None:
    """Convert a usable market cap to crores before applying the screen."""
    value = positive_quote(metrics.market_cap)
    return value / CRORE_DIVISOR if value is not None else None


def _display_number(value: float | None, scale: int = 1) -> float | None:
    """Round for display only after evaluating the unrounded inputs."""
    if pd.isna(value) or not isfinite(value):
        return None
    return round(value * scale, 2)


_Source = TypeVar("_Source", str, FinancialProfile)

SCREEN_COLUMNS = [
    "Symbol",
    "Status",
    "Period",
    "Notes",
    "Company",
    "Sector",
    "Price (₹)",
    "Market Cap (₹ Cr)",
    "ROCE (%)",
    "ROE (%)",
    "D/E",
    "Interest Cov (x)",
    "FCF Yield (%)",
    "EV/EBITDA (x)",
    "Operating Margin (%)",
    "Passed",
]


class StockScreener:
    """
    Executes multi-criteria fundamental screening across Indian stocks.
    """

    def __init__(self, criteria: ScreenerCriteria | None = None):
        self.criteria = criteria or PRESET_QUALITY_SMALLCAP

    def evaluate(self, metrics: RatioMetrics) -> tuple[bool, list[str]]:
        """
        Evaluate a company's metrics against the active criteria.

        Returns:
            Tuple of (passed: bool, failure_reasons: list[str])
        """
        status, reasons = self._assessment(metrics)
        return status == "PASS", reasons

    def _assessment(self, metrics: RatioMetrics) -> tuple[str, list[str]]:
        """Distinguish a known failure from a screen that cannot be completed."""
        c = self.criteria
        failures: list[str] = []
        missing: list[str] = []

        def check(
            label: str,
            value: float | None,
            limit: float | None,
            template: str,
            *,
            maximum: bool = False,
        ) -> None:
            if limit is None:
                return
            if not isfinite(limit):
                raise ValueError(f"{label} threshold must be finite")
            target = template.format(limit)
            if pd.isna(value) or not isfinite(value):
                bound = "maximum" if maximum else "minimum"
                missing.append(f"{label} unavailable ({bound} {target})")
            elif value > limit if maximum else value < limit:
                operator = ">" if maximum else "<"
                actual = template.format(value)
                if actual == target:
                    failures.append(f"{label} {operator} {target} before rounding")
                else:
                    failures.append(f"{label} {actual} {operator} {target}")

        check("ROCE", metrics.roce, c.min_roce, "{:.1%}")
        check("ROE", metrics.roe, c.min_roe, "{:.1%}")
        check(
            "D/E", metrics.debt_to_equity, c.max_debt_to_equity, "{:.2f}", maximum=True
        )
        check(
            "Interest Cov",
            metrics.interest_coverage,
            c.min_interest_coverage,
            "{:.1f}x",
        )
        check("FCF Yield", metrics.fcf_yield, c.min_fcf_yield, "{:.1%}")
        check(
            "EV/EBITDA",
            metrics.ev_to_ebitda,
            c.max_ev_to_ebitda,
            "{:.1f}x",
            maximum=True,
        )
        mcap_cr = _market_cap_cr(metrics)
        check("Mcap", mcap_cr, c.min_market_cap_cr, "₹{:.1f} Cr")
        check("Mcap", mcap_cr, c.max_market_cap_cr, "₹{:.1f} Cr", maximum=True)
        check(
            "Operating Margin",
            metrics.operating_margin,
            c.min_operating_margin,
            "{:.1%}",
        )

        # Any observed violation rules out a pass even if another input is absent.
        status = "FAIL" if failures else "MISSING" if missing else "PASS"
        return status, failures + missing

    def screen(
        self,
        tickers: list[str],
        exchange: str = "NSE",
        progress_callback: Callable[[int, int, str], None] | None = None,
    ) -> pd.DataFrame:
        """
        Execute screener across a list of tickers.

        Args:
            tickers: List of Indian ticker symbols.
            exchange: Default exchange ('NSE' or 'BSE').
            progress_callback: Optional callback func(current, total, ticker).

        Returns:
            pandas DataFrame containing all companies with their metrics and Passed flag.
        """

        def load(symbol: str) -> FinancialProfile:
            return fetch_company_data(symbol, exchange=exchange, use_cache=True)

        return self._screen(tickers, load, progress_callback)

    def screen_profiles(self, profiles: list[FinancialProfile]) -> pd.DataFrame:
        """Screen supplied statements offline. Keep input order and repeated symbols."""
        return self._screen(profiles, lambda profile: profile, None)

    def _screen(
        self,
        items: list[_Source],
        load: Callable[[_Source], FinancialProfile],
        progress_callback: Callable[[int, int, str], None] | None,
    ) -> pd.DataFrame:
        """Use the same evaluation, diagnostics and output schema for both sources."""
        records = []
        for i, item in enumerate(items, start=1):
            symbol = item if isinstance(item, str) else item.symbol
            if progress_callback:
                progress_callback(i, len(items), symbol)
            try:
                profile = load(item)
                metrics = calculate_ratios(profile)
                status, reasons = self._assessment(metrics)
                notes = reasons or ["Meets all criteria"]
                row = {
                    "Symbol": profile.symbol,
                    "Status": status,
                    "Period": metrics.period_date,
                    "Notes": "; ".join([*notes, *metrics.warnings]),
                    "Company": profile.company_name,
                    "Sector": profile.sector,
                    "Price (₹)": positive_quote(profile.current_price),
                    "Market Cap (₹ Cr)": _display_number(_market_cap_cr(metrics)),
                    "ROCE (%)": _display_number(metrics.roce, 100),
                    "ROE (%)": _display_number(metrics.roe, 100),
                    "D/E": _display_number(metrics.debt_to_equity),
                    "Interest Cov (x)": _display_number(metrics.interest_coverage),
                    "FCF Yield (%)": _display_number(metrics.fcf_yield, 100),
                    "EV/EBITDA (x)": _display_number(metrics.ev_to_ebitda),
                    "Operating Margin (%)": _display_number(
                        metrics.operating_margin, 100
                    ),
                    "Passed": status == "PASS",
                }
            except Exception as exc:  # noqa: BLE001 - isolate failed feed calls per symbol
                row = {
                    "Symbol": symbol,
                    "Status": "ERROR",
                    "Company": "Unable to evaluate",
                    "Notes": str(exc) or type(exc).__name__,
                    "Passed": False,
                }
            records.append(row)
        return pd.DataFrame.from_records(records, columns=SCREEN_COLUMNS)
