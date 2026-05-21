from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect completed ASX backtest results")
    parser.add_argument("--db", default="outputs/live/live_results.sqlite")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--metric", default="after_tax_cagr")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    db_path = Path(args.db)
    if not db_path.exists():
        raise SystemExit(f"Database does not exist: {db_path}")

    allowed_metrics = {
        "after_tax_cagr",
        "total_return_pct",
        "absolute_return",
        "excess_cagr_vs_buy_hold",
        "excess_cagr_vs_a200_200dma",
    }
    if args.metric not in allowed_metrics:
        raise SystemExit(f"Metric must be one of: {', '.join(sorted(allowed_metrics))}")

    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(
            f"""
            SELECT trial_id, tax_model, start_date, end_date,
                   ticker_1, weight_1, ticker_2, weight_2, ticker_3, weight_3,
                   ticker_4, weight_4, ticker_5, weight_5,
                   ending_after_tax_liquidation, absolute_return, total_return_pct,
                   after_tax_cagr, max_drawdown, brokerage_paid, tax_paid,
                   excess_cagr_vs_buy_hold,
                   benchmark_ticker, benchmark_cagr, benchmark_total_return_pct,
                   benchmark_max_drawdown, benchmark_brokerage_paid, benchmark_tax_paid,
                   excess_cagr_vs_a200_200dma
            FROM trials
            WHERE status = 'completed'
            ORDER BY {args.metric} DESC
            LIMIT ?
            """,
            conn,
            params=(args.limit,),
        )
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
