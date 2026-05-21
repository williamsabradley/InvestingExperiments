from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass
class DisposalEvent:
    trial_id: int
    ticker: str
    buy_date: pd.Timestamp
    sell_date: pd.Timestamp
    shares: int
    cost_base: float
    gross_proceeds: float
    sell_brokerage: float
    net_proceeds: float
    nominal_gain: float
    holding_days: int
    eligible_for_12_month_discount: bool


@dataclass(frozen=True)
class TaxBracket:
    lower: float
    upper: float | None
    rate: float


BRACKETS_2025_26 = [
    TaxBracket(lower=0, upper=18_200, rate=0.00),
    TaxBracket(lower=18_200, upper=45_000, rate=0.16),
    TaxBracket(lower=45_000, upper=135_000, rate=0.30),
    TaxBracket(lower=135_000, upper=190_000, rate=0.37),
    TaxBracket(lower=190_000, upper=None, rate=0.45),
]


class ResidentTaxTable:
    def __init__(
        self,
        brackets_by_fy: dict[str, list[TaxBracket]],
        default_brackets: list[TaxBracket] | None = None,
    ):
        self.brackets_by_fy = brackets_by_fy
        self.default_brackets = default_brackets or BRACKETS_2025_26

    def brackets_for_fy(self, fy: str) -> list[TaxBracket]:
        return self.brackets_by_fy.get(fy, self.default_brackets)

    def tax_excluding_medicare(self, taxable_income: float, fy: str) -> float:
        brackets = self.brackets_for_fy(fy)
        tax = 0.0

        for bracket in brackets:
            if taxable_income <= bracket.lower:
                continue

            taxable_in_bracket = (
                taxable_income - bracket.lower
                if bracket.upper is None
                else min(taxable_income, bracket.upper) - bracket.lower
            )
            if taxable_in_bracket > 0:
                tax += taxable_in_bracket * bracket.rate
        return tax


