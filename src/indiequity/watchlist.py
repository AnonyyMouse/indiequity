"""Read local watchlists without passing portfolio fields to the market feed."""

import csv
import re
from pathlib import Path

from indiequity.config import resolve_ticker

_SYMBOL_HEADERS = {"symbol", "ticker", "tradingsymbol", "instrument"}
_TICKER = re.compile(r"(?:(NSE|BSE):)?([A-Z0-9][A-Z0-9&_-]*)(?:\.(NS|BO))?")


def _ticker(raw: str, exchange: str, location: str) -> str:
    """Resolve one listing, rejecting contradictory exchange hints."""
    match = _TICKER.fullmatch(raw.strip().upper())
    if not match:
        raise ValueError(f"{location}: expected a symbol like TCS, NSE:M&M or TCS.BO.")
    prefix, name, suffix = match.groups()
    suffix_exchange = {"NS": "NSE", "BO": "BSE"}.get(suffix)
    hints = {exchange.strip().upper(), prefix, suffix_exchange} - {None, ""}
    if not hints.issubset({"NSE", "BSE"}):
        raise ValueError(f"{location}: Exchange must be NSE or BSE.")
    if len(hints) > 1:
        raise ValueError(f"{location}: conflicting exchanges for this symbol.")
    return resolve_ticker(name, next(iter(hints), "NSE"))


def parse_symbols(symbols: str) -> list[str]:
    """Normalize a comma-separated list, retaining each listing in first-seen order."""
    return list(
        dict.fromkeys(
            _ticker(raw, "", f"Item {i}") for i, raw in enumerate(symbols.split(","), 1)
        )
    )


def read_watchlist(path: str | Path) -> list[str]:
    """Read a UTF-8 CSV with a symbol column and optional Exchange column."""
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            header = next((row for row in rows if row), [])
            keys = [re.sub(r"[ _-]+", "", col.strip().lower()) for col in header]
            symbols = [i for i, key in enumerate(keys) if key in _SYMBOL_HEADERS]
            if len(symbols) != 1 or keys.count("exchange") > 1:
                raise ValueError(
                    "Use one Symbol, Ticker, Trading Symbol or Instrument column "
                    "and at most one Exchange column."
                )
            exchange = keys.index("exchange") if "exchange" in keys else None
            result = {}
            for row in rows:
                if not row or (len(row) == 1 and not row[0].strip()):
                    continue
                location = f"CSV line {rows.line_num}"
                if len(row) != len(keys):
                    raise ValueError(f"{location}: expected {len(keys)} columns.")
                listing = row[exchange] if exchange is not None else ""
                result[_ticker(row[symbols[0]], listing, location)] = None
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV near line {rows.line_num}: {exc}") from exc
    if not result:
        raise ValueError("The watchlist has no symbols.")
    return list(result)
