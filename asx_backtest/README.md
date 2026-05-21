# ASX 200-Day Moving Average Random Backtest

This project implements the experiment described in `../asx_200dma_random_backtest_web_dashboard_spec.md`.

The eligible universe is ASX-listed instruments, not only ordinary shares. If
the configured universe and price data include them, trials may select ETFs,
LICs, listed trusts, index products, and other Australian investment vehicles
listed on the ASX.

Each result is also compared with a configurable A200 benchmark. By default
that benchmark uses ticker `A200` and runs the same fixed 200-day moving average
/ 5-day confirmation buy-sell rule as a single-instrument sleeve. Because A200
is a tradeable ASX-listed ETF, the benchmark applies the same CommSec brokerage
and tax model as the trial.

The strategy rule is fixed:

- Buy when adjusted close is above the 200-day moving average for 5 consecutive trading days.
- Sell when adjusted close is below the 200-day moving average for 5 consecutive trading days.
- Each selected instrument has its own starting capital sleeve.
- No scheduled rebalancing, no leverage, no shorting, and no strategy parameter optimisation.

## Data Assumptions

The code supports CSV price files in `data/prices`, one file per ticker, with at least:

```text
date,adjusted_close,volume
```

For the default A200 benchmark, provide `data/prices/A200.csv` with the same
minimum columns. The benchmark ticker can be changed in `config.yaml`.

Optional columns such as `open`, `high`, `low`, `close`, `dividends`, and split/corporate-action fields can be added later.

Point-in-time universe data can be supplied at `data/universes/asx_universe.csv` with:

```text
ticker,start_date,end_date,instrument_type
```

`instrument_type` is optional metadata and is not filtered by default. Example
values might include `ordinary_share`, `etf`, `lic`, `listed_trust`,
`index_product`, or another provider-specific category.

If no real data is available, the runner uses generated mock prices so the project and dashboard can be smoke-tested. That mode is explicitly labelled as a simplified surviving-instrument universe and is not suitable for research conclusions.

## Install

```powershell
python -m venv .env
.\.env\Scripts\python.exe -m pip install -r requirements.txt
```

## Run a Simulation

From this `asx_backtest` directory:

```powershell
.\.env\Scripts\python.exe run_random_search.py --db outputs/live/live_results.sqlite --max-trials 10000 --max-runtime-seconds 3600
```

On Windows, you can also double-click:

```text
run.bat
```

That creates `.env` if needed, installs requirements, starts the dashboard,
opens the browser, and starts the random search using:

```text
outputs\live\live_results.sqlite
```

For a quick smoke run:

```powershell
.\.env\Scripts\python.exe run_random_search.py --db outputs/live/live_results.sqlite --max-trials 15 --max-runtime-seconds 60
```

The default config evaluates each sampled random portfolio under:

- `no_tax`
- `current_cgt`
- `proposed_indexation_cgt`

Each tax scenario is saved as its own completed trial row.

## Run the Dashboard

In a second terminal, from this `asx_backtest` directory:

```powershell
.\.env\Scripts\python.exe web/dashboard_app.py --db outputs/live/live_results.sqlite --port 8050
```

Open:

```text
http://127.0.0.1:8050
```

## Tests

```powershell
.\.env\Scripts\python.exe -m pytest
```

## Current Prototype Limitations

- Historical tax rates default to the simplified 2025-26 resident tax table unless a CSV tax table is supplied.
- CPI defaults to a synthetic quarterly series unless a CPI CSV is supplied.
- Capital losses are applied within each financial year; carry-forward losses are not yet modelled.
- Tax payments are deducted from idle sleeve cash first; if there is insufficient idle cash, a portfolio-level tax deficit is tracked rather than forcing sales.
- The default A200 benchmark needs A200 price history covering each trial window. If the configured data does not cover a 20-30 year trial, benchmark fields are left blank and `benchmark_error` records the reason.
- Mock data is only for testing the software path.
