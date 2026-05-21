from __future__ import annotations

import random
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.backtest import run_buy_and_hold_comparison, run_sleeve_backtest, run_tradeable_200dma_benchmark
from src.config import PROJECT_ROOT, load_config, resolve_project_path
from src.dashboard_sampling import downsample_equity_curve_for_dashboard
from src.data_loader import PriceDataPortal, build_price_data_portal
from src.live_store import (
    connect_live_db,
    count_trials,
    initialise_live_db,
    insert_failed_trial,
    insert_trial_result,
    next_trial_id,
    update_run_state,
)
from src.tax import load_cpi_series, load_tax_table
from src.universe import UniverseProvider, build_universe_provider
from src.weights import random_allocation_weights


@dataclass
class RandomSearchOptions:
    db_path: Path
    max_trials: int
    max_runtime_seconds: int | None
    config_path: Path | None = None
    seed: int | None = None
    dashboard_equity_points: int | None = None


def run_random_search(options: RandomSearchOptions) -> None:
    project_root = PROJECT_ROOT
    config = load_config(options.config_path)
    if options.seed is not None:
        config["random_search"]["seed"] = options.seed
    if options.dashboard_equity_points is not None:
        config["random_search"]["dashboard_equity_points"] = options.dashboard_equity_points

    rng = random.Random(int(config["random_search"]["seed"]))
    price_portal = build_price_data_portal(config, project_root)
    universe_provider = build_universe_provider(config, project_root, price_portal)
    tax_table = load_tax_table(resolve_project_path(config["tax"]["current_tax_table"], project_root))
    end_date = price_portal.latest_available_date()
    cpi_series = load_cpi_series(
        resolve_project_path(config["tax"]["cpi_file"], project_root),
        start_date="1900-01-01",
        end_date=end_date + pd.Timedelta(days=370),
    )

    conn = connect_live_db(options.db_path)
    initialise_live_db(conn)
    started = time.monotonic()
    update_run_state(
        conn,
        status="running",
        started_at=pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M:%S"),
        universe_mode=_combined_universe_mode(price_portal, universe_provider),
        universe_warning=_combined_universe_warning(price_portal, universe_provider),
    )

    completed_new = 0
    failed_new = 0
    print(f"Writing live results to {options.db_path}")
    warning = _combined_universe_warning(price_portal, universe_provider)
    if warning:
        print(f"Data warning: {warning}")

    try:
        while completed_new < options.max_trials:
            elapsed = time.monotonic() - started
            if options.max_runtime_seconds is not None and elapsed >= options.max_runtime_seconds:
                break

            trial_seed = rng.randint(0, 2**31 - 1)
            try:
                portfolio = _sample_portfolio(
                    rng=rng,
                    config=config,
                    price_portal=price_portal,
                    universe_provider=universe_provider,
                    end_date=end_date,
                )
                for tax_model in config["random_search"]["tax_models"]:
                    if completed_new >= options.max_trials:
                        break
                    elapsed = time.monotonic() - started
                    if options.max_runtime_seconds is not None and elapsed >= options.max_runtime_seconds:
                        break

                    trial_id = next_trial_id(conn)
                    result = run_sleeve_backtest(
                        trial_id=trial_id,
                        tickers=portfolio["tickers"],
                        weights=portfolio["weights"],
                        prices_by_ticker=portfolio["prices_by_ticker"],
                        start_date=portfolio["start_date"],
                        end_date=end_date,
                        initial_capital=float(config["initial_capital"]),
                        tax_model=tax_model,
                        tax_table=tax_table,
                        salary=float(config["salary"]),
                        cpi_series=cpi_series,
                        indexation_loss_mode=config["tax"]["indexation_loss_mode"],
                    )
                    buy_hold = run_buy_and_hold_comparison(
                        trial_id=trial_id,
                        tickers=portfolio["tickers"],
                        weights=portfolio["weights"],
                        prices_by_ticker=portfolio["prices_by_ticker"],
                        start_date=portfolio["start_date"],
                        end_date=end_date,
                        initial_capital=float(config["initial_capital"]),
                        tax_model=tax_model,
                        tax_table=tax_table,
                        salary=float(config["salary"]),
                        cpi_series=cpi_series,
                        indexation_loss_mode=config["tax"]["indexation_loss_mode"],
                    )
                    benchmark = _run_benchmark_if_enabled(
                        config=config,
                        price_portal=price_portal,
                        trial_id=trial_id,
                        start_date=portfolio["start_date"],
                        end_date=end_date,
                        tax_model=tax_model,
                        tax_table=tax_table,
                        salary=float(config["salary"]),
                        cpi_series=cpi_series,
                    )

                    summary = result.summary
                    summary.update(buy_hold)
                    summary.update(benchmark)
                    summary["seed"] = trial_seed
                    summary["universe_mode"] = _combined_universe_mode(price_portal, universe_provider)
                    summary["universe_warning"] = warning
                    summary["excess_cagr_vs_buy_hold"] = (
                        summary["after_tax_cagr"] - buy_hold["buy_hold_after_tax_cagr"]
                    )
                    if benchmark.get("benchmark_cagr") is not None:
                        summary["excess_cagr_vs_a200_200dma"] = (
                            summary["after_tax_cagr"] - benchmark["benchmark_cagr"]
                        )
                    if benchmark.get("benchmark_total_return_pct") is not None:
                        summary["excess_total_return_pct_vs_a200_200dma"] = (
                            summary["total_return_pct"] - benchmark["benchmark_total_return_pct"]
                        )

                    curve = downsample_equity_curve_for_dashboard(
                        result.daily_equity,
                        max_points=int(config["random_search"]["dashboard_equity_points"]),
                    )
                    insert_trial_result(conn, summary, curve, trades=result.trades)
                    completed_new += 1
                    _update_progress_state(conn, started, status="running")

            except Exception as exc:
                trial_id = next_trial_id(conn)
                insert_failed_trial(
                    conn,
                    trial_id=trial_id,
                    seed=trial_seed,
                    error=repr(exc),
                    universe_mode=_combined_universe_mode(price_portal, universe_provider),
                    universe_warning=warning,
                )
                failed_new += 1
                _update_progress_state(conn, started, status="running")
                print(f"Trial failed: {exc!r}")

        _update_progress_state(conn, started, status="completed")
    finally:
        conn.close()

    print(f"Completed {completed_new} new trials; failed {failed_new} new trials.")


