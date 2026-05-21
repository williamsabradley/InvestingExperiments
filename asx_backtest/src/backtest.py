from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Iterable

import pandas as pd

from src.brokerage import commsec_brokerage_cdia
from src.metrics import calculate_cagr, calculate_max_drawdown, years_between
from src.signals import FIXED_CONFIRMATION_DAYS, FIXED_MOVING_AVERAGE_DAYS, generate_signal_frame
from src.tax import (
    CPISeries,
    DisposalEvent,
    ResidentTaxTable,
    australian_financial_year,
    tax_for_financial_year,
)


@dataclass
class TradeEvent:
    trial_id: int
    ticker: str
    date: str
    trade_type: str
    shares: int
    price: float
    gross_value: float
    brokerage: float
    net_cash_flow: float
    cash_after: float
    realised_gain: float | None = None


@dataclass
class SleeveState:
    ticker: str
    starting_cash: float
    cash: float
    shares: int = 0
    buy_date: pd.Timestamp | None = None
    cost_base: float = 0.0
    buy_brokerage: float = 0.0

    @property
    def in_market(self) -> bool:
        return self.shares > 0


@dataclass
class BacktestResult:
    summary: dict
    daily_equity: pd.DataFrame
    trades: list[TradeEvent]
    disposals: list[DisposalEvent]


def run_sleeve_backtest(
    trial_id: int,
    tickers: list[str],
    weights: Iterable[float],
    prices_by_ticker: dict[str, pd.DataFrame],
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    initial_capital: float,
    tax_model: str,
    tax_table: ResidentTaxTable,
    salary: float,
    cpi_series: CPISeries | None = None,
    indexation_loss_mode: str = "real_gains_nominal_losses",
    moving_average_days: int = FIXED_MOVING_AVERAGE_DAYS,
    confirmation_days: int = FIXED_CONFIRMATION_DAYS,
) -> BacktestResult:
    weights = tuple(float(w) for w in weights)
    if len(tickers) != len(weights):
        raise ValueError("tickers and weights must have the same length")
    if round(sum(weights), 8) != 1.0:
        raise ValueError(f"weights must sum to 1.0, got {sum(weights)}")

    frames, calendar = _prepare_signal_frames(
        tickers,
        prices_by_ticker,
        start_date,
        end_date,
        moving_average_days,
        confirmation_days,
    )
    actual_start = calendar[0]
    actual_end = calendar[-1]

    sleeves = [
        SleeveState(ticker=ticker, starting_cash=initial_capital * weight, cash=initial_capital * weight)
        for ticker, weight in zip(tickers, weights)
    ]

    trades: list[TradeEvent] = []
    disposals: list[DisposalEvent] = []
    disposals_by_fy: dict[str, list[DisposalEvent]] = defaultdict(list)
    paid_tax_by_fy: dict[str, float] = {}
    tax_deficit = 0.0
    tax_paid_so_far = 0.0

    current_fy = australian_financial_year(actual_start)
    previous_date: pd.Timestamp | None = None
    equity_rows: list[dict] = []

    for date in calendar:
        fy = australian_financial_year(date)
        if fy != current_fy:
            tax_due = tax_for_financial_year(
                tax_model=tax_model,
                disposals=disposals_by_fy.get(current_fy, []),
                fy=current_fy,
                tax_table=tax_table,
                salary=salary,
                cpi_series=cpi_series,
                indexation_loss_mode=indexation_loss_mode,
            )
            tax_deficit = _deduct_tax_from_sleeves(sleeves, tax_due, tax_deficit)
            paid_tax_by_fy[current_fy] = tax_due
            tax_paid_so_far += tax_due
            current_fy = fy

        if previous_date is not None:
            for sleeve in sleeves:
                frame = frames[sleeve.ticker]
                previous = frame.loc[previous_date]
                execution_price = float(frame.loc[date, "adjusted_close"])

                if sleeve.in_market and bool(previous["sell_signal"]):
                    trade, disposal = _sell_entire_sleeve(
                        trial_id,
                        sleeve,
                        date,
                        execution_price,
                        trade_type="sell",
                    )
                    trades.append(trade)
                    disposals.append(disposal)
                    disposals_by_fy[australian_financial_year(date)].append(disposal)
                elif (not sleeve.in_market) and bool(previous["buy_signal"]):
                    trade = _buy_with_available_sleeve_cash(trial_id, sleeve, date, execution_price)
                    if trade is not None:
                        trades.append(trade)

        value_snapshot = _portfolio_value_snapshot(sleeves, frames, date, tax_deficit)
        equity_rows.append({"date": date, **value_snapshot})
        previous_date = date

    daily_equity = pd.DataFrame(equity_rows)
    ending_mark_to_market = float(daily_equity["equity"].iloc[-1])
    max_drawdown = calculate_max_drawdown(daily_equity["equity"])

    liquidation_brokerage = 0.0
    for sleeve in sleeves:
        if sleeve.in_market:
            final_price = float(frames[sleeve.ticker].loc[actual_end, "adjusted_close"])
            trade, disposal = _sell_entire_sleeve(
                trial_id,
                sleeve,
                actual_end,
                final_price,
                trade_type="sell_liquidation",
            )
            trades.append(trade)
            disposals.append(disposal)
            disposals_by_fy[australian_financial_year(actual_end)].append(disposal)
            liquidation_brokerage += trade.brokerage

    unpaid_tax_liability = tax_for_financial_year(
        tax_model=tax_model,
        disposals=disposals_by_fy.get(current_fy, []),
        fy=current_fy,
        tax_table=tax_table,
        salary=salary,
        cpi_series=cpi_series,
        indexation_loss_mode=indexation_loss_mode,
    )

    ending_cash_after_liquidation = sum(sleeve.cash for sleeve in sleeves) - tax_deficit
    ending_after_tax_liquidation = ending_cash_after_liquidation - unpaid_tax_liability
    total_tax_paid = tax_paid_so_far + unpaid_tax_liability
    years_tested = years_between(actual_start, actual_end)
    absolute_return = ending_after_tax_liquidation - initial_capital
    total_return_pct = ending_after_tax_liquidation / initial_capital - 1.0
    after_tax_cagr = calculate_cagr(initial_capital, ending_after_tax_liquidation, years_tested)
    brokerage_paid = sum(trade.brokerage for trade in trades)

    summary = {
        "trial_id": trial_id,
        "status": "completed",
        "error": None,
        "start_date": actual_start.strftime("%Y-%m-%d"),
        "end_date": actual_end.strftime("%Y-%m-%d"),
        "years_tested": years_tested,
        "initial_capital": initial_capital,
        "salary_assumption": salary,
        "tax_model": tax_model,
        "ending_mark_to_market": ending_mark_to_market,
        "ending_after_tax_liquidation": ending_after_tax_liquidation,
        "absolute_return": absolute_return,
        "total_return_pct": total_return_pct,
        "after_tax_cagr": after_tax_cagr,
        "max_drawdown": max_drawdown,
        "number_of_trades": len(trades),
        "buy_count": sum(1 for trade in trades if trade.trade_type == "buy"),
        "sell_count": sum(1 for trade in trades if trade.trade_type.startswith("sell")),
        "brokerage_paid": brokerage_paid,
        "tax_paid": total_tax_paid,
        "unpaid_tax_liability": unpaid_tax_liability,
        "average_cash_pct": float(daily_equity["cash_pct"].mean()),
        "average_market_exposure": float(daily_equity["market_exposure"].mean()),
        "liquidation_brokerage": liquidation_brokerage,
    }

    for i, (ticker, weight) in enumerate(zip(tickers, weights), start=1):
        summary[f"ticker_{i}"] = ticker
        summary[f"weight_{i}"] = weight
        summary[f"starting_sleeve_{i}"] = initial_capital * weight

    return BacktestResult(
        summary=summary,
        daily_equity=daily_equity[["date", "equity", "cash", "market_value", "tax_deficit"]],
        trades=trades,
        disposals=disposals,
    )


