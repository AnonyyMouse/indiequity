"""Convert fictional quarterly comparative columns into filing observations.

Run from a checkout with indiequity 0.6.0 and pandas installed:

    python docs/quarterly_comparatives.py

All revenue amounts and receipt times below are invented for DEMO. Values are
in INR crore, consolidated, and the only observed feed is NSE.
"""

import pandas as pd

from indiequity import filings_asof


def demo_history() -> pd.DataFrame:
    """Reshape the two invented announcements, retaining the original revision."""
    wide = pd.DataFrame(
        {
            "received_at": [
                "2025-07-25T18:00:00+05:30",
                "2026-07-24T18:00:00+05:30",
            ],
            "2025-06-30": ["100", "96"],
            "2026-06-30": [pd.NA, "120"],
        }
    )
    # Keep decimal text. Missing comparative cells are not zero-valued filings.
    history = wide.melt(
        id_vars="received_at", var_name="period_end", value_name="value"
    ).dropna(subset=["value"])

    # Both periods are April–June quarters. The date in the column identifies
    # the covered period, not when the value became available to the reader.
    history["period_start"] = history["period_end"].map(
        {"2025-06-30": "2025-04-01", "2026-06-30": "2026-04-01"}
    )
    history = history.sort_values(["received_at", "period_end"]).reset_index(drop=True)

    # In this single-feed example each subsequent observation of the same
    # period is a new revision. With actual feeds, use the filing's revision
    # identity and reuse it for duplicate copies rather than numbering arrivals.
    history["revision"] = history.groupby("period_end").cumcount() + 1
    history["symbol"] = "DEMO"
    history["scope"] = "consolidated"
    history["metric"] = "revenue_inr_cr"
    history["source"] = "NSE"

    return history[
        [
            "symbol",
            "period_start",
            "period_end",
            "scope",
            "metric",
            "revision",
            "source",
            "received_at",
            "value",
        ]
    ]


def main() -> None:
    """Print the filing history and the two inclusive snapshots."""
    history = demo_history()
    print(history.to_string(index=False))
    for cutoff in (
        "2026-07-24T17:59:00+05:30",
        "2026-07-24T18:00:00+05:30",
        "2026-07-24T17:59:00+05:30",
    ):
        snapshot = filings_asof(history, cutoff, sources={"NSE"})
        print(cutoff, dict(zip(snapshot["period_end"], snapshot["value"])))


if __name__ == "__main__":
    main()
