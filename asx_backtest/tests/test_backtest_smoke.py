import math

import pandas as pd

from src.backtest import run_buy_and_hold_comparison, run_sleeve_backtest, run_tradeable_200dma_benchmark
from src.data_loader import MockPriceDataPortal
from src.tax import ResidentTaxTable, load_cpi_series


def test_sleeve_backtest_smoke_with_mock_data():
    portal = MockPriceDataPortal(
        tickers=["BHP", "CBA", "CSL", "WES", "MQG"],
        start_date="1998-01-01",
        end_date="2026-05-21",
        seed=11,
    )
    tickers = portal.available_tickers()
    prices = {ticker: portal.get_prices(ticker) for ticker in tickers}

    result = run_sleeve_backtest(
        trial_id=1,
        tickers=tickers,
        weights=(0.2, 0.2, 0.2, 0.2, 0.2),
        prices_by_ticker=prices,
        start_date=pd.Timestamp("2000-01-03"),
        end_date=pd.Timestamp("2026-05-21"),
        initial_capital=10_000,
        tax_model="no_tax",
        tax_table=ResidentTaxTable({}),
        salary=100_000,
        cpi_series=load_cpi_series(None),
    )

    assert not result.daily_equity.empty
    assert result.summary["status"] == "completed"
    assert result.summary["ending_after_tax_liquidation"] > 0
    assert not math.isnan(result.summary["after_tax_cagr"])
    assert result.summary["number_of_trades"] == len(result.trades)


def test_buy_and_hold_comparison_smoke_with_mock_data():
    portal = MockPriceDataPortal(
        tickers=["BHP", "CBA", "CSL", "WES", "MQG"],
        start_date="1998-01-01",
        end_date="2026-05-21",
        seed=12,
    )
    tickers = portal.available_tickers()
    prices = {ticker: portal.get_prices(ticker) for ticker in tickers}

    result = run_buy_and_hold_comparison(
        trial_id=1,
        tickers=tickers,
        weights=(0.2, 0.2, 0.2, 0.2, 0.2),
        prices_by_ticker=prices,
        start_date=pd.Timestamp("2000-01-03"),
        end_date=pd.Timestamp("2026-05-21"),
        initial_capital=10_000,
        tax_model="current_cgt",
        tax_table=ResidentTaxTable({}),
        salary=100_000,
        cpi_series=load_cpi_series(None),
    )

    assert result["buy_hold_ending_after_tax_liquidation"] > 0
    assert not math.isnan(result["buy_hold_after_tax_cagr"])


def test_tradeable_a200_benchmark_smoke_with_mock_data():
    portal = MockPriceDataPortal(
        tickers=["A200"],
        start_date="1998-01-01",
        end_date="2026-05-21",
        seed=13,
    )

    result = run_tradeable_200dma_benchmark(
        trial_id=1,
        ticker="A200",
        name="A200",
        prices=portal.get_prices("A200"),
        start_date=pd.Timestamp("2000-01-03"),
        end_date=pd.Timestamp("2026-05-21"),
        initial_capital=10_000,
        tax_model="current_cgt",
        tax_table=ResidentTaxTable({}),
        salary=100_000,
        cpi_series=load_cpi_series(None),
    )

    assert result["benchmark_ticker"] == "A200"
    assert result["benchmark_ending_value"] > 0
    assert not math.isnan(result["benchmark_cagr"])
    assert result["benchmark_number_of_trades"] >= 0
    assert result["benchmark_brokerage_paid"] >= 0
    assert result["benchmark_tax_paid"] >= 0
