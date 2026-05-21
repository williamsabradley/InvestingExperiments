from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.data_loader import PriceDataPortal


class UniverseProvider:
    universe_mode = "unknown"
    warning = ""

    def eligible_tickers(
        self,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
        min_history_days: int,
    ) -> list[str]:
        raise NotImplementedError


class PointInTimeCSVUniverseProvider(UniverseProvider):
    universe_mode = "point_in_time_csv"

    def __init__(
        self,
        universe_file: str | Path,
        price_portal: PriceDataPortal,
        excluded_tickers: set[str] | None = None,
    ):
        self.universe_file = Path(universe_file)
        self.price_portal = price_portal
        self.excluded_tickers = excluded_tickers or set()
        self.members = pd.read_csv(self.universe_file)
        required = {"ticker", "start_date"}
        missing = required - set(self.members.columns)
        if missing:
            raise ValueError(f"{self.universe_file} missing columns: {sorted(missing)}")
        self.members["ticker"] = self.members["ticker"].astype(str).str.upper()
        self.members["start_date"] = pd.to_datetime(self.members["start_date"])
        if "end_date" in self.members.columns:
            self.members["end_date"] = pd.to_datetime(self.members["end_date"])
        else:
            self.members["end_date"] = pd.NaT
        # Optional metadata columns such as instrument_type/security_type are
        # intentionally not filtered here. The universe may include ordinary
        # shares, ETFs, LICs, listed trusts, index products, and other ASX-listed
        # instruments as long as price coverage is available.

    def eligible_tickers(
        self,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
        min_history_days: int,
    ) -> list[str]:
        start_date = pd.Timestamp(start_date)
        active = self.members[
            (self.members["start_date"] <= start_date)
            & (self.members["end_date"].isna() | (self.members["end_date"] >= start_date))
        ]
        candidates = sorted((set(active["ticker"]) & set(self.price_portal.available_tickers())) - self.excluded_tickers)
        return [
            ticker
            for ticker in candidates
            if _has_required_price_coverage(
                self.price_portal,
                ticker,
                start_date,
                end_date,
                min_history_days,
            )
        ]


class SimplifiedSurvivingUniverseProvider(UniverseProvider):
    universe_mode = "simplified_surviving_asx_instrument_universe"
    warning = (
        "Point-in-time ASX universe data is not configured. Eligibility is based "
        "on listed instrument tickers with CSV/mock price coverage. This can "
        "introduce survivorship bias and can miss inception/closure dates for "
        "ETFs, LICs, listed trusts, index products, and other ASX vehicles."
    )

    def __init__(self, price_portal: PriceDataPortal, excluded_tickers: set[str] | None = None):
        self.price_portal = price_portal
        self.excluded_tickers = excluded_tickers or set()

    def eligible_tickers(
        self,
        start_date: pd.Timestamp,
        end_date: pd.Timestamp,
        min_history_days: int,
    ) -> list[str]:
        return [
            ticker
            for ticker in self.price_portal.available_tickers()
            if ticker not in self.excluded_tickers
            if _has_required_price_coverage(
                self.price_portal,
                ticker,
                start_date,
                end_date,
                min_history_days,
            )
        ]


def _has_required_price_coverage(
    price_portal: PriceDataPortal,
    ticker: str,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    min_history_days: int,
) -> bool:
    prices = price_portal.get_prices(ticker)
    prices["date"] = pd.to_datetime(prices["date"])
    if prices.empty:
        return False

    before_or_at_start = prices[prices["date"] <= start_date]
    in_window = prices[(prices["date"] >= start_date) & (prices["date"] <= end_date)]
    if len(before_or_at_start) < min_history_days:
        return False
    if len(in_window) < 2:
        return False
    if pd.Timestamp(prices["date"].max()) < pd.Timestamp(end_date):
        return False
    return True


def build_universe_provider(
    config: dict,
    project_root: str | Path,
    price_portal: PriceDataPortal,
) -> UniverseProvider:
    excluded_tickers = set()
    benchmark_config = config.get("benchmark", {})
    if benchmark_config.get("enabled", False) and benchmark_config.get("exclude_from_random_universe", True):
        excluded_tickers.add(str(benchmark_config.get("ticker", "")).upper())

    universe_file = Path(project_root) / config["data"]["universe_file"]
    if universe_file.exists():
        return PointInTimeCSVUniverseProvider(universe_file, price_portal, excluded_tickers)
    return SimplifiedSurvivingUniverseProvider(price_portal, excluded_tickers)