def load_tax_table(path: str | Path | None) -> ResidentTaxTable:
    if path is None or not Path(path).exists():
        return ResidentTaxTable({}, default_brackets=BRACKETS_2025_26)

    df = pd.read_csv(path)
    required = {"fy", "lower", "upper", "rate"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Tax table missing required columns: {sorted(missing)}")

    brackets_by_fy: dict[str, list[TaxBracket]] = {}
    for fy, group in df.groupby("fy"):
        brackets: list[TaxBracket] = []
        for row in group.sort_values("lower").itertuples(index=False):
            upper = None if pd.isna(row.upper) else float(row.upper)
            brackets.append(TaxBracket(float(row.lower), upper, float(row.rate)))
        brackets_by_fy[str(fy)] = brackets
    return ResidentTaxTable(brackets_by_fy, default_brackets=BRACKETS_2025_26)


def australian_financial_year(date: pd.Timestamp) -> str:
    date = pd.Timestamp(date)
    year = date.year
    if date.month >= 7:
        start = year
        end = year + 1
    else:
        start = year - 1
        end = year
    return f"FY{start}-{str(end)[-2:]}"


def incremental_tax_due_to_investments(
    tax_table: ResidentTaxTable,
    fy: str,
    salary: float,
    investment_taxable_income: float,
) -> float:
    if investment_taxable_income <= 0:
        return 0.0

    tax_on_salary_only = tax_table.tax_excluding_medicare(salary, fy)
    tax_on_salary_plus_investments = tax_table.tax_excluding_medicare(
        salary + investment_taxable_income,
        fy,
    )
    return tax_on_salary_plus_investments - tax_on_salary_only


def taxable_capital_gain_current_cgt(disposals: list[DisposalEvent]) -> float:
    short_gains = 0.0
    discountable_gains = 0.0
    losses = 0.0

    for disposal in disposals:
        gain = disposal.nominal_gain
        if gain < 0:
            losses += -gain
        elif disposal.eligible_for_12_month_discount:
            discountable_gains += gain
        else:
            short_gains += gain

    offset = min(short_gains, losses)
    short_gains -= offset
    losses -= offset

    offset = min(discountable_gains, losses)
    discountable_gains -= offset

    taxable_discountable = discountable_gains * 0.50
    return max(short_gains + taxable_discountable, 0.0)


def current_cgt_tax_for_financial_year(
    disposals: list[DisposalEvent],
    fy: str,
    tax_table: ResidentTaxTable,
    salary: float = 100_000,
) -> float:
    taxable_gain = taxable_capital_gain_current_cgt(disposals)
    return incremental_tax_due_to_investments(tax_table, fy, salary, taxable_gain)


class CPISeries:
    def __init__(self, cpi: pd.Series):
        self.cpi = cpi.sort_index().astype(float)

    def get_cpi(self, date: pd.Timestamp) -> float:
        date = pd.Timestamp(date)
        valid = self.cpi.loc[self.cpi.index <= date]
        if valid.empty:
            raise ValueError(f"No CPI value available on or before {date.date()}")
        return float(valid.iloc[-1])


def load_cpi_series(
    path: str | Path | None,
    start_date: str | pd.Timestamp = "1990-01-01",
    end_date: str | pd.Timestamp = "2030-12-31",
) -> CPISeries:
    if path is not None and Path(path).exists():
        df = pd.read_csv(path)
        required = {"date", "cpi"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"CPI file missing required columns: {sorted(missing)}")
        series = pd.Series(df["cpi"].astype(float).values, index=pd.to_datetime(df["date"]))
        return CPISeries(series)

    # Prototype fallback: a synthetic CPI path, documented so missing CPI data is visible.
    dates = pd.date_range(start=start_date, end=end_date, freq="QE")
    annual_inflation = 0.025
    years = (dates - dates[0]).days / 365.25
    values = 100.0 * ((1.0 + annual_inflation) ** years)
    return CPISeries(pd.Series(values, index=dates))


@dataclass
class IndexedDisposalResult:
    ticker: str
    buy_date: pd.Timestamp
    sell_date: pd.Timestamp
    cost_base: float
    net_proceeds: float
    nominal_gain: float
    indexed_cost_base: float
    real_gain: float


def calculate_indexed_disposal(
    disposal: DisposalEvent,
    cpi_series: CPISeries,
) -> IndexedDisposalResult:
    cpi_buy = cpi_series.get_cpi(disposal.buy_date)
    cpi_sell = cpi_series.get_cpi(disposal.sell_date)
    indexed_cost_base = disposal.cost_base * (cpi_sell / cpi_buy)
    real_gain = disposal.net_proceeds - indexed_cost_base

    return IndexedDisposalResult(
        ticker=disposal.ticker,
        buy_date=disposal.buy_date,
        sell_date=disposal.sell_date,
        cost_base=disposal.cost_base,
        net_proceeds=disposal.net_proceeds,
        nominal_gain=disposal.nominal_gain,
        indexed_cost_base=indexed_cost_base,
        real_gain=real_gain,
    )


def proposed_real_gain_or_loss(
    indexed: IndexedDisposalResult,
    mode: str = "real_gains_nominal_losses",
) -> float:
    if mode == "real_gains_nominal_losses":
        if indexed.real_gain > 0:
            return indexed.real_gain
        if indexed.nominal_gain < 0:
            return indexed.nominal_gain
        return 0.0

    if mode == "pure_real_gain_loss":
        return indexed.real_gain

    if mode == "real_gains_only_no_losses":
        return max(indexed.real_gain, 0.0)

    raise ValueError(f"Unknown indexation loss mode: {mode}")


def net_real_capital_gain_proposed(
    disposals: list[DisposalEvent],
    cpi_series: CPISeries,
    indexation_loss_mode: str = "real_gains_nominal_losses",
) -> float:
    total = 0.0
    for disposal in disposals:
        indexed = calculate_indexed_disposal(disposal, cpi_series)
        total += proposed_real_gain_or_loss(indexed, mode=indexation_loss_mode)
    return max(total, 0.0)


def proposed_indexation_cgt_tax_for_financial_year(
    disposals: list[DisposalEvent],
    fy: str,
    tax_table: ResidentTaxTable,
    cpi_series: CPISeries,
    salary: float = 100_000,
    indexation_loss_mode: str = "real_gains_nominal_losses",
) -> float:
    net_real_gain = net_real_capital_gain_proposed(
        disposals,
        cpi_series=cpi_series,
        indexation_loss_mode=indexation_loss_mode,
    )
    if net_real_gain <= 0:
        return 0.0

    progressive_tax = incremental_tax_due_to_investments(
        tax_table=tax_table,
        fy=fy,
        salary=salary,
        investment_taxable_income=net_real_gain,
    )
    minimum_tax = net_real_gain * 0.30
    return max(progressive_tax, minimum_tax)


def tax_for_financial_year(
    tax_model: str,
    disposals: list[DisposalEvent],
    fy: str,
    tax_table: ResidentTaxTable,
    salary: float,
    cpi_series: CPISeries | None = None,
    indexation_loss_mode: str = "real_gains_nominal_losses",
) -> float:
    if not disposals or tax_model == "no_tax":
        return 0.0
    if tax_model == "current_cgt":
        return current_cgt_tax_for_financial_year(disposals, fy, tax_table, salary)
    if tax_model == "proposed_indexation_cgt":
        if cpi_series is None:
            raise ValueError("proposed_indexation_cgt requires a CPI series")
        return proposed_indexation_cgt_tax_for_financial_year(
            disposals,
            fy,
            tax_table,
            cpi_series,
            salary,
            indexation_loss_mode=indexation_loss_mode,
        )
    raise ValueError(f"Unknown tax model: {tax_model}")
