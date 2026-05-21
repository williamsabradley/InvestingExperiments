import pandas as pd

from src.signals import generate_signal_frame


def test_generate_signal_frame_confirms_above_and_below():
    prices = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=10, freq="D"),
            "adjusted_close": [10, 10, 10, 11, 12, 13, 12, 10, 9, 8],
            "volume": 1_000,
        }
    )

    signals = generate_signal_frame(prices, moving_average_days=3, confirmation_days=2)

    assert bool(signals.loc[4, "buy_signal"])
    assert bool(signals.loc[7, "sell_signal"])
    assert not bool(signals.loc[3, "buy_signal"])
    assert not bool(signals.loc[6, "sell_signal"])