def run_buy_and_hold_comparison(
    trial_id: int,
    tickers: list[str],
    weights: Iterable[float],
    prices_by_ticker: dict[str, pd.DataFrame],
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    initial_capital: float,
    tax_model: str,
    tax_table: ResidentTaxTable,
    salary: float,
    cpi_series: CPISeries | None = None,
    indexation_loss_mode: str = "real_gains_nominal_losses",
) -> dict:
    frames, calendar = _prepare_signal_frames(
        tickers,
        prices_by_ticker,
        start_date,
        end_date,
        moving_average_days=1,
        confirmation_days=1,
    )
    actual_start = calendar[0]
    actual_end = calendar[-1]

    sleeves = [
        SleeveState(ticker=ticker, starting_cash=initial_capital * float(weight), cash=initial_capital * float(weight))
        for ticker, weight in zip(tickers, weights)
    ]
    trades: list[TradeEvent] = []
    disposals_by_fy: dict[str, list[DisposalEvent]] = defaultdict(list)

    for sleeve in sleeves:
        price = float(frames[sleeve.ticker].loc[actual_start, "adjusted_close"])
        trade = _buy_with_available_sleeve_cash(trial_id, sleeve, actual_start, price)
        if trade is not None:
            trades.append(trade)

    for sleeve in sleeves:
        if sleeve.in_market:
            price = float(frames[sleeve.ticker].loc[actual_end, "adjusted_close"])
            trade, disposal = _sell_entire_sleeve(
                trial_id,
                sleeve,
                actual_end,
                price,
                trade_type="sell_buy_hold_liquidation",
            )
            trades.append(trade)
            disposals_by_fy[australian_financial_year(actual_end)].append(disposal)

    tax_paid = 0.0
    for fy, fy_disposals in disposals_by_fy.items():
        tax_paid += tax_for_financial_year(
            tax_model=tax_model,
            disposals=fy_disposals,
            fy=fy,
            tax_table=tax_table,
            salary=salary,
            cpi_series=cpi_series,
            indexation_loss_mode=indexation_loss_mode,
        )

    ending_after_tax_liquidation = sum(sleeve.cash for sleeve in sleeves) - tax_paid
    years_tested = years_between(actual_start, actual_end)
    return {
        "buy_hold_ending_after_tax_liquidation": ending_after_tax_liquidation,
        "buy_hold_after_tax_cagr": calculate_cagr(
            initial_capital,
            ending_after_tax_liquidation,
            years_tested,
        ),
        "buy_hold_brokerage_paid": sum(trade.brokerage for trade in trades),
        "buy_hold_tax_paid": tax_paid,
    }


