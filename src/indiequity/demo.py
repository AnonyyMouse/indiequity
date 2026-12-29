"""A synthetic watchlist for trying the same calculations as a live screen."""

import pandas as pd

from indiequity.config import CRORE_DIVISOR
from indiequity.data import FinancialProfile


def demo_profiles() -> list[FinancialProfile]:
    """Vary only debt so readers can trace the result back to a single input."""

    def statement(**amounts: float) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "2026-03-31": {
                    k.replace("_", " "): v * CRORE_DIVISOR for k, v in amounts.items()
                }
            }
        )

    examples = [
        ("DEMO1", "Sample A", 100.0),
        ("DEMO2", "Sample B", 300.0),
        ("DEMO3", "Sample C", None),
    ]
    profiles = []
    for symbol, name, debt in examples:
        balance = statement(
            Total_Assets=1000,
            Current_Assets=350,
            Current_Liabilities=200,
            Stockholders_Equity=400,
            Cash_And_Cash_Equivalents=50,
        )
        if debt is not None:
            balance.loc["Total Debt"] = debt * CRORE_DIVISOR
        profiles.append(
            FinancialProfile(
                symbol=symbol,
                company_name=f"{name} (synthetic)",
                sector="Industrials",
                industry="Illustration",
                current_price=150,
                market_cap=1500 * CRORE_DIVISOR,
                shares_outstanding=100_000_000,
                beta=None,
                income_stmt=statement(
                    Total_Revenue=1000,
                    EBIT=200,
                    Net_Income=120,
                    Interest_Expense=25,
                    Pretax_Income=175,
                    Tax_Provision=55,
                ),
                balance_sheet=balance,
                cash_flow=statement(
                    Operating_Cash_Flow=180,
                    Capital_Expenditure=-80,
                    Depreciation_And_Amortization=40,
                ),
            )
        )
    return profiles
