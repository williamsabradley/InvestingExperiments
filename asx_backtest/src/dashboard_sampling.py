from __future__ import annotations

import numpy as np
import pandas as pd


def downsample_equity_curve_for_dashboard(
    daily_equity: pd.DataFrame,
    max_points: int = 150,
) -> pd.DataFrame:
    if daily_equity.empty:
        return pd.DataFrame(columns=["date", "equity", "progress"])

    curve = daily_equity[["date", "equity"]].copy()
    curve["date"] = pd.to_datetime(curve["date"])
    curve = curve.sort_values("date").drop_duplicates("date", keep="last")

    if len(curve) > max_points:
        indices = np.linspace(0, len(curve) - 1, max_points).round().astype(int)
        curve = curve.iloc[sorted(set(indices))].copy()

    if len(curve) == 1:
        curve["progress"] = 0.0
    else:
        curve["progress"] = np.linspace(0.0, 1.0, len(curve))
    return curve.reset_index(drop=True)