def run_tradeable_200dma_benchmark(
    trial_id: int,
    ticker: str,
    name: str,
    prices: pd.DataFrame,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    initial_capital: float,
    tax_model: str,
    tax_table: ResidentTaxTable,
    salary: float,
    cpi_series: CPISeries | None = None,
    indexation_loss_mode: str = "real_gains_nominal_losses",
    moving_average_days: int = FIXED_MOVING_AVERAGE_DAYS,
    confirmation_days: int = FIXED_CONFIRMATION_DAYS,
) -> dict:
    """
    Run the same fixed 200DMA/5-day signal on a tradeable benchmark instrument.

    The default benchmark is A200. Because it is an ASX-listed ETF, this uses
    the same sleeve execution, CommSec brokerage, and tax model as the trial.
    """
    result = run_sleeve_backtest(
        trial_id=trial_id,
        tickers=[ticker],
        weights=(1.0,),
        prices_by_ticker={ticker: prices},
        start_date=start_date,
        end_date=end_date,
        initial_capital=initial_capital,
        tax_model=tax_model,
        tax_table=tax_table,
        salary=salary,
        cpi_series=cpi_series,
        indexation_loss_mode=indexation_loss_mode,
        moving_average_days=moving_average_days,
        confirmation_days=confirmation_days,
    )
    summary = result.summary
    return {
        "benchmark_ticker": ticker,
        "benchmark_name": name,
        "benchmark_ending_value": summary["ending_after_tax_liquidation"],
        "benchmark_total_return_pct": summary["total_return_pct"],
        "benchmark_cagr": summary["after_tax_cagr"],
        "benchmark_max_drawdown": summary["max_drawdown"],
        "benchmark_number_of_trades": summary["number_of_trades"],
        "benchmark_brokerage_paid": summary["brokerage_paid"],
        "benchmark_tax_paid": summary["tax_paid"],
        "benchmark_error": None,
    }


def trade_event_to_dict(trade: TradeEvent) -> dict:
    return asdict(trade)


def _prepare_signal_frames(
    tickers: list[str],
    prices_by_ticker: dict[str, pd.DataFrame],
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    moving_average_days: int,
    confirmation_days: int,
) -> tuple[dict[str, pd.DataFrame], list[pd.Timestamp]]:
    frames: dict[str, pd.DataFrame] = {}
    date_sets: list[set[pd.Timestamp]] = []
    start_date = pd.Timestamp(start_date)
    end_date = pd.Timestamp(end_date)

    for ticker in tickers:
        signal_frame = generate_signal_frame(
            prices_by_ticker[ticker],
            moving_average_days=moving_average_days,
            confirmation_days=confirmation_days,
        )
        signal_frame = signal_frame.set_index("date", drop=False)
        window = signal_frame[(signal_frame["date"] >= start_date) & (signal_frame["date"] <= end_date)]
        if window.empty:
            raise ValueError(f"No price data in requested window for {ticker}")
        frames[ticker] = signal_frame
        date_sets.append(set(pd.to_datetime(window["date"])))

    common_dates = sorted(set.intersection(*date_sets))
    if len(common_dates) < 2:
        raise ValueError("Not enough common trading dates for selected tickers")
    return frames, common_dates


