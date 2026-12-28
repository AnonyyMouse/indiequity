"""The quickstart must run from an installed package with no feed or credentials."""

import json
from pathlib import Path

import pandas as pd

from indiequity import data


def test_offline_quickstart(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "notebooks/quickstart_tutorial.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))

    def no_network(*args, **kwargs):
        raise AssertionError("The tutorial should not fetch market data")

    monkeypatch.setattr(data.yf, "Ticker", no_network)
    monkeypatch.chdir(tmp_path)
    namespace = {}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            code = compile("".join(cell["source"]), f"{path.name}#{cell['id']}", "exec")
            exec(code, namespace)

    result = pd.read_csv(tmp_path / "indiequity-example.csv").iloc[0]
    assert result["period_end"] == "2024-03-31"
    assert result["roe"] == 0.1
    assert not result["passed"]
    assert "2025-03-31" in result["warning"]
