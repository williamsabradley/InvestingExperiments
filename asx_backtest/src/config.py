from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]


DEFAULT_CONFIG: dict[str, Any] = {
    "initial_capital": 10_000,
    "salary": 100_000,
    "strategy": {
        "moving_average_days": 200,
        "confirmation_days": 5,
        "stocks_per_trial": 5,
    },
    "benchmark": {
        "enabled": True,
        "ticker": "A200",
        "name": "A200",
        "exclude_from_random_universe": True,
        "model": "tradeable_instrument_200dma",
    },
    "weights": {
        "min_weight": 0.10,
        "max_weight": 0.40,
        "step": 0.05,
    },
    "random_search": {
        "min_years": 20,
        "max_years": 30,
        "seed": 42,
        "tax_models": ["no_tax", "current_cgt", "proposed_indexation_cgt"],
        "dashboard_equity_points": 150,
        "commit_every_trials": 1,
    },
    "tax": {
        "current_tax_table": "data/tax_rates/australian_resident_tax_rates.csv",
        "cpi_file": "data/cpi/australia_cpi_quarterly.csv",
        "proposed_indexation_mode": "counterfactual_all_history",
        "indexation_loss_mode": "real_gains_nominal_losses",
    },
    "data": {
        "price_dir": "data/prices",
        "universe_file": "data/universes/asx_universe.csv",
        "use_mock_data_if_empty": True,
        "mock_start_date": "1994-01-03",
        "mock_end_date": "2026-05-21",
        "mock_seed": 7,
        "mock_tickers": [
            "BHP",
            "CBA",
            "CSL",
            "WES",
            "MQG",
            "WOW",
            "TLS",
            "RIO",
            "NAB",
            "ANZ",
            "WBC",
            "QAN",
            "WDS",
            "GMG",
            "ALL",
            "REA",
        ],
    },
}


def deep_update(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_update(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = Path(path) if path else PROJECT_ROOT / "config.yaml"
    if not config_path.exists():
        return deepcopy(DEFAULT_CONFIG)

    with config_path.open("r", encoding="utf-8") as fh:
        loaded = yaml.safe_load(fh) or {}
    return deep_update(DEFAULT_CONFIG, loaded)


def resolve_project_path(value: str | Path, project_root: str | Path = PROJECT_ROOT) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return Path(project_root) / path
