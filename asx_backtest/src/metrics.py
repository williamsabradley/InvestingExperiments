from __future__ import annotations

import math

import pandas as pd


def years_between(start_date: pd.Timestamp, end_date: pd.Timestamp) -> float:
    return max((pd.Timestamp(end_date) - pd.Timestamp(start_date)).days / 365.25, 0.0)


def calculate_cagr(initial_value: float, final_value: float, years: float) -> float:
    if years <= 0 or initial_value <= 0 or final_value <= 0:
        return math.nan
    return (final_value / initial_value) ** (1.0 / years) - 1.0


def calculate_max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    clean = equity.astype(float).dropna()
    if clean.empty:
        return 0.0
    running_peak = clean.cummax()
    drawdown = clean / running_peak - 1.0
    return float(drawdown.min())
