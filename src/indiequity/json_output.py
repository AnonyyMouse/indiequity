"""Strict JSON for the command line, with no terminal formatting."""

import json
import math
from dataclasses import fields, is_dataclass

import pandas as pd

from indiequity.data import FinancialProfile


def _normalize(value: object) -> object:
    """Retain matrix labels and map undefined grid cells to JSON null."""
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _normalize(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, pd.DataFrame):
        return _normalize(value.to_dict(orient="split"))
    if isinstance(value, dict):
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def report_json(profile: FinancialProfile, mode: str, result: object) -> str:
    """Serialize the calculation only. Exclude cached statements and feed metadata."""
    profile = profile.aligned()
    report = {
        "schema_version": 1,
        "mode": mode,
        "symbol": profile.symbol,
        "period_end": profile.latest_period_date,
        "currency": profile.reporting_currency,
        "data_quality_warnings": profile.data_quality_warnings,
        "result": result,
    }
    return json.dumps(_normalize(report), allow_nan=False, ensure_ascii=False)
