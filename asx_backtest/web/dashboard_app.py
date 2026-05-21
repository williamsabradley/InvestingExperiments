from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dash_table, dcc, html
from plotly.colors import sample_colorscale


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


METRIC_OPTIONS = [
    {"label": "After-tax CAGR", "value": "after_tax_cagr"},
    {"label": "Total return %", "value": "total_return_pct"},
    {"label": "Absolute return", "value": "absolute_return"},
    {"label": "Excess CAGR vs buy-and-hold", "value": "excess_cagr_vs_buy_hold"},
    {"label": "Excess CAGR vs A200 200DMA", "value": "excess_cagr_vs_a200_200dma"},
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ASX random backtest live dashboard")
    parser.add_argument("--db", default="outputs/live/live_results.sqlite")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8050)
    return parser.parse_args()


def make_card(title: str, value: str) -> html.Div:
    return html.Div(
        className="metric-card",
        children=[
            html.Div(title, className="metric-title"),
            html.Div(value, className="metric-value"),
        ],
    )


def format_money(value) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"${float(value):,.0f}"


def format_pct(value) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"{float(value) * 100:,.2f}%"


def build_layout(db_path: str) -> html.Div:
    return html.Div(
        className="page",
        children=[
            dcc.Store(id="db-path", data=db_path),
            dcc.Interval(id="refresh-interval", interval=3000, n_intervals=0),
            html.Div(
                className="header",
                children=[
                    html.H1("ASX 200-Day MA Random Portfolio Backtest"),
                    html.P("Live Monte Carlo results from SQLite. Eligible tickers may include ASX-listed shares, ETFs, LICs, listed trusts, index products, and other traded vehicles when present in the configured universe."),
                    html.Div(id="data-warning", className="warning"),
                ],
            ),
            html.Div(id="status-cards", className="card-grid"),
            html.Div(
                className="controls",
                children=[
                    html.Div(
                        className="control",
                        children=[
                            html.Label("Winner metric"),
                            dcc.Dropdown(METRIC_OPTIONS, "after_tax_cagr", id="winner-metric", clearable=False),
                        ],
                    ),
                    html.Div(
                        className="control",
                        children=[
                            html.Label("Curve colour metric"),
                            dcc.Dropdown(METRIC_OPTIONS, "after_tax_cagr", id="colour-metric", clearable=False),
                        ],
                    ),
                    html.Div(
                        className="control",
                        children=[
                            html.Label("X-axis mode"),
                            dcc.RadioItems(
                                [
                                    {"label": "Calendar date", "value": "date"},
                                    {"label": "Normalised progress", "value": "progress"},
                                ],
                                "date",
                                id="x-mode",
                                inline=True,
                            ),
                        ],
                    ),
                    html.Div(
                        className="control",
                        children=[
                            html.Label("Maximum curves displayed"),
                            dcc.Input(id="max-curves", type="number", value=750, min=10, step=10),
                        ],
                    ),
                ],
            ),
            html.Div(
                className="winner-section",
                children=[
                    html.H2("Winning Portfolio So Far"),
                    html.Div(id="winner-summary"),
                    html.H3("Allocation"),
                    html.Div(id="winner-allocation"),
                ],
            ),
            html.Div(
                className="chart-section",
                children=[dcc.Graph(id="equity-curve-chart", config={"displayModeBar": True})],
            ),
            html.Div(
                className="table-section",
                children=[
                    html.H2("Completed Trials"),
                    dash_table.DataTable(
                        id="top-trials-table",
                        page_size=25,
                        sort_action="native",
                        filter_action="native",
                        style_table={"overflowX": "auto"},
                        style_cell={
                            "fontFamily": "Arial, Helvetica, sans-serif",
                            "fontSize": 13,
                            "padding": "7px",
                            "minWidth": "90px",
                            "maxWidth": "180px",
                            "whiteSpace": "normal",
                        },
                        style_header={"fontWeight": "700", "background": "#f2f4f7"},
                    ),
                ],
            ),
        ],
    )


