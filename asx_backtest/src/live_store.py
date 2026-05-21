from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

from src.backtest import TradeEvent, trade_event_to_dict


TRIAL_COLUMNS = [
    "trial_id",
    "seed",
    "status",
    "error",
    "start_date",
    "end_date",
    "years_tested",
    "initial_capital",
    "salary_assumption",
    "tax_model",
    "ticker_1",
    "ticker_2",
    "ticker_3",
    "ticker_4",
    "ticker_5",
    "weight_1",
    "weight_2",
    "weight_3",
    "weight_4",
    "weight_5",
    "starting_sleeve_1",
    "starting_sleeve_2",
    "starting_sleeve_3",
    "starting_sleeve_4",
    "starting_sleeve_5",
    "ending_mark_to_market",
    "ending_after_tax_liquidation",
    "absolute_return",
    "total_return_pct",
    "after_tax_cagr",
    "max_drawdown",
    "number_of_trades",
    "buy_count",
    "sell_count",
    "brokerage_paid",
    "tax_paid",
    "unpaid_tax_liability",
    "average_cash_pct",
    "average_market_exposure",
    "buy_hold_ending_after_tax_liquidation",
    "buy_hold_after_tax_cagr",
    "buy_hold_brokerage_paid",
    "buy_hold_tax_paid",
    "excess_cagr_vs_buy_hold",
    "benchmark_ticker",
    "benchmark_name",
    "benchmark_ending_value",
    "benchmark_total_return_pct",
    "benchmark_cagr",
    "benchmark_max_drawdown",
    "benchmark_number_of_trades",
    "benchmark_brokerage_paid",
    "benchmark_tax_paid",
    "benchmark_error",
    "excess_cagr_vs_a200_200dma",
    "excess_total_return_pct_vs_a200_200dma",
    "universe_mode",
    "universe_warning",
    "created_at",
]


TRIAL_COLUMN_TYPES = {
    "trial_id": "INTEGER",
    "seed": "INTEGER",
    "status": "TEXT",
    "error": "TEXT",
    "start_date": "TEXT",
    "end_date": "TEXT",
    "years_tested": "REAL",
    "initial_capital": "REAL",
    "salary_assumption": "REAL",
    "tax_model": "TEXT",
    "ticker_1": "TEXT",
    "ticker_2": "TEXT",
    "ticker_3": "TEXT",
    "ticker_4": "TEXT",
    "ticker_5": "TEXT",
    "weight_1": "REAL",
    "weight_2": "REAL",
    "weight_3": "REAL",
    "weight_4": "REAL",
    "weight_5": "REAL",
    "starting_sleeve_1": "REAL",
    "starting_sleeve_2": "REAL",
    "starting_sleeve_3": "REAL",
    "starting_sleeve_4": "REAL",
    "starting_sleeve_5": "REAL",
    "ending_mark_to_market": "REAL",
    "ending_after_tax_liquidation": "REAL",
    "absolute_return": "REAL",
    "total_return_pct": "REAL",
    "after_tax_cagr": "REAL",
    "max_drawdown": "REAL",
    "number_of_trades": "INTEGER",
    "buy_count": "INTEGER",
    "sell_count": "INTEGER",
    "brokerage_paid": "REAL",
    "tax_paid": "REAL",
    "unpaid_tax_liability": "REAL",
    "average_cash_pct": "REAL",
    "average_market_exposure": "REAL",
    "buy_hold_ending_after_tax_liquidation": "REAL",
    "buy_hold_after_tax_cagr": "REAL",
    "buy_hold_brokerage_paid": "REAL",
    "buy_hold_tax_paid": "REAL",
    "excess_cagr_vs_buy_hold": "REAL",
    "benchmark_ticker": "TEXT",
    "benchmark_name": "TEXT",
    "benchmark_ending_value": "REAL",
    "benchmark_total_return_pct": "REAL",
    "benchmark_cagr": "REAL",
    "benchmark_max_drawdown": "REAL",
    "benchmark_number_of_trades": "INTEGER",
    "benchmark_brokerage_paid": "REAL",
    "benchmark_tax_paid": "REAL",
    "benchmark_error": "TEXT",
    "excess_cagr_vs_a200_200dma": "REAL",
    "excess_total_return_pct_vs_a200_200dma": "REAL",
    "universe_mode": "TEXT",
    "universe_warning": "TEXT",
    "created_at": "TEXT",
}