def _sample_portfolio(
    rng: random.Random,
    config: dict,
    price_portal: PriceDataPortal,
    universe_provider: UniverseProvider,
    end_date: pd.Timestamp,
) -> dict:
    min_years = float(config["random_search"]["min_years"])
    max_years = float(config["random_search"]["max_years"])
    min_days = round(min_years * 365.25)
    max_days = round(max_years * 365.25)
    requested_start = end_date - pd.Timedelta(days=rng.randint(min_days, max_days))

    strategy = config["strategy"]
    min_history_days = int(strategy["moving_average_days"]) + int(strategy["confirmation_days"]) + 5
    eligible = universe_provider.eligible_tickers(requested_start, end_date, min_history_days)
    stocks_per_trial = int(strategy["stocks_per_trial"])
    if len(eligible) < stocks_per_trial:
        raise ValueError(
            f"Only {len(eligible)} eligible tickers for {requested_start.date()}, "
            f"need {stocks_per_trial}"
        )

    tickers = rng.sample(eligible, stocks_per_trial)
    weights = random_allocation_weights(
        rng=rng,
        stocks_per_trial=stocks_per_trial,
        min_weight=float(config["weights"]["min_weight"]),
        max_weight=float(config["weights"]["max_weight"]),
        step=float(config["weights"]["step"]),
    )
    prices_by_ticker = {ticker: price_portal.get_prices(ticker) for ticker in tickers}
    return {
        "start_date": requested_start,
        "tickers": tickers,
        "weights": weights,
        "prices_by_ticker": prices_by_ticker,
    }


def _run_benchmark_if_enabled(
    config: dict,
    price_portal: PriceDataPortal,
    trial_id: int,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    tax_model: str,
    tax_table,
    salary: float,
    cpi_series,
) -> dict:
    benchmark_config = config.get("benchmark", {})
    if not benchmark_config.get("enabled", False):
        return {}

    ticker = str(benchmark_config.get("ticker", "")).upper()
    if not ticker:
        raise ValueError("benchmark.enabled is true but benchmark.ticker is blank")

    name = str(benchmark_config.get("name", ticker))
    try:
        prices = price_portal.get_prices(ticker)
        return run_tradeable_200dma_benchmark(
            trial_id=trial_id,
            ticker=ticker,
            name=name,
            prices=prices,
            start_date=start_date,
            end_date=end_date,
            initial_capital=float(config["initial_capital"]),
            tax_model=tax_model,
            tax_table=tax_table,
            salary=salary,
            cpi_series=cpi_series,
            indexation_loss_mode=config["tax"]["indexation_loss_mode"],
            moving_average_days=int(config["strategy"]["moving_average_days"]),
            confirmation_days=int(config["strategy"]["confirmation_days"]),
        )
    except Exception as exc:
        return {
            "benchmark_ticker": ticker,
            "benchmark_name": name,
            "benchmark_error": repr(exc),
        }


def _update_progress_state(conn, started: float, status: str) -> None:
    elapsed = time.monotonic() - started
    completed_total = count_trials(conn, "completed")
    failed_total = count_trials(conn, "failed")
    trials_per_minute = completed_total / (elapsed / 60.0) if elapsed > 0 else 0.0
    update_run_state(
        conn,
        status=status,
        completed_trials=completed_total,
        failed_trials=failed_total,
        elapsed_seconds=elapsed,
        trials_per_minute=trials_per_minute,
    )


def _combined_universe_mode(
    price_portal: PriceDataPortal,
    universe_provider: UniverseProvider,
) -> str:
    return f"{price_portal.universe_mode}/{universe_provider.universe_mode}"


def _combined_universe_warning(
    price_portal: PriceDataPortal,
    universe_provider: UniverseProvider,
) -> str:
    parts = [
        getattr(price_portal, "universe_warning", ""),
        getattr(universe_provider, "warning", ""),
    ]
    return " ".join(part for part in parts if part)