def register_callbacks(app: Dash) -> None:
    @app.callback(
        Output("status-cards", "children"),
        Output("data-warning", "children"),
        Input("refresh-interval", "n_intervals"),
        State("db-path", "data"),
    )
    def update_status_cards(_n, db_path):
        state = read_run_state(db_path)
        elapsed = float(state.get("elapsed_seconds") or 0)
        elapsed_min = elapsed / 60.0
        warning = state.get("universe_warning") or ""
        return [
            make_card("Status", str(state.get("status", "unknown"))),
            make_card("Completed trials", f"{int(state.get('completed_trials') or 0):,}"),
            make_card("Failed trials", f"{int(state.get('failed_trials') or 0):,}"),
            make_card("Elapsed", f"{elapsed_min:,.1f} min"),
            make_card("Trials/min", f"{float(state.get('trials_per_minute') or 0):,.1f}"),
        ], warning

    @app.callback(
        Output("winner-summary", "children"),
        Output("winner-allocation", "children"),
        Input("refresh-interval", "n_intervals"),
        Input("winner-metric", "value"),
        State("db-path", "data"),
    )
    def update_winner(_n, winner_metric, db_path):
        winner_df = read_best_trial(db_path, metric=winner_metric)
        if winner_df.empty:
            return html.Div("No completed trials yet."), html.Div()

        winner = winner_df.iloc[0]
        summary = html.Div(
            className="winner-grid",
            children=[
                make_card("Trial", str(int(winner["trial_id"]))),
                make_card("Start", str(winner["start_date"])),
                make_card("End", str(winner["end_date"])),
                make_card("Years tested", f"{float(winner['years_tested']):.1f}"),
                make_card("Tax model", str(winner["tax_model"])),
                make_card("Final after-tax", format_money(winner["ending_after_tax_liquidation"])),
                make_card("Absolute return", format_money(winner["absolute_return"])),
                make_card("Total return", format_pct(winner["total_return_pct"])),
                make_card("After-tax CAGR", format_pct(winner["after_tax_cagr"])),
                make_card("Max drawdown", format_pct(winner["max_drawdown"])),
                make_card("A200 200DMA CAGR", format_pct(winner.get("benchmark_cagr"))),
                make_card("Excess vs A200 200DMA", format_pct(winner.get("excess_cagr_vs_a200_200dma"))),
                make_card("Brokerage", format_money(winner["brokerage_paid"])),
                make_card("Tax paid", format_money(winner["tax_paid"])),
                make_card("Trades", f"{int(winner['number_of_trades'] or 0):,}"),
            ],
        )

        allocation_rows = []
        for i in range(1, 6):
            weight = float(winner[f"weight_{i}"])
            allocation_rows.append(
                {
                    "Ticker": winner[f"ticker_{i}"],
                    "Weight": f"{weight:.0%}",
                    "Starting sleeve": format_money(winner[f"starting_sleeve_{i}"]),
                }
            )

        allocation = dash_table.DataTable(
            columns=[
                {"name": "Ticker", "id": "Ticker"},
                {"name": "Weight", "id": "Weight"},
                {"name": "Starting sleeve", "id": "Starting sleeve"},
            ],
            data=allocation_rows,
            style_table={"maxWidth": "560px"},
            style_cell={"fontFamily": "Arial", "fontSize": 14, "padding": "7px"},
            style_header={"fontWeight": "700", "background": "#f2f4f7"},
        )
        return summary, allocation

    @app.callback(
        Output("equity-curve-chart", "figure"),
        Input("refresh-interval", "n_intervals"),
        Input("winner-metric", "value"),
        Input("colour-metric", "value"),
        Input("x-mode", "value"),
        Input("max-curves", "value"),
        State("db-path", "data"),
    )
    def update_equity_chart(_n, winner_metric, colour_metric, x_mode, max_curves, db_path):
        winner_df = read_best_trial(db_path, metric=winner_metric)
        best_trial_id = None if winner_df.empty else int(winner_df.iloc[0]["trial_id"])
        trial_ids = read_curve_trial_ids(db_path, max_curves=int(max_curves or 750), metric=colour_metric)
        curves = read_equity_curves(db_path, trial_ids, colour_metric)
        return build_equity_curve_figure(curves, best_trial_id, x_mode, colour_metric)

    @app.callback(
        Output("top-trials-table", "data"),
        Output("top-trials-table", "columns"),
        Input("refresh-interval", "n_intervals"),
        Input("winner-metric", "value"),
        State("db-path", "data"),
    )
    def update_top_trials_table(_n, winner_metric, db_path):
        df = read_top_trials(db_path, metric=winner_metric, limit=500)
        if df.empty:
            return [], []

        display_cols = [
            "trial_id",
            "start_date",
            "end_date",
            "years_tested",
            "tax_model",
            "ticker_1",
            "weight_1",
            "ticker_2",
            "weight_2",
            "ticker_3",
            "weight_3",
            "ticker_4",
            "weight_4",
            "ticker_5",
            "weight_5",
            "ending_after_tax_liquidation",
            "absolute_return",
            "total_return_pct",
            "after_tax_cagr",
            "max_drawdown",
            "number_of_trades",
            "brokerage_paid",
            "tax_paid",
            "excess_cagr_vs_buy_hold",
            "benchmark_ticker",
            "benchmark_cagr",
            "benchmark_total_return_pct",
            "benchmark_max_drawdown",
            "benchmark_number_of_trades",
            "benchmark_brokerage_paid",
            "benchmark_tax_paid",
            "benchmark_error",
            "excess_cagr_vs_a200_200dma",
            "excess_total_return_pct_vs_a200_200dma",
        ]
        for col in display_cols:
            if col not in df.columns:
                df[col] = None
        df = df[display_cols].copy()
        for col in [
            "weight_1",
            "weight_2",
            "weight_3",
            "weight_4",
            "weight_5",
            "total_return_pct",
            "after_tax_cagr",
            "max_drawdown",
            "excess_cagr_vs_buy_hold",
            "benchmark_cagr",
            "benchmark_total_return_pct",
            "benchmark_max_drawdown",
            "excess_cagr_vs_a200_200dma",
            "excess_total_return_pct_vs_a200_200dma",
        ]:
            df[col] = df[col].map(lambda value: None if pd.isna(value) else round(float(value), 4))
        for col in [
            "ending_after_tax_liquidation",
            "absolute_return",
            "brokerage_paid",
            "tax_paid",
            "benchmark_brokerage_paid",
            "benchmark_tax_paid",
        ]:
            df[col] = df[col].map(lambda value: None if pd.isna(value) else round(float(value), 2))

        return df.to_dict("records"), [{"name": col, "id": col} for col in df.columns]


