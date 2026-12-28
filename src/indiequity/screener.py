"""
Stock Screener module for Indian equities (NSE and BSE).

Provides customizable fundamental screening filters and built-in
strategy presets (e.g., 'Quality Smallcap', 'Deep Value', 'High Compounder')
across predefined Indian stock universes.
"""

from dataclasses import dataclass
from math import isfinite
from typing import Callable, List, Optional
import pandas as pd

from indiequity.config import CRORE_DIVISOR, positive_quote
from indiequity.data import FinancialProfile, fetch_company_data
from indiequity.ratios import RatioMetrics, calculate_ratios

# --- Built-in Indian Stock Universes ---
NIFTY_50_TICKERS: List[str] = [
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

NIFTY_SMALLCAP_PRESET: List[str] = [
    "CAMS", "CDSL", "RADICO", "ANGELONE", "SONACOMS",
    "KPITTECH", "DEEPAKNTR", "ROUTE", "KNRCON", "HAPPSTMNDS",
    "FINEORG", "CENTURYPLY", "METROPOLIS", "BSOFT", "KAJARIACER",
    "EQUITASBNK", "CREDITACC", "JBCHEPHARM", "BLUEDART", "PRAJIND"
]


@dataclass
class ScreenerCriteria:
    """Configurable quantitative filters for fundamental equity screening."""
    min_roce: Optional[float] = None              # e.g., 0.15 for 15%
    min_roe: Optional[float] = None               # e.g., 0.15 for 15%
    max_debt_to_equity: Optional[float] = None    # e.g., 0.5
    min_interest_coverage: Optional[float] = None # e.g., 3.0x
    min_fcf_yield: Optional[float] = None         # e.g., 0.03 for 3%
    max_ev_to_ebitda: Optional[float] = None      # e.g., 15.0x
    min_market_cap_cr: Optional[float] = None     # in ₹ Crores (e.g., 100.0)
    max_market_cap_cr: Optional[float] = None     # in ₹ Crores (e.g., 5000.0)
    min_operating_margin: Optional[float] = None  # e.g., 0.12 for 12%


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


def _market_cap_cr(metrics: RatioMetrics) -> float | None:
    """Convert a usable market cap to crores before applying the screen."""
    value = positive_quote(metrics.market_cap)
    return value / CRORE_DIVISOR if value is not None else None


def _display_number(value: float | None, scale: int = 1) -> float | None:
    """Round for display only after evaluating the unrounded inputs."""
    if pd.isna(value) or not isfinite(value):
        return None
    return round(value * scale, 2)


class StockScreener:
    """
    Executes multi-criteria fundamental screening across Indian stocks.
    """

    def __init__(self, criteria: Optional[ScreenerCriteria] = None):
        self.criteria = criteria or PRESET_QUALITY_SMALLCAP

    def evaluate(self, metrics: RatioMetrics) -> tuple[bool, List[str]]:
        """
        Evaluate a company's metrics against the active criteria.

        Returns:
            Tuple of (passed: bool, failure_reasons: list[str])
        """
        c = self.criteria
        failures: list[str] = []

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
                failures.append(f"{label} unavailable ({bound} {target})")
            elif (value > limit if maximum else value < limit):
                operator = ">" if maximum else "<"
                failures.append(f"{label} {template.format(value)} {operator} {target}")

        check("ROCE", metrics.roce, c.min_roce, "{:.1%}")
        check("ROE", metrics.roe, c.min_roe, "{:.1%}")
        check("D/E", metrics.debt_to_equity, c.max_debt_to_equity, "{:.2f}", maximum=True)
        check("Interest Cov", metrics.interest_coverage, c.min_interest_coverage, "{:.1f}x")
        check("FCF Yield", metrics.fcf_yield, c.min_fcf_yield, "{:.1%}")
        check("EV/EBITDA", metrics.ev_to_ebitda, c.max_ev_to_ebitda, "{:.1f}x", maximum=True)
        mcap_cr = _market_cap_cr(metrics)
        check("Mcap", mcap_cr, c.min_market_cap_cr, "₹{:.1f} Cr")
        check("Mcap", mcap_cr, c.max_market_cap_cr, "₹{:.1f} Cr", maximum=True)
        check("Operating Margin", metrics.operating_margin, c.min_operating_margin, "{:.1%}")

        return not failures, failures

    def screen(
        self,
        tickers: List[str],
        exchange: str = "NSE",
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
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
        records = []
        total = len(tickers)

        for i, sym in enumerate(tickers, start=1):
            if progress_callback:
                progress_callback(i, total, sym)

            try:
                profile = fetch_company_data(sym, exchange=exchange, use_cache=True)
                metrics = calculate_ratios(profile)
                passed, failures = self.evaluate(metrics)

                notes = failures if not passed else ["Meets all criteria"]
                records.append({
                    "Symbol": profile.symbol,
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
                    "Passed": passed,
                    "Notes": "; ".join([*notes, *metrics.warnings]),
                })
            except Exception as e:
                records.append({
                    "Symbol": sym,
                    "Company": "Unable to evaluate",
                    "Sector": "N/A",
                    "Price (₹)": None,
                    "Market Cap (₹ Cr)": None,
                    "ROCE (%)": None,
                    "ROE (%)": None,
                    "D/E": None,
                    "Interest Cov (x)": None,
                    "FCF Yield (%)": None,
                    "EV/EBITDA (x)": None,
                    "Passed": False,
                    "Notes": str(e),
                })

        df = pd.DataFrame(records)
        return df
