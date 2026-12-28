# Contributing to indiequity

Financial analysts, students and Python developers are welcome. Look through [open issues](https://github.com/AnonyyMouse/indiequity/issues) and [pull requests](https://github.com/AnonyyMouse/indiequity/pulls) before starting so you can build on existing work.

See [starter tasks and worked examples](docs/GOOD_FIRST_ISSUES.md) for a focused first contribution.

## Report a calculation problem

Include the output of `indiequity --version`, your Python version, the command or function, the exchange suffix and the fiscal period. Explain what you expected and show the arithmetic. A short synthetic example is often enough. Leave out account details, portfolios, API keys and data you cannot redistribute.

## Set up a local checkout

Fork the project and clone your fork. From the repository root, run the following in a shell on Linux or macOS.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e . pytest
python -m pytest -q
```

On Windows, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell. The optional `python -m pip install -e ".[dev]"` also installs notebook, linting and packaging tools.

## Make a change

1. Create a branch for one problem. Keep the diff focused.
2. Add an offline test. Start with a fresh fixture from [tests/conftest.py](tests/conftest.py). For a new ratio, show the formula, units, dates and source. Check missing inputs, true zeros and invalid denominators separately.
3. For CLI work, replace only the feed in tests. Check human output and parse the entire JSON stream when applicable. See [tests/test_cli_json.py](tests/test_cli_json.py).
4. Add type hints and docstrings to new functions. Update the examples if behavior changes.
5. Run `python -m pytest -q` and open a pull request against `main`. Explain the change, include test results and link any related issue.

CI installs the package and runs the offline suite on Python 3.10, 3.12 and 3.14. Please report security concerns through the [security policy](SECURITY.md).
