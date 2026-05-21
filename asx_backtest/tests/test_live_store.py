import pandas as pd

from src.dashboard_sampling import downsample_equity_curve_for_dashboard
from src.live_store import connect_live_db, initialise_live_db, insert_trial_result


def test_insert_trial_result(tmp_path):
    db_path = tmp_path / "test_live.sqlite"
    conn = connect_live_db(db_path)
    initialise_live_db(conn)

    daily = pd.DataFrame(
        {
            "date": pd.date_range("2000-01-01", periods=300, freq="B"),
            "equity": [10_000 + i for i in range(300)],
        }
    )
    curve = downsample_equity_curve_for_dashboard(daily, max_points=50)

    summary = {
        "trial_id": 1,
        "seed": 123,
        "status": "completed",
        "error": None,
        "start_date": "2000-01-01",
        "end_date": "2026-05-21",
        "years_tested": 26.4,
        "initial_capital": 10_000,
        "salary_assumption": 100_000,
        "tax_model": "proposed_indexation_cgt",
        "ticker_1": "BHP",
        "ticker_2": "CBA",
        "ticker_3": "CSL",
        "ticker_4": "WES",
        "ticker_5": "MQG",
        "weight_1": 0.20,
        "weight_2": 0.20,
        "weight_3": 0.20,
        "weight_4": 0.20,
        "weight_5": 0.20,
        "starting_sleeve_1": 2_000,
        "starting_sleeve_2": 2_000,
        "starting_sleeve_3": 2_000,
        "starting_sleeve_4": 2_000,
        "starting_sleeve_5": 2_000,
        "ending_mark_to_market": 20_000,
        "ending_after_tax_liquidation": 19_000,
        "absolute_return": 9_000,
        "total_return_pct": 0.90,
        "after_tax_cagr": 0.025,
        "max_drawdown": -0.25,
        "number_of_trades": 10,
        "buy_count": 5,
        "sell_count": 5,
        "brokerage_paid": 100,
        "tax_paid": 900,
        "unpaid_tax_liability": 0,
        "average_cash_pct": 0.25,
        "average_market_exposure": 0.75,
        "buy_hold_ending_after_tax_liquidation": 18_000,
        "buy_hold_after_tax_cagr": 0.022,
        "buy_hold_brokerage_paid": 100,
        "buy_hold_tax_paid": 800,
        "excess_cagr_vs_buy_hold": 0.003,
    }

    insert_trial_result(conn, summary, curve)

    row_count = conn.execute("SELECT COUNT(*) FROM trials").fetchone()[0]
    curve_count = conn.execute("SELECT COUNT(*) FROM trial_equity_points").fetchone()[0]

    assert row_count == 1
    assert curve_count <= 50
    conn.close()