def connect_live_db(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def initialise_live_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS run_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            status TEXT NOT NULL,
            started_at TEXT,
            updated_at TEXT,
            completed_trials INTEGER NOT NULL DEFAULT 0,
            failed_trials INTEGER NOT NULL DEFAULT 0,
            elapsed_seconds REAL NOT NULL DEFAULT 0,
            trials_per_minute REAL NOT NULL DEFAULT 0,
            universe_mode TEXT,
            universe_warning TEXT
        );

        INSERT OR IGNORE INTO run_state (
            id, status, started_at, updated_at, completed_trials, failed_trials,
            elapsed_seconds, trials_per_minute
        )
        VALUES (1, 'initialised', datetime('now'), datetime('now'), 0, 0, 0, 0);

        CREATE TABLE IF NOT EXISTS trials (
            trial_id INTEGER PRIMARY KEY,
            seed INTEGER,
            status TEXT NOT NULL,
            error TEXT,
            start_date TEXT,
            end_date TEXT,
            years_tested REAL,
            initial_capital REAL,
            salary_assumption REAL,
            tax_model TEXT,
            ticker_1 TEXT,
            ticker_2 TEXT,
            ticker_3 TEXT,
            ticker_4 TEXT,
            ticker_5 TEXT,
            weight_1 REAL,
            weight_2 REAL,
            weight_3 REAL,
            weight_4 REAL,
            weight_5 REAL,
            starting_sleeve_1 REAL,
            starting_sleeve_2 REAL,
            starting_sleeve_3 REAL,
            starting_sleeve_4 REAL,
            starting_sleeve_5 REAL,
            ending_mark_to_market REAL,
            ending_after_tax_liquidation REAL,
            absolute_return REAL,
            total_return_pct REAL,
            after_tax_cagr REAL,
            max_drawdown REAL,
            number_of_trades INTEGER,
            buy_count INTEGER,
            sell_count INTEGER,
            brokerage_paid REAL,
            tax_paid REAL,
            unpaid_tax_liability REAL,
            average_cash_pct REAL,
            average_market_exposure REAL,
            buy_hold_ending_after_tax_liquidation REAL,
            buy_hold_after_tax_cagr REAL,
            buy_hold_brokerage_paid REAL,
            buy_hold_tax_paid REAL,
            excess_cagr_vs_buy_hold REAL,
            benchmark_ticker TEXT,
            benchmark_name TEXT,
            benchmark_ending_value REAL,
            benchmark_total_return_pct REAL,
            benchmark_cagr REAL,
            benchmark_max_drawdown REAL,
            benchmark_number_of_trades INTEGER,
            benchmark_brokerage_paid REAL,
            benchmark_tax_paid REAL,
            benchmark_error TEXT,
            excess_cagr_vs_a200_200dma REAL,
            excess_total_return_pct_vs_a200_200dma REAL,
            universe_mode TEXT,
            universe_warning TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS trial_equity_points (
            trial_id INTEGER NOT NULL,
            point_index INTEGER NOT NULL,
            date TEXT NOT NULL,
            progress REAL NOT NULL,
            equity REAL NOT NULL,
            PRIMARY KEY (trial_id, point_index),
            FOREIGN KEY (trial_id) REFERENCES trials(trial_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS trades (
            trial_id INTEGER NOT NULL,
            trade_index INTEGER NOT NULL,
            ticker TEXT NOT NULL,
            date TEXT NOT NULL,
            trade_type TEXT NOT NULL,
            shares INTEGER NOT NULL,
            price REAL NOT NULL,
            gross_value REAL NOT NULL,
            brokerage REAL NOT NULL,
            net_cash_flow REAL NOT NULL,
            cash_after REAL NOT NULL,
            realised_gain REAL,
            PRIMARY KEY (trial_id, trade_index),
            FOREIGN KEY (trial_id) REFERENCES trials(trial_id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_trials_status_cagr
            ON trials(status, after_tax_cagr DESC);
        CREATE INDEX IF NOT EXISTS idx_equity_trial
            ON trial_equity_points(trial_id, point_index);
        """
    )
    _ensure_trial_columns(conn)
    conn.commit()


def next_trial_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COALESCE(MAX(trial_id), 0) + 1 FROM trials").fetchone()
    return int(row[0])


def count_trials(conn: sqlite3.Connection, status: str) -> int:
    row = conn.execute("SELECT COUNT(*) FROM trials WHERE status = ?", (status,)).fetchone()
    return int(row[0])


def update_run_state(conn: sqlite3.Connection, **values: Any) -> None:
    if not values:
        return
    values["updated_at"] = values.get("updated_at", _utc_now_sql())
    assignments = ", ".join(f"{key} = ?" for key in values)
    conn.execute(
        f"UPDATE run_state SET {assignments} WHERE id = 1",
        tuple(values.values()),
    )
    conn.commit()


def insert_trial_result(
    conn: sqlite3.Connection,
    summary: dict[str, Any],
    equity_curve: pd.DataFrame,
    trades: list[TradeEvent] | None = None,
) -> None:
    row = {column: summary.get(column) for column in TRIAL_COLUMNS}
    row["created_at"] = row.get("created_at") or _utc_now_sql()

    placeholders = ", ".join("?" for _ in TRIAL_COLUMNS)
    column_sql = ", ".join(TRIAL_COLUMNS)
    update_sql = ", ".join(f"{column} = excluded.{column}" for column in TRIAL_COLUMNS if column != "trial_id")
    conn.execute(
        f"""
        INSERT INTO trials ({column_sql})
        VALUES ({placeholders})
        ON CONFLICT(trial_id) DO UPDATE SET {update_sql}
        """,
        tuple(row[column] for column in TRIAL_COLUMNS),
    )

    trial_id = int(summary["trial_id"])
    conn.execute("DELETE FROM trial_equity_points WHERE trial_id = ?", (trial_id,))
    conn.execute("DELETE FROM trades WHERE trial_id = ?", (trial_id,))

    if not equity_curve.empty:
        points = []
        for idx, record in equity_curve.reset_index(drop=True).iterrows():
            points.append(
                (
                    trial_id,
                    int(idx),
                    pd.Timestamp(record["date"]).strftime("%Y-%m-%d"),
                    float(record["progress"]),
                    float(record["equity"]),
                )
            )
        conn.executemany(
            """
            INSERT INTO trial_equity_points (trial_id, point_index, date, progress, equity)
            VALUES (?, ?, ?, ?, ?)
            """,
            points,
        )

    if trades:
        trade_rows = []
        for idx, trade in enumerate(trades):
            record = trade_event_to_dict(trade)
            trade_rows.append(
                (
                    trial_id,
                    idx,
                    record["ticker"],
                    record["date"],
                    record["trade_type"],
                    int(record["shares"]),
                    float(record["price"]),
                    float(record["gross_value"]),
                    float(record["brokerage"]),
                    float(record["net_cash_flow"]),
                    float(record["cash_after"]),
                    record["realised_gain"],
                )
            )
        conn.executemany(
            """
            INSERT INTO trades (
                trial_id, trade_index, ticker, date, trade_type, shares, price,
                gross_value, brokerage, net_cash_flow, cash_after, realised_gain
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            trade_rows,
        )

    conn.commit()


def insert_failed_trial(
    conn: sqlite3.Connection,
    trial_id: int,
    seed: int,
    error: str,
    universe_mode: str = "",
    universe_warning: str = "",
) -> None:
    summary = {
        "trial_id": trial_id,
        "seed": seed,
        "status": "failed",
        "error": error[:2000],
        "universe_mode": universe_mode,
        "universe_warning": universe_warning,
    }
    insert_trial_result(conn, summary, pd.DataFrame(), trades=[])


def _utc_now_sql() -> str:
    return pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M:%S")


def _ensure_trial_columns(conn: sqlite3.Connection) -> None:
    existing = {
        row["name"] if isinstance(row, sqlite3.Row) else row[1]
        for row in conn.execute("PRAGMA table_info(trials)").fetchall()
    }
    for column in TRIAL_COLUMNS:
        if column in existing or column == "trial_id":
            continue
        column_type = TRIAL_COLUMN_TYPES.get(column, "TEXT")
        conn.execute(f"ALTER TABLE trials ADD COLUMN {column} {column_type}")
