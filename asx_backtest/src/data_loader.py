from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import resolve_project_path


REQUIRED_PRICE_COLUMNS = {"date", "adjusted_close", "volume"}


class PriceDataPortal:
    universe_mode = "unknown"
    universe_warning = ""

    def available_tickers(self) -> list[str]:
        raise NotImplementedError

    def get_prices(self, ticker: str) -> pd.DataFrame:
        raise NotImplementedError

    def latest_available_date(self) -> pd.Timestamp:
        latest: pd.Timestamp | None = None
        for ticker in self.available_tickers():
            prices = self.get_prices(ticker)
            if prices.empty:
                continue
            ticker_latest = pd.Timestamp(prices["date"].max())
            latest = ticker_latest if latest is None else max(latest, ticker_latest)
        if latest is None:
            raise ValueError("No price data available")
        return latest


class CSVPriceDataPortal(PriceDataPortal):
    universe_mode = "csv_prices"

    def __init__(self, price_dir: str | Path):
        self.price_dir = Path(price_dir)
        self._cache: dict[str, pd.DataFrame] = {}

    def available_tickers(self) -> list[str]:
        if not self.price_dir.exists():
            return []
        return sorted(path.stem.upper() for path in self.price_dir.glob("*.csv"))

    def get_prices(self, ticker: str) -> pd.DataFrame:
        ticker = ticker.upper()
        if ticker in self._cache:
            return self._cache[ticker].copy()

        path = self.price_dir / f"{ticker}.csv"
        if not path.exists():
            raise FileNotFoundError(f"No CSV price file for ticker {ticker}: {path}")

        df = pd.read_csv(path)
        missing = REQUIRED_PRICE_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(f"{path} missing required columns: {sorted(missing)}")

        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").drop_duplicates("date", keep="last")
        df["adjusted_close"] = df["adjusted_close"].astype(float)
        if "close" not in df.columns:
            df["close"] = df["adjusted_close"]
        self._cache[ticker] = df
        return df.copy()


@dataclass
class MockPriceDataPortal(PriceDataPortal):
    tickers: list[str]
    start_date: str = "1994-01-03"
    end_date: str = "2026-05-21"
    seed: int = 7

    universe_mode = "mock_surviving_asx_instruments"
    universe_warning = (
        "Using generated mock surviving ASX-listed instrument data. This is only "
        "for smoke tests and does not represent point-in-time ASX membership, "
        "delisted instruments, ETF inception dates, or product closures."
    )

    def __post_init__(self) -> None:
        self._cache = self._generate()

    def available_tickers(self) -> list[str]:
        return sorted(self._cache)

    def latest_available_date(self) -> pd.Timestamp:
        return pd.Timestamp(self.end_date)

    def get_prices(self, ticker: str) -> pd.DataFrame:
        ticker = ticker.upper()
        if ticker not in self._cache:
            raise KeyError(f"Unknown mock ticker: {ticker}")
        return self._cache[ticker].copy()

    def _generate(self) -> dict[str, pd.DataFrame]:
        dates = pd.date_range(self.start_date, self.end_date, freq="B")
        data: dict[str, pd.DataFrame] = {}
        base_rng = np.random.default_rng(self.seed)

        for idx, ticker in enumerate(self.tickers):
            rng = np.random.default_rng(base_rng.integers(0, 2**32 - 1))
            drift = 0.055 + 0.006 * (idx % 5)
            volatility = 0.18 + 0.015 * (idx % 4)
            daily_returns = rng.normal(
                loc=drift / 252.0,
                scale=volatility / np.sqrt(252.0),
                size=len(dates),
            )

            cycle = 0.0009 * np.sin(np.linspace(0, 22 * np.pi, len(dates)) + idx)
            shock = np.zeros(len(dates))
            if idx % 4 == 0:
                shock_start = int(len(dates) * 0.42)
                shock[shock_start : shock_start + 60] = -0.018
            if idx % 5 == 0:
                recovery_start = int(len(dates) * 0.58)
                shock[recovery_start : recovery_start + 80] = 0.010

            log_returns = daily_returns + cycle + shock
            price = (8.0 + idx * 1.7) * np.exp(np.cumsum(log_returns))
            volume = rng.integers(80_000, 6_000_000, size=len(dates))

            data[ticker.upper()] = pd.DataFrame(
                {
                    "date": dates,
                    "open": price * (1.0 + rng.normal(0, 0.004, len(dates))),
                    "high": price * (1.0 + np.abs(rng.normal(0, 0.009, len(dates)))),
                    "low": price * (1.0 - np.abs(rng.normal(0, 0.009, len(dates)))),
                    "close": price,
                    "adjusted_close": price,
                    "volume": volume,
                    "dividends": 0.0,
                }
            )
        return data


def build_price_data_portal(config: dict, project_root: str | Path) -> PriceDataPortal:
    data_config = config["data"]
    price_dir = resolve_project_path(data_config["price_dir"], project_root)
    csv_portal = CSVPriceDataPortal(price_dir)
    if csv_portal.available_tickers():
        return csv_portal

    if data_config.get("use_mock_data_if_empty", True):
        mock_tickers = [str(t).upper() for t in data_config["mock_tickers"]]
        benchmark_config = config.get("benchmark", {})
        benchmark_ticker = str(benchmark_config.get("ticker", "")).upper()
        if benchmark_config.get("enabled", False) and benchmark_ticker and benchmark_ticker not in mock_tickers:
            mock_tickers.append(benchmark_ticker)
        return MockPriceDataPortal(
            tickers=mock_tickers,
            start_date=data_config["mock_start_date"],
            end_date=data_config["mock_end_date"],
            seed=int(data_config["mock_seed"]),
        )

    raise FileNotFoundError(
        f"No CSV price files found in {price_dir}; set data.use_mock_data_if_empty "
        "to true for smoke-test data."
    )
