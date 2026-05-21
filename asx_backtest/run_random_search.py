from __future__ import annotations

import argparse
from pathlib import Path

from src.random_search import RandomSearchOptions, run_random_search


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run ASX 200-day moving average random portfolio search with A200 benchmark")
    parser.add_argument("--db", default="outputs/live/live_results.sqlite", help="SQLite live results path")
    parser.add_argument("--max-trials", type=int, default=1000, help="Maximum completed trial rows")
    parser.add_argument("--max-runtime-seconds", type=int, default=None, help="Optional wall-clock limit")
    parser.add_argument("--config", default="config.yaml", help="Config YAML path")
    parser.add_argument("--seed", type=int, default=None, help="Override random seed")
    parser.add_argument(
        "--dashboard-equity-points",
        type=int,
        default=None,
        help="Downsampled dashboard points per trial",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_random_search(
        RandomSearchOptions(
            db_path=Path(args.db),
            max_trials=args.max_trials,
            max_runtime_seconds=args.max_runtime_seconds,
            config_path=Path(args.config),
            seed=args.seed,
            dashboard_equity_points=args.dashboard_equity_points,
        )
    )


if __name__ == "__main__":
    main()