def _max_affordable_shares(cash: float, price: float) -> int:
    if cash <= 0 or price <= 0:
        return 0
    shares = int(cash // price)
    while shares > 0:
        gross = shares * price
        if gross + commsec_brokerage_cdia(gross) <= cash + 1e-9:
            return shares
        shares -= 1
    return 0


def _buy_with_available_sleeve_cash(
    trial_id: int,
    sleeve: SleeveState,
    date: pd.Timestamp,
    price: float,
) -> TradeEvent | None:
    shares = _max_affordable_shares(sleeve.cash, price)
    if shares <= 0:
        return None

    gross = shares * price
    brokerage = commsec_brokerage_cdia(gross)
    total_cost = gross + brokerage
    sleeve.cash -= total_cost
    sleeve.shares = shares
    sleeve.buy_date = pd.Timestamp(date)
    sleeve.cost_base = total_cost
    sleeve.buy_brokerage = brokerage

    return TradeEvent(
        trial_id=trial_id,
        ticker=sleeve.ticker,
        date=pd.Timestamp(date).strftime("%Y-%m-%d"),
        trade_type="buy",
        shares=shares,
        price=price,
        gross_value=gross,
        brokerage=brokerage,
        net_cash_flow=-total_cost,
        cash_after=sleeve.cash,
    )


def _sell_entire_sleeve(
    trial_id: int,
    sleeve: SleeveState,
    date: pd.Timestamp,
    price: float,
    trade_type: str,
) -> tuple[TradeEvent, DisposalEvent]:
    if not sleeve.in_market or sleeve.buy_date is None:
        raise ValueError(f"Sleeve {sleeve.ticker} is not in market")

    shares = sleeve.shares
    gross = shares * price
    brokerage = commsec_brokerage_cdia(gross)
    net_proceeds = gross - brokerage
    nominal_gain = net_proceeds - sleeve.cost_base
    sleeve.cash += net_proceeds

    sell_date = pd.Timestamp(date)
    holding_days = (sell_date - sleeve.buy_date).days
    disposal = DisposalEvent(
        trial_id=trial_id,
        ticker=sleeve.ticker,
        buy_date=sleeve.buy_date,
        sell_date=sell_date,
        shares=shares,
        cost_base=sleeve.cost_base,
        gross_proceeds=gross,
        sell_brokerage=brokerage,
        net_proceeds=net_proceeds,
        nominal_gain=nominal_gain,
        holding_days=holding_days,
        eligible_for_12_month_discount=holding_days > 365,
    )

    trade = TradeEvent(
        trial_id=trial_id,
        ticker=sleeve.ticker,
        date=sell_date.strftime("%Y-%m-%d"),
        trade_type=trade_type,
        shares=shares,
        price=price,
        gross_value=gross,
        brokerage=brokerage,
        net_cash_flow=net_proceeds,
        cash_after=sleeve.cash,
        realised_gain=nominal_gain,
    )

    sleeve.shares = 0
    sleeve.buy_date = None
    sleeve.cost_base = 0.0
    sleeve.buy_brokerage = 0.0
    return trade, disposal


def _deduct_tax_from_sleeves(
    sleeves: list[SleeveState],
    tax_due: float,
    existing_deficit: float,
) -> float:
    if tax_due <= 0:
        return existing_deficit

    # Tax is portfolio-level. This prototype deducts it from idle sleeve cash first
    # without forcing instrument sales; any shortfall remains as a portfolio cash deficit.
    remaining = tax_due
    cash_sleeves = [sleeve for sleeve in sleeves if sleeve.cash > 0]
    total_cash = sum(sleeve.cash for sleeve in cash_sleeves)
    if total_cash <= 0:
        return existing_deficit + tax_due

    for idx, sleeve in enumerate(cash_sleeves):
        if idx == len(cash_sleeves) - 1:
            deduction = min(sleeve.cash, remaining)
        else:
            deduction = min(sleeve.cash, tax_due * (sleeve.cash / total_cash))
        sleeve.cash -= deduction
        remaining -= deduction
    return existing_deficit + max(remaining, 0.0)


def _portfolio_value_snapshot(
    sleeves: list[SleeveState],
    frames: dict[str, pd.DataFrame],
    date: pd.Timestamp,
    tax_deficit: float,
) -> dict:
    cash = sum(sleeve.cash for sleeve in sleeves)
    market_value = 0.0
    for sleeve in sleeves:
        if sleeve.in_market:
            market_value += sleeve.shares * float(frames[sleeve.ticker].loc[date, "adjusted_close"])
    gross_equity = cash + market_value
    equity = gross_equity - tax_deficit
    denominator = gross_equity if gross_equity > 0 else 1.0
    return {
        "cash": cash,
        "market_value": market_value,
        "tax_deficit": tax_deficit,
        "equity": equity,
        "cash_pct": max(cash - tax_deficit, 0.0) / denominator,
        "market_exposure": market_value / denominator,
    }
