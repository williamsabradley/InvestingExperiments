from __future__ import annotations

import pandas as pd


FIXED_MOVING_AVERAGE_DAYS = 200
FIXED_CONFIRMATION_DAYS = 5


def generate_signal_frame(
    prices: pd.DataFrame,
    price_col: str = "adjusted_close",
    moving_average_days: int = FIXED_MOVING_AVERAGE_DAYS,
    confirmation_days: int = FIXED_CONFIRMATION_DAYS,
) -> pd.DataFrame:
    """
    Generate the fixed 200-day / 5-day confirmation signals.

    The production runner passes the fixed constants from the spec. The
    parameters exist only to keep the calculation unit-testable with small data.
    """
    required = {"date", price_col}
    missing = required - set(prices.columns)
    if missing:
        raise ValueError(f"Price data missing required columns: {sorted(missing)}")

    out = prices.copy()
    out["date"] = pd.to_datetime(out["date"])
    out = out.sort_values("date").drop_duplicates("date", keep="last")

    price = out[price_col].astype(float)
    out["signal_price"] = price
    out["moving_average"] = price.rolling(
        window=moving_average_days,
        min_periods=moving_average_days,
    ).mean()

    has_average = out["moving_average"].notna()
    above = (price > out["moving_average"]) & has_average
    below = (price < out["moving_average"]) & has_average

    out["above_ma"] = above
    out["below_ma"] = below
    out["above_ma_confirmed"] = (
        above.rolling(window=confirmation_days, min_periods=confirmation_days).sum()
        == confirmation_days
    )
    out["below_ma_confirmed"] = (
        below.rolling(window=confirmation_days, min_periods=confirmation_days).sum()
        == confirmation_days
    )
    out["buy_signal"] = out["above_ma_confirmed"].fillna(False)
    out["sell_signal"] = out["below_ma_confirmed"].fillna(False)
    return out
