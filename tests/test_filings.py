"""Exercise revisions and separate feeds without fetching market data."""

import json
from datetime import datetime

import pandas as pd
import pytest
from typer.testing import CliRunner

from indiequity import demo_filings, filings_asof
from indiequity.cli import app

OPEN = "2026-05-21T09:15:00+05:30"
CORRECTION = "2026-06-11T10:00:00+05:30"
BOTH = {"BSE", "NSE"}


def test_cutoff_uses_observed_feed_and_includes_exact_receipt():
    events = demo_filings()
    assert filings_asof(events, OPEN, sources=["NSE"]).empty
    assert filings_asof(events, OPEN, sources=BOTH).index.tolist() == [0]
    same = pd.Timestamp("2026-05-21T03:47Z")
    assert filings_asof(events, same, sources=["NSE"]).index.tolist() == [1, 2]
    assert filings_asof(events, same, sources=BOTH).index.tolist() == [0, 2]


def test_restatement_and_late_old_copy_do_not_rewrite_history():
    events = demo_filings()
    original = events.copy()
    before = "2026-06-11T09:59:59.999999999+05:30"
    assert filings_asof(events, before, sources=BOTH).value.tolist() == ["100", "72"]
    corrected = filings_asof(events, CORRECTION, sources=BOTH)
    assert dict(zip(corrected.scope, corrected.value)) == {
        "consolidated": "96",
        "standalone": "72",
    }
    assert filings_asof(events, CORRECTION, sources=["BSE"]).value.tolist() == ["100"]
    pd.testing.assert_frame_equal(original, events)
    delayed = events.iloc[[1]].assign(received_at="2026-07-03T11:00Z")
    shuffled = pd.concat([events.iloc[::-1], delayed], ignore_index=True)
    assert filings_asof(shuffled, "2026-08-01T00:00Z", sources=BOTH).value.tolist() == [
        "96",
        "72",
    ]


def test_conflicting_receipts_only_matter_once_both_are_visible():
    events = demo_filings().iloc[:2].copy()
    events.loc[1, "value"] = "101"
    assert filings_asof(events, OPEN, sources=BOTH).value.tolist() == ["100"]
    assert filings_asof(events, CORRECTION, sources=["NSE"]).value.tolist() == ["101"]
    with pytest.raises(ValueError, match="conflicting values"):
        filings_asof(events, CORRECTION, sources=BOTH)
    events.loc[1, "value"] = "100.00"
    assert filings_asof(events, CORRECTION, sources=BOTH).value.tolist() == ["100"]


def test_series_and_metadata_survive_duplicate_index_and_empty_cutoff():
    base = demo_filings().iloc[[0]]
    history = pd.concat(
        [
            base,
            base.assign(period_start="2026-01-01", value="20"),
            base.assign(metric="profit_inr_cr", value="0"),
            base.assign(symbol="OTHER", value="-2"),
        ]
    )
    history["filing_id"] = ["a", "b", "c", "d"]
    pd.testing.assert_frame_equal(filings_asof(history, OPEN, sources=BOTH), history)
    empty = filings_asof(history, "2026-04-01T01:00Z", sources=BOTH)
    pd.testing.assert_frame_equal(empty, history.iloc[[]])
    pd.testing.assert_frame_equal(filings_asof(empty, OPEN, sources=BOTH), empty)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        pd.NaT,
        datetime(2026, 5, 20),
        "2026-05-21",
        "09:15Z",
        "2026-05-21T09:15",
        "2026-05-21T09:15+05:90",
        "2026-02-29T09:15Z",
    ],
)
def test_invalid_timestamps_never_assume_a_timezone_or_session(bad):
    with pytest.raises(ValueError, match="cutoff"):
        filings_asof(demo_filings(), bad, sources=BOTH)
    with pytest.raises(ValueError, match="received_at"):
        filings_asof(demo_filings().assign(received_at=bad), OPEN, sources=BOTH)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("period_start", "2025-02-30"),
        ("period_end", "2024-01-01"),
        ("revision", -1),
        ("revision", True),
        ("revision", 1.5),
        ("source", None),
        ("scope", " "),
        ("metric", ""),
        ("symbol", " DEMO"),
        ("value", "NaN"),
        ("value", float("inf")),
        ("value", pd.NA),
    ],
)
def test_invalid_observations(field, bad):
    with pytest.raises(ValueError, match="Row 1"):
        filings_asof(demo_filings().assign(**{field: bad}), OPEN, sources=BOTH)


