"""Point-in-time snapshots of caller-supplied filing histories."""

import csv
import re
from collections.abc import Collection
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from importlib.resources import files
from numbers import Integral
from typing import TextIO

import pandas as pd

_SERIES = ("symbol", "period_start", "period_end", "scope", "metric")
_REQUIRED = (*_SERIES, "revision", "source", "received_at", "value")
_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,9})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _instant(value: object, name: str) -> pd.Timestamp:
    """Reject ambiguous times instead of guessing a timezone."""
    message = f"{name} needs a timestamp with an explicit UTC offset."
    if not isinstance(value, datetime) and not (
        isinstance(value, str) and _TIME.fullmatch(value)
    ):
        raise ValueError(message)
    try:
        instant = pd.Timestamp(value)
        if pd.isna(instant) or instant.tzinfo is None:
            raise ValueError(message)
        return instant.tz_convert("UTC")
    except (ValueError, TypeError, OverflowError) as error:
        raise ValueError(message) from error


def _label(value: object) -> bool:
    """Labels are exact keys, including case."""
    return isinstance(value, str) and bool(value) and value == value.strip()


def filings_asof(
    events: pd.DataFrame,
    cutoff: str | datetime,
    *,
    sources: Collection[str],
) -> pd.DataFrame:
    """Return the latest revision received by an inclusive cutoff on chosen feeds.

    One row represents one observation. Identify a series with symbol,
    period_start and period_end (YYYY-MM-DD), scope and metric (including unit).
    Give each version a nonnegative integer revision shared across feeds.
    Higher revisions supersede lower ones even when an older copy arrives late.
    The value column holds finite numbers or their decimal text.
    Use offset-aware received_at timestamps from your own feed.

    Returns the original rows and index, in input order. For matching versions
    the earliest receipt wins, then source name, then input order. Conflicting
    values for the same visible revision are rejected. No market data is fetched.
    """
    when = _instant(cutoff, "cutoff")
    if (
        isinstance(sources, str)
        or not isinstance(sources, Collection)
        or len(sources) == 0
        or not all(_label(source) for source in sources)
    ):
        raise ValueError("sources must be a nonempty collection of feed names.")
    if not events.columns.is_unique:
        raise ValueError("Filing history has duplicate column names.")
    missing = [name for name in _REQUIRED if name not in events]
    if missing:
        raise ValueError("Missing filing columns: " + ", ".join(missing))

    feeds = set(sources)
    records = events.loc[:, list(_REQUIRED)].itertuples(index=False, name=None)
    seen = {}
    selected = {}
    for pos, row in enumerate(records):
        *series, revision, source, received, value = row
        at = f"Row {pos + 1}"
        if not _label(source):
            raise ValueError(f"{at}: missing or invalid source.")
        if source not in feeds:
            continue
        receipt = _instant(received, f"{at} received_at")
        if receipt > when:
            continue
        if not all(_label(part) for part in series):
            raise ValueError(f"{at}: use nonempty, trimmed text for series keys.")
        for day in series[1:3]:
            try:
                if date.fromisoformat(day).isoformat() != day:
                    raise ValueError
            except ValueError as error:
                raise ValueError(f"{at}: use YYYY-MM-DD for period dates.") from error
        if series[1] > series[2]:
            raise ValueError(f"{at}: period_start is after period_end.")
        if (
            isinstance(revision, bool)
            or not isinstance(revision, Integral)
            or revision < 0
        ):
            raise ValueError(f"{at}: revision must be a nonnegative integer.")
        try:
            amount = Decimal(str(value))
        except InvalidOperation as error:
            raise ValueError(f"{at}: expected a numeric value.") from error
        if not amount.is_finite():
            raise ValueError(f"{at}: expected a finite value.")
        key = tuple(series)
        version = (key, int(revision))
        if version in seen and seen[version] != amount:
            raise ValueError(f"{at}: conflicting values for the same revision.")
        seen[version] = amount
        rank = (-int(revision), receipt, source, pos)
        if key not in selected or rank < selected[key]:
            selected[key] = rank

    return events.iloc[sorted(rank[-1] for rank in selected.values())].copy()


def _read_events(stream: TextIO) -> pd.DataFrame:
    """Preserve CSV text exactly, including zero-padded identifiers and decimals."""
    rows = csv.reader(stream, strict=True)
    header = next(rows, [])
    if set(header) != set(_REQUIRED) or len(header) != len(_REQUIRED):
        raise ValueError("Use exactly these columns: " + ", ".join(_REQUIRED))
    version = header.index("revision")
    data = []
    for row in rows:
        if not row:
            continue
        if len(row) != len(header):
            raise ValueError(f"CSV line {rows.line_num}: incorrect column count.")
        if not row[version].isascii() or not row[version].isdecimal():
            raise ValueError(f"CSV line {rows.line_num}: invalid revision number.")
        row[version] = int(row[version])
        data.append(row)
    return pd.DataFrame(data, columns=header)


def demo_filings() -> pd.DataFrame:
    """Load four synthetic feed receipts. CSV amounts are preserved as text."""
    with files("indiequity").joinpath("filings-demo.csv").open(encoding="utf-8") as f:
        return _read_events(f)
