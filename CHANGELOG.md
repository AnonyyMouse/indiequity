# Changelog

All notable changes to `indiequity` will be documented in this file.

## [0.6.0] - 2026-12-29

### Added

- Replay a local filing history with `indiequity filings` or `filings_asof` in Python. Select feeds and a cutoff with an explicit UTC offset. The snapshot keeps standalone figures separate from consolidated ones and uses only revisions received by that time.
- Try `indiequity filings --demo` and the [worked notebook](https://github.com/AnonyyMouse/indiequity/blob/main/notebooks/filings_asof.ipynb) with two synthetic feeds. The example illustrates a late delivery and a later correction. The package does not supply historical filing timestamps or a trading calendar.

## [0.5.0] - 2026-12-29

### Added

- Screen a comma-separated list with `screen --symbols "TCS,INFY,ITC.BO"` or read a local CSV with `screen --watchlist watchlist.csv`. Duplicate listings share one lookup. NSE and BSE listings remain distinct.
- Run `indiequity screen --demo --export demo.xlsx` offline. CSV and Excel exports retain every result, its fiscal period and the reasons for exclusion. Excel includes filters and a guide to the selected thresholds.
- Python callers can use `read_watchlist`, `parse_symbols`, `StockScreener.screen_profiles` and `export_screener_to_csv`.

### Changed

- Use column names when reading results. The first columns are now `Symbol`, `Status`, `Period` and `Notes`. The existing `Passed` flag is true only for `PASS`. Known violations take precedence over missing inputs. Check `Notes` for both. Lookup and calculation errors have status `ERROR`.
- Invalid screen inputs now stop before fetching data. If every lookup fails, the CLI writes any requested report and exits with code 1.

### Fixed

- Debt ratios and derived enterprise value need reported total debt or both short- and long-term debt. An explicit zero remains valid. Missing EBIT or current liabilities can leave ratios such as ROCE unavailable. The legacy numeric valuation inputs still use estimates where indicated by warnings.
- A company with no usable market cap could pass a small-cap screen. Active filters now reject missing or non-finite inputs, explain the failure in `Notes` and still accept a genuine zero ratio at an inclusive threshold. Missing quotes appear as blank cells in screen exports and `N/A` in the CLI.
- When the feed omits enterprise value, the calculation needs a market cap or a valid price and share count. Net debt alone used to produce a misleading EV/EBITDA. Check for `None` in the market cap and enterprise value fields of calculated ratios, or `null` in JSON. A reported enterprise value is still usable on its own.

## [0.4.1] - 2026-12-28

### Installation

- Install or upgrade from PyPI with `python -m pip install --upgrade "indiequity>=0.4.1"`. Check the installed version with `indiequity --version`.
- Stable releases now build and test the wheel before publishing to PyPI. The calculations are unchanged from 0.4.0.
- If you are upgrading from 0.2.2, review the JSON options and the changes to fiscal dates and missing inputs below.

## [0.4.0] - 2026-12-28

### Fixed

- [#8](https://github.com/AnonyyMouse/indiequity/issues/8) fixes a screen that could divide newer earnings by older equity. Calculations match the fiscal dates of income and balance sheets, warn on fallback and reject disjoint dates. Review historical outputs from affected versions.
- Cash flow inputs must match the chosen date. The annual working capital comparison skips gaps. Missing net income leaves ROE unavailable. Actual zero values remain distinct from missing data.
- The quickstart now runs offline on a synthetic company, including a CSV export and an industrial DCF scenario.

### Migration

- Fetched statement columns use ISO calendar dates. `available_periods` contains the dates shared by both primary statements. Use `profile.aligned()` for the current analysis view.
- Check for `None` before formatting net income, EBITDA, cash flow items or the working capital change. Catch `ValueError` for invalid, duplicate or disjoint primary dates. Missing DCF inputs need explicit assumptions.
- JSON keeps the version 1 envelope. Check the exit status first and inspect `data_quality_warnings` and the result's `warnings` when present.

## [0.3.0] - 2026-12-27

### Added

- `indiequity ratios` and `indiequity dcf` accept `--json` for scripts. Reports include the selected model, fiscal period, feed warnings and raw calculation results. See [#5](https://github.com/AnonyyMouse/indiequity/issues/5).
- GitHub Actions runs offline tests and checks the installed CLI on Python 3.10, 3.12 and 3.14.

### Changed

- `RatioMetrics.total_assets` returns the reported balance sheet total, or `None` if absent. Earlier versions returned current assets.
- A combined cash and short-term investments line counts once in both balance sheet periods. When only the combined line is available, the full amount stays in the cash bucket.
- Missing or zero interest expense yields `None` for coverage. Screens with a minimum coverage threshold now exclude these entries. Older versions could report 999×.
- The CLI rejects incompatible valuation flags and missing primary statements. Bank valuations now respect `--years` and `--terminal-growth`.

## [0.2.2] - 2026-11-11

- Added `indiequity --version`, its short form `-v` and CLI tests.

## [0.2.1] - Final Financial Methodology Corrections & Validation
### Fixed & Corrected
- **Residual Income Retention Ratio (Phase 1)**: Corrected sustainable growth identity to `RetentionRatio = g / ROE` and `PayoutRatio = 1 - (g / ROE)`. Book value accretion, EPS, dividends, and residual income now reconcile exactly to perpetual growth identities.
- **Model Routing & Categorization (Phase 2)**: Disentangled Asset Managers (`ASSET_MANAGER`) and Conglomerates (`CONGLOMERATE`) from banks/lenders. Rejects inappropriate industrial DCF and banking RIM with explicit `MODEL_NOT_SUPPORTED` error rather than generating misleading valuations.
- **FCFF Working Capital Movement (Phase 3)**: Faithful preservation of zero and negative working capital movements (`FCFF = EBIT * (1 - t) + D&A - CapEx - ΔNWC`). Negative change in NWC (+₹20 Cr cash release) correctly yields ₹140 Cr FCFF without generic revenue substitution.
- **WACC Borrowing Cost & Shares (Phase 4)**: Unclamped borrowing cost constraints; explicit error on negative or non-viable debt costs; documented `INFERRED_FROM_MCAP_AND_PRICE` share count metadata.
- **Mathematically Verified Reverse DCF (Phase 5)**: Enforced strict numerical round-trip tolerance (`abs(P_recalc - P_target) / P_target < 0.001`), verifying that recovered implied growth reproduces target market price.
- **Real-World Validation (Phase 7)**: Validated against Polycab India (5Y/10Y FCFF), TCS (IT Services FCFF), and ICICI Bank (Residual Income & Justified P/B).

## [0.2.0] - Valuation Engine Overhaul & Financial Methodology Repair
### Fixed & Corrected
- **FCFF Formulation**: Replaced mechanical proxy with corporate finance identity: `FCFF = EBIT * (1 - t) + D&A - CapEx - ΔOperating_NWC`.
- **Negative FCFF Preservation**: Retained genuine negative cash flows without replacing them with arbitrary positive numbers.
- **Explicit Annual Projections**: Replaced simplistic 12% single-growth compounding with line-by-line forecasts (Revenue, Margins, Taxes, CapEx, ΔNWC, Reinvestment Rate, and ROIC) for 5-year and 10-year horizons.
- **WACC Estimation & Capital Structure**: Calculated WACC using market capitalization and explicit interest-bearing debt; removed arbitrary clamping; added validation error when terminal growth >= WACC.
- **Sustainable Terminal Value**: Linked perpetual Gordon growth to sustainable terminal reinvestment (`g / Terminal_ROIC`), preventing inflated terminal values.
- **Enterprise-to-Equity Bridge**: Reconciled EV to Equity Value by accounting for liquid cash, interest-bearing debt, lease obligations, and minority interests.
- **Data Quality & Period Ordering**: Chronologically sorted balance sheet and P&L statements (newest to oldest); eliminated silent replacement of missing items with zero.

### Added
- **Financial Institutions Routing**: Blocked industrial FCFF/WACC DCF on Banks/NBFCs; introduced Residual Income Model (RIM) and Justified P/B valuation.
- **Reverse DCF**: Implemented market-implied growth solver (`reverse_dcf()`) to quantify growth expectations embedded in current stock price.
- **Scenario Analysis**: Added Bear, Base, and Bull valuation cases with explicit deviations in growth, margins, and cost of capital.
- **Excel Export Overhaul**: Added explicit forecast schedules and comprehensive EV-to-equity reconciliation tabs in generated `.xlsx` workbooks.
- **Rigorous Test Suite**: Expanded unit tests to 24 tests covering the worked ₹100 Cr FCFF example, missing data rejection, monotonic sensitivity, and bank routing.

## [0.1.0] - Initial Release
- Fundamental public financial data ingestion for NSE and BSE equities.
- Financial ratios: ROE, ROCE, D/E, Interest Coverage, and FCF Yield in ₹ Crores.
- 3-Stage and 5-Stage DuPont ROE decomposition.
- Stock screener with configurable filters and investment presets.
- 5-Year FCFF DCF model with a 2D sensitivity table (WACC vs. g).
- Matplotlib chart generation (DuPont bar chart, DCF waterfall).
- Multi-tab Excel export (`.xlsx`) via openpyxl.
- Interactive terminal CLI using Rich and Typer.
- Offline unit tests with mock small-cap financial fixtures.