def test_requires_unambiguous_columns_and_feed_selection():
    events = demo_filings()
    for feeds in (None, "NSE", [], ["NSE", ""]):
        with pytest.raises(ValueError, match="sources"):
            filings_asof(events, OPEN, sources=feeds)
    with pytest.raises(ValueError, match="scope"):
        filings_asof(events.drop(columns="scope"), OPEN, sources=BOTH)
    with pytest.raises(ValueError, match="duplicate"):
        filings_asof(events.rename(columns={"metric": "scope"}), OPEN, sources=BOTH)


def test_cli_demo_and_local_file_preserve_symbols_and_amounts(tmp_path):
    runner = CliRunner()
    demo = runner.invoke(app, ["filings", "--demo"])
    assert demo.exit_code == 0, demo.output
    assert json.loads(demo.stdout) == demo_filings().iloc[:1].to_dict("records")
    empty = runner.invoke(app, ["filings", "--demo", "--sources", "NSE"])
    assert empty.exit_code == 0 and json.loads(empty.stdout) == []
    path = tmp_path / "input.csv"
    events = demo_filings().assign(symbol="0001", value="100.2500")
    events.to_csv(path, index=False, encoding="utf-8-sig")
    args = ["filings", str(path), "--as-of", OPEN, "--sources", "NSE, BSE"]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == events.iloc[:1].to_dict("records")
    assert runner.invoke(app, [*args, "--demo"]).exit_code == 2
    for args_short in ([], [str(path)], [str(path), "--as-of", OPEN]):
        assert runner.invoke(app, ["filings", *args_short]).exit_code == 2
    for invalid in ("extra,columns\n", "symbol,symbol\n", "a,b,c\n", '"bad\n'):
        path.write_text(invalid, encoding="utf-8")
        assert runner.invoke(app, args).exit_code == 2
    events.assign(revision="invalid").to_csv(path, index=False)
    assert runner.invoke(app, args).exit_code == 2
    path.write_text(events.to_csv(index=False) + "one,short,row\n", encoding="utf-8")
    assert runner.invoke(app, args).exit_code == 2


def test_quarterly_comparative_example_preserves_original_revision():
    from docs.quarterly_comparatives import demo_history

    history = demo_history()
    original = history.copy()
    assert history["symbol"].tolist() == ["DEMO"] * 3
    assert history["scope"].tolist() == ["consolidated"] * 3
    assert history["metric"].tolist() == ["revenue_inr_cr"] * 3
    assert history["source"].tolist() == ["NSE"] * 3
    assert history["period_start"].tolist() == [
        "2025-04-01", "2025-04-01", "2026-04-01"
    ]
    assert history["received_at"].tolist() == [
        "2025-07-25T18:00:00+05:30",
        "2026-07-24T18:00:00+05:30",
        "2026-07-24T18:00:00+05:30",
    ]
    assert history["revision"].tolist() == [1, 2, 1]

    before = "2026-07-24T17:59:00+05:30"
    after = "2026-07-24T18:00:00+05:30"

    def snapshot(cutoff):
        rows = filings_asof(history, cutoff, sources={"NSE"})
        return dict(zip(rows["period_end"], rows["value"]))

    assert snapshot(before) == {"2025-06-30": "100"}
    assert snapshot(after) == {"2025-06-30": "96", "2026-06-30": "120"}
    assert snapshot(before) == {"2025-06-30": "100"}
    pd.testing.assert_frame_equal(history, original)