def read_run_state(db_path: str) -> dict:
    if not Path(db_path).exists():
        return {"status": "database not found"}
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM run_state WHERE id = 1").fetchone()
    return dict(row) if row else {"status": "not initialised"}


def read_best_trial(db_path: str, metric: str) -> pd.DataFrame:
    if metric not in {option["value"] for option in METRIC_OPTIONS}:
        metric = "after_tax_cagr"
    if not Path(db_path).exists():
        return pd.DataFrame()
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(
            f"""
            SELECT *
            FROM trials
            WHERE status = 'completed' AND {metric} IS NOT NULL
            ORDER BY {metric} DESC
            LIMIT 1
            """,
            conn,
        )


def read_curve_trial_ids(db_path: str, max_curves: int, metric: str) -> list[int]:
    if metric not in {option["value"] for option in METRIC_OPTIONS}:
        metric = "after_tax_cagr"
    if not Path(db_path).exists():
        return []
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(
            f"""
            SELECT trial_id, {metric} AS metric
            FROM trials
            WHERE status = 'completed' AND {metric} IS NOT NULL
            ORDER BY {metric} ASC
            """,
            conn,
        )
    if df.empty:
        return []
    if len(df) > max_curves:
        indices = np.linspace(0, len(df) - 1, max_curves).round().astype(int)
        df = df.iloc[sorted(set(indices))]
    return [int(value) for value in df["trial_id"]]


