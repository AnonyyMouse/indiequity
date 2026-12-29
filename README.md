# indiequity

[![Tests](https://github.com/AnonyyMouse/indiequity/actions/workflows/tests.yml/badge.svg)](https://github.com/AnonyyMouse/indiequity/actions/workflows/tests.yml)
[![PyPI version](https://img.shields.io/pypi/v/indiequity.svg)](https://pypi.org/project/indiequity/)
[![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Screen an NSE or BSE watchlist from Python or the terminal. See which companies meet your filters, which miss a threshold and which need better data. Export the full list to Excel or CSV, inspect the inputs behind a ratio or compare cash flow scenarios in rupees. For historical research, replay the filing versions your feeds delivered by a chosen time.

**[Replay a filing in Colab](https://colab.research.google.com/github/AnonyyMouse/indiequity/blob/main/notebooks/filings_asof.ipynb)** · **[Download the example workbook](https://raw.githubusercontent.com/AnonyyMouse/indiequity/main/docs/watchlist-demo.xlsx)** · [Sample watchlist CSV](https://raw.githubusercontent.com/AnonyyMouse/indiequity/main/docs/watchlist.csv) · [Offline notebook](https://github.com/AnonyyMouse/indiequity/blob/main/notebooks/quickstart_tutorial.ipynb)

The workbook compares three synthetic companies. Each has ₹400 crore of equity and meets the same profitability, interest coverage and size filters. Only debt changes.

| Company | Debt | Debt / equity | Result with a 0.50 maximum |
| --- | ---: | ---: | --- |
| DEMO1 | ₹100 crore | 0.25 | **PASS** |
| DEMO2 | ₹300 crore | 0.75 | **FAIL** |
| DEMO3 | Unreported | Unknown | **MISSING** |

## Install

Use Python 3.10 or later in a virtual environment. Install or upgrade from [PyPI](https://pypi.org/project/indiequity/).

```bash
python -m pip install --upgrade "indiequity>=0.6.0"
indiequity --version
indiequity screen --demo --export demo.xlsx
```

The demo runs offline. Open **Screener Results** and filter by **Status**. The **Screen guide** tab explains the thresholds and units. A **FAIL** row can also have missing values. An **ERROR** row means the lookup or calculation failed. Check **Notes** for details.

## Which filing could a backtest see at 09:15?

A fictional issuer reports ₹100 crore in consolidated revenue. The BSE feed delivers the number at 09:12 IST, the NSE feed at 09:17. A later filing changes the number to ₹96 crore. [Run in Colab](https://colab.research.google.com/github/AnonyyMouse/indiequity/blob/main/notebooks/filings_asof.ipynb) or [read the results on GitHub](https://github.com/AnonyyMouse/indiequity/blob/main/notebooks/filings_asof.ipynb).

```python
import indiequity as ie

events = ie.demo_filings()
cutoff = "2026-05-21T09:15:00+05:30"
assert ie.filings_asof(events, cutoff, sources={"NSE"}).empty
both = ie.filings_asof(events, cutoff, sources={"NSE", "BSE"})
assert both["value"].tolist() == ["100"]
```

Use the [example CSV](https://raw.githubusercontent.com/AnonyyMouse/indiequity/main/src/indiequity/filings-demo.csv) as a template for a local history.

```bash
indiequity filings --demo
indiequity filings --demo --sources NSE
indiequity filings filings-demo.csv --as-of 2026-06-11T10:00:00+05:30 --sources NSE,BSE
```

- The CLI prints a JSON array. An empty array means no matching receipts yet. CSV amounts stay as decimal text to preserve precision. Invalid input exits with code 2.
- Each row covers one issuer, period start and end, scope and metric including units. Use the nine example columns, ISO date strings, exact feed names and receipt times with UTC offsets. Use the same nonnegative integer revision for copies on different feeds. Increase it for a correction. A conflicting value for the same visible revision raises an error.
- At an inclusive cutoff the highest received revision wins. A late copy of the original cannot undo a correction. For duplicates the earliest receipt wins, then the source name and input order.
- Supply your own version history and the time each observation reached your process. Allow for processing delays when choosing a cutoff. This tool cannot recover past filings from today's feed or decide which trading session to use.

**Have a different format?** [Share invented rows](https://github.com/AnonyyMouse/indiequity/issues/new?template=filings.md) or [help turn a wide quarterly table into a filing history](https://github.com/AnonyyMouse/indiequity/issues/14).

## Run your own watchlist

```bash
indiequity screen --symbols "TCS,INFY,ITC.BO" --preset high-compounder --export shortlist.csv
indiequity screen --watchlist watchlist.csv --export review.xlsx
```

Save a UTF-8 CSV like this or download the [sample](https://raw.githubusercontent.com/AnonyyMouse/indiequity/main/docs/watchlist.csv).

```csv
Symbol,Exchange
TCS,NSE
INFY,NSE
ITC,BSE
```

- Use one of `Symbol`, `Ticker`, `Trading Symbol` or `Instrument`. The optional `Exchange` column accepts NSE or BSE. Bare symbols default to NSE. `TCS`, `NSE:TCS` and `TCS.NS` share one lookup. `TCS.BO` is a separate listing. Use a symbol supported by the market feed.
- The file is read locally. Live lookups send ticker symbols to Yahoo Finance through yfinance. The tool ignores extra columns such as quantity and cost. Use a separate file for your export.
- Choose `quality-smallcap` (default), `deep-value` or `high-compounder`. A filter uses the unrounded value. The output retains every distinct listing in input order. A run returns 2 for invalid arguments and 1 if all lookups fail or the export cannot be written. For partial results, inspect the **ERROR** rows.

**Does your CSV use a different header?** [Share the header and one invented row](https://github.com/AnonyyMouse/indiequity/issues/new?template=watchlist.md). Please keep real holdings, broker files and account details private.

## Why a 30% return can turn into 10%

A company reports ₹30 crore of net income in 2025 and ₹10 crore in 2024. The latest balance sheet shows ₹100 crore of equity for 2024. Dividing the two newest figures mixes years. The latest matching year is 2024, so the return on closing equity is **10%**. A 20% minimum excludes this row.

[Run the offline notebook](https://github.com/AnonyyMouse/indiequity/blob/main/notebooks/quickstart_tutorial.ipynb) to inspect the warning, remove the matching year, export the screen to CSV and run a five-year scenario. All inputs are synthetic.

**Upgrading from 0.3.0 or earlier?** Recheck results where statement dates differ. The old calculation could combine different fiscal years without warning. See [issue #8](https://github.com/AnonyyMouse/indiequity/issues/8).

## Try a calculation offline

A manufacturer earns ₹200 crore before interest and tax. Depreciation adds back ₹40 crore, capital expenditure costs ₹70 crore, and another ₹20 crore goes into working capital. At a 25% tax rate, how much free cash flow is left for the firm?

```python
import indiequity as ie

# All amounts in this example use the same unit, ₹ crore.
cash_flow = ie.calculate_fcff_item(
    ebit=200,
    tax_rate=0.25,
    depreciation_and_amortization=40,
    capex=70,
    change_in_operating_nwc=20,
)
assert cash_flow == 100
```

Change the last input to `-20` to model a release of working capital. Cash flow rises to ₹140 crore. This example runs without a market feed.

## Look up a company

Bare symbols use NSE. An explicit `.NS` or `.BO` suffix selects the exchange. These commands use `yfinance` and need network access on the first run.

```bash
indiequity ratios TCS
indiequity dupont TCS.BO --stages 5
indiequity dcf TCS --years 5 --growth 0.08 --wacc 0.12
indiequity dcf TCS --scenarios
indiequity export TCS --output tcs.xlsx
```

The rates above are illustrative. Use `indiequity --help` to find the screener, charts and other commands.

```python
import indiequity as ie

profile = ie.fetch_company_data("TCS")
metrics = ie.calculate_ratios(profile)
print(profile.symbol, metrics.period_date)
print("Market cap", ie.format_crores(metrics.market_cap))
print("ROCE", ie.format_percentage(metrics.roce))
print("Warnings", metrics.warnings)
```

## Feed a script with JSON

```bash
indiequity ratios TCS --json > ratios.json
python -c 'import json; r = json.load(open("ratios.json")); print(r["symbol"], r["result"]["roe"])'
indiequity dcf TCS --json > valuation.json
```

Check the exit status before reading a report. Success writes one JSON object to stdout. Errors go to stderr and return a nonzero exit code. A version 1 report has `schema_version`, `symbol`, `period_end`, `currency`, `data_quality_warnings`, `mode` and `result`. Monetary amounts use base currency units. A ratio of `0.15` means 15%. Undefined ratios and invalid sensitivity cells appear as `null`.

| Command with `--json` | Mode | Example path within `result` |
| --- | --- | --- |
| `ratios TCS` | `ratios` | `capital_structure.market_cap` |
| `dcf TCS` | `dcf` | `bridge.intrinsic_value_per_share` |
| `dcf TCS --scenarios` | `scenarios` | `Base.annual_forecasts[0].fcff` |
| `dcf TCS --reverse` | `reverse` | `implied_5y_cagr` |
| `dcf ICICIBANK` | `residual_income` | `book_value_per_share` |

The DCF sensitivity grid stores WACC row labels in `index`, terminal growth labels in `columns`, and the corresponding values in `data`. Reverse and scenario analyses each use five years.

## Reading the reporting date

- Calculations use the most recent date shared by the income statement and balance sheet. Inspect `metrics.period_date` and `metrics.warnings` for any fallback. `profile.aligned()` returns the selected columns and leaves the original profile intact.
- With no common date, calculations raise `ValueError`. The screen marks the row `ERROR` with the reason in `Notes`. A JSON command writes the error to stderr and exits with no report.
- A missing or stale cash flow leaves supported ratios available. Missing free cash flow and yield appear as `None` in Python and `null` in JSON. Industrial DCF needs matching capital expenditure and depreciation or explicit assumptions for missing inputs.
- A fiscal date identifies the period covered. A historical backtest also needs publication times, revisions and a consistent reporting scope. This package cannot reconstruct what was public on a given trading day.
- [Run the filing-time example](https://github.com/AnonyyMouse/indiequity/blob/main/docs/filing_windows.py) with `python docs/filing_windows.py` from a checkout. It illustrates a Monday holiday, a special Sunday session and a simulated delay between BSE and NSE. The dates come from two NSE circulars linked in the file. The example contains no issuer records.

## Know the limits

- Industrial DCF uses free cash flow to the firm. For banks and lending NBFCs the CLI selects residual income. The toolkit declines a single DCF for classified conglomerates such as ITC and for asset managers.
- The local SQLite cache lasts 24 hours. In Python, pass `use_cache=False` to `fetch_company_data` to request fresh data.
- Public feeds can lag filings, omit line items or mix reporting periods. Some calculations use estimates or zero defaults. Check the period, source statements, warnings and assumptions before comparing results. The built-in ticker lists are examples and can go out of date.
- This project is for research and education. It does not provide investment advice.

## Contribute

Start with the [contributor guide](CONTRIBUTING.md) or [open issues](https://github.com/AnonyyMouse/indiequity/issues). A small, anonymized statement that reproduces a calculation error is especially helpful.

[Changelog](CHANGELOG.md) · [Security policy](SECURITY.md) · [MIT license](https://github.com/AnonyyMouse/indiequity/blob/main/LICENSE)
