import pandas as pd

from src.tax import (
    CPISeries,
    DisposalEvent,
    ResidentTaxTable,
    australian_financial_year,
    current_cgt_tax_for_financial_year,
    incremental_tax_due_to_investments,
    proposed_indexation_cgt_tax_for_financial_year,
)


def test_australian_financial_year_boundaries():
    assert australian_financial_year(pd.Timestamp("2025-06-30")) == "FY2024-25"
    assert australian_financial_year(pd.Timestamp("2025-07-01")) == "FY2025-26"


def test_incremental_tax_uses_salary_marginal_position():
    table = ResidentTaxTable({})
    tax = incremental_tax_due_to_investments(table, "FY2025-26", 100_000, 10_000)
    assert tax == 3_000


def test_current_cgt_discount_after_losses():
    table = ResidentTaxTable({})
    disposals = [
        _disposal(10_000, True),
        _disposal(4_000, False),
        _disposal(-2_000, False),
    ]
    tax = current_cgt_tax_for_financial_year(disposals, "FY2025-26", table, salary=100_000)
    # Loss offsets the short-term gain first: 2k short gain + 5k discounted gain.
    assert tax == 2_100


def test_proposed_indexation_uses_greater_of_progressive_and_minimum_tax():
    table = ResidentTaxTable({})
    cpi = CPISeries(
        pd.Series(
            [100.0, 110.0],
            index=pd.to_datetime(["2020-01-01", "2022-01-01"]),
        )
    )
    disposal = DisposalEvent(
        trial_id=1,
        ticker="BHP",
        buy_date=pd.Timestamp("2020-01-01"),
        sell_date=pd.Timestamp("2022-01-01"),
        shares=100,
        cost_base=10_000,
        gross_proceeds=15_000,
        sell_brokerage=0,
        net_proceeds=15_000,
        nominal_gain=5_000,
        holding_days=731,
        eligible_for_12_month_discount=True,
    )
    tax = proposed_indexation_cgt_tax_for_financial_year(
        [disposal],
        "FY2021-22",
        table,
        cpi,
        salary=100_000,
    )
    # Real gain is 4,000. Progressive tax and 30% minimum are both 1,200 here.
    assert tax == 1_200


def _disposal(gain: float, discountable: bool) -> DisposalEvent:
    cost_base = 10_000
    net_proceeds = cost_base + gain
    return DisposalEvent(
        trial_id=1,
        ticker="BHP",
        buy_date=pd.Timestamp("2020-01-01"),
        sell_date=pd.Timestamp("2022-01-01") if discountable else pd.Timestamp("2020-06-01"),
        shares=100,
        cost_base=cost_base,
        gross_proceeds=net_proceeds,
        sell_brokerage=0,
        net_proceeds=net_proceeds,
        nominal_gain=gain,
        holding_days=731 if discountable else 152,
        eligible_for_12_month_discount=discountable,
    )