def read_equity_curves(db_path: str, trial_ids: list[int], metric: str) -> pd.DataFrame:
    if not trial_ids or not Path(db_path).exists():
        return pd.DataFrame()
    placeholders = ",".join("?" for _ in trial_ids)
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(
            f"""
            SELECT p.trial_id, p.point_index, p.date, p.progress, p.equity,
                   t.{metric} AS colour_metric,
                   t.after_tax_cagr, t.total_return_pct, t.absolute_return,
                   t.excess_cagr_vs_buy_hold
            FROM trial_equity_points p
            JOIN trials t ON t.trial_id = p.trial_id
            WHERE p.trial_id IN ({placeholders})
            ORDER BY p.trial_id, p.point_index
            """,
            conn,
            params=trial_ids,
        )


def read_top_trials(db_path: str, metric: str, limit: int = 500) -> pd.DataFrame:
    if metric not in {option["value"] for option in METRIC_OPTIONS}:
        metric = "after_tax_cagr"
    if not Path(db_path).exists():
        return pd.DataFrame()
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(
            f"""
            SELECT *
            FROM trials
            WHERE status = 'completed'
            ORDER BY {metric} DESC
            LIMIT ?
            """,
            conn,
            params=(limit,),
        )


def build_equity_curve_figure(
    curves: pd.DataFrame,
    best_trial_id: int | None,
    x_mode: str,
    colour_metric: str,
) -> go.Figure:
    fig = go.Figure()
    if curves.empty:
        fig.update_layout(
            title="No equity curves yet",
            template="plotly_white",
            height=620,
        )
        return fig

    curves = curves.copy()
    curves["date"] = pd.to_datetime(curves["date"])
    metric_min = curves["colour_metric"].min()
    metric_max = curves["colour_metric"].max()

    winner_group = None
    for trial_id, group in curves.groupby("trial_id", sort=False):
        if best_trial_id is not None and int(trial_id) == best_trial_id:
            winner_group = group
            continue
        fig.add_trace(_curve_trace(group, x_mode, metric_min, metric_max, colour_metric, is_winner=False))

    if winner_group is not None:
        fig.add_trace(_curve_trace(winner_group, x_mode, metric_min, metric_max, colour_metric, is_winner=True))

    fig.update_layout(
        template="plotly_white",
        height=620,
        title="Portfolio Equity Curves",
        xaxis_title="Calendar date" if x_mode == "date" else "Normalised progress",
        yaxis_title="Portfolio value (AUD)",
        showlegend=False,
        margin={"l": 55, "r": 20, "t": 55, "b": 45},
    )
    return fig


def _curve_trace(
    group: pd.DataFrame,
    x_mode: str,
    metric_min: float,
    metric_max: float,
    colour_metric: str,
    is_winner: bool,
) -> go.Scattergl:
    metric_value = float(group["colour_metric"].iloc[0])
    if pd.isna(metric_value) or metric_max == metric_min:
        rank = 0.5
    else:
        rank = (metric_value - metric_min) / (metric_max - metric_min)
    colour = sample_colorscale("Viridis", [rank])[0]
    x = group["date"] if x_mode == "date" else group["progress"]
    hover = (
        f"Trial {int(group['trial_id'].iloc[0])}<br>"
        f"{colour_metric}: {metric_value:.4f}<br>"
        "Equity: %{{y:,.0f}}<extra></extra>"
    )
    return go.Scattergl(
        x=x,
        y=group["equity"],
        mode="lines",
        line={"color": "#111827" if is_winner else colour, "width": 4 if is_winner else 1},
        opacity=1.0 if is_winner else 0.22,
        hovertemplate=hover,
    )


def main() -> None:
    args = parse_args()
    app = Dash(__name__)
    app.title = "ASX Backtest Dashboard"
    app.layout = build_layout(args.db)
    register_callbacks(app)
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
