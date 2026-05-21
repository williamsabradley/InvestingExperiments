# Coding Specification: ASX 5-Stock Random Backtest Using a Fixed 200-Day / 5-Day Moving Average Rule

## 0. Objective

Build a Python backtesting program that repeatedly tests random 5-stock ASX portfolios.

Each trial should:

1. Randomly choose a backtest start date that gives a test length between **20 and 30 years**.
2. Randomly choose **5 ASX stocks** from an eligible universe available at that start date.
3. Randomly choose fixed starting allocation weights for those 5 stocks.
4. Start with **AUD $10,000**.
5. Trade each stock independently using one fixed rule:

   > Buy when the stock's closing price has been above its 200-day moving average for 5 consecutive trading days.  
   > Sell when the stock's closing price has been below its 200-day moving average for 5 consecutive trading days.

6. Use **CommSec brokerage** for every buy and sell.
7. Assume the investor earns a fixed **AUD $100,000 salary per year**.
8. Calculate investment tax by adding taxable realised capital gains on top of that $100,000 salary.
9. Save every trial result.
10. Continue until either a maximum number of trials or a time limit is reached.

This is a **time-boxed Monte Carlo random search**. It is not a dynamic portfolio optimiser. It is not financial advice. It is a research/backtesting framework.

---

## 1. Strategy Definition

### 1.1 Fixed trading rule

The trading rule must never be randomised.

```text
Moving average length:       200 trading days
Buy confirmation:            5 consecutive closes above 200-day MA
Sell confirmation:           5 consecutive closes below 200-day MA
Position direction:          Long-only
Leverage:                    None
Shorting:                    None
Number of stocks per trial:  5
Inactive capital:            Held as cash
```

### 1.2 What may be randomised

Randomise:

```text
start date
5 selected stocks
allocation weights
optional execution assumptions, e.g. slippage
optional tax scenario, e.g. current CGT vs proposed indexation CGT
```

Do **not** randomise:

```text
200-day moving average
5-day confirmation rule
buy/sell logic
number of stocks
long-only constraint
```

---

## 2. Portfolio Model: Fixed Sleeves

Use a **sleeve-based portfolio**.

Each selected stock receives its own starting capital sleeve. That sleeve can only buy and sell that stock.

Example:

```text
Initial capital: $10,000

BHP: 25% = $2,500 sleeve
CBA: 25% = $2,500 sleeve
CSL: 20% = $2,000 sleeve
WES: 15% = $1,500 sleeve
MQG: 15% = $1,500 sleeve
```

Rules:

```text
Each sleeve operates independently.
Cash from one sleeve is not used by another sleeve.
When a stock is out of market, that sleeve sits in cash.
There is no scheduled rebalancing.
The fixed weights only define the starting sleeve values.
```

This is important. Without sleeves, a sell signal in one stock could cause the whole portfolio to rebalance, which would create a different strategy with more brokerage and more tax events.

---

## 3. Recommended Project Structure

```text
asx_backtest/
    data/
        prices/
        dividends/
        cpi/
        tax_rates/
        universes/
    outputs/
        results/
        trades/
        equity_curves/
        logs/
    src/
        config.py
        brokerage.py
        tax.py
        signals.py
        universe.py
        weights.py
        backtest.py
        metrics.py
        random_search.py
        io.py
        analysis.py
    tests/
        test_brokerage.py
        test_tax.py
        test_signals.py
        test_weights.py
        test_backtest_smoke.py
    run_random_search.py
    analyse_results.py
```

---

## 4. Data Requirements

### 4.1 Minimum required price data

For each stock:

```text
date
adjusted_close
volume
```

### 4.2 Better price data

```text
date
open
high
low
close
adjusted_close
volume
dividends
split factor
corporate action adjustment factor
```

### 4.3 Best possible data

```text
point-in-time ASX universe membership
historical constituents
delisted companies
delisting returns
ticker changes
corporate actions
franking data
adjusted OHLC prices
dividends
```

### 4.4 Survivorship bias warning

Do not use only today's surviving ASX 200 or ASX 300 stocks for a historical 20-30 year backtest unless you clearly label the limitation.

If you only use surviving stocks, your test will likely overstate results because it ignores stocks that failed, merged, delisted, or disappeared.

Recommended first version:

```text
Use the best historical dataset available.
Allow delisted stocks if your data provider supports them.
Document the exact universe used.
```

### 4.5 Price choice for signals

Use adjusted close for the 200-day moving average signal:

```python
signal_price = adjusted_close
```

If you only have adjusted close, also use adjusted close for execution.

If you have adjusted OHLC data, use:

```text
Signal generated at close on day t.
Trade executed at adjusted close on day t+1, or adjusted open on day t+1.
```

The safer default is:

```text
signal at today's close
execute at next trading day's close
```

This avoids look-ahead bias.

---

## 5. CommSec Brokerage Model

### 5.1 Assumed brokerage schedule

Assume Australian shares are traded online/app, CHESS-sponsored with CommSec, and settled through a **Commonwealth Direct Investment Account (CDIA)** or CommSec Margin Loan.

Use this fee table:

| Trade value | Brokerage |
|---:|---:|
| Up to and including $1,000 | $5.00 |
| Over $1,000 up to $3,000 inclusive | $10.00 |
| Over $3,000 up to $10,000 inclusive | $19.95 |
| Over $10,000 up to $25,000 inclusive | $29.95 |
| Over $25,000 | 0.12% of transaction value |

Brokerage applies to both buys and sells.

### 5.2 Brokerage function

Create `src/brokerage.py`:

```python
def commsec_brokerage_cdia(trade_value: float) -> float:
    """
    CommSec Australian shares online brokerage assumption:
    - online/app trade
    - CHESS Participant Sponsored with CommSec
    - settlement through CDIA or CommSec Margin Loan

    Parameters
    ----------
    trade_value:
        Gross value of the share transaction, excluding brokerage.

    Returns
    -------
    Brokerage in AUD.
    """
    if trade_value <= 0:
        return 0.0
    if trade_value <= 1_000:
        return 5.00
    if trade_value <= 3_000:
        return 10.00
    if trade_value <= 10_000:
        return 19.95
    if trade_value <= 25_000:
        return 29.95
    return trade_value * 0.0012
```

### 5.3 Brokerage and tax cost base

For a buy:

```text
cost base = shares × buy price + buy brokerage
```

For a sell:

```text
capital proceeds = shares × sell price - sell brokerage
capital gain = capital proceeds - cost base
```

So the buy brokerage increases the cost base, and the sell brokerage reduces the proceeds.

### 5.4 Brokerage unit tests

Create `tests/test_brokerage.py`:

```python
from src.brokerage import commsec_brokerage_cdia


def test_commsec_brokerage_cdia():
    assert commsec_brokerage_cdia(0) == 0.0
    assert commsec_brokerage_cdia(500) == 5.00
    assert commsec_brokerage_cdia(1_000) == 5.00
    assert commsec_brokerage_cdia(1_000.01) == 10.00
    assert commsec_brokerage_cdia(3_000) == 10.00
    assert commsec_brokerage_cdia(3_000.01) == 19.95
    assert commsec_brokerage_cdia(10_000) == 19.95
    assert commsec_brokerage_cdia(10_000.01) == 29.95
    assert commsec_brokerage_cdia(25_000) == 29.95
    assert round(commsec_brokerage_cdia(25_000.01), 2) == 30.00
    assert round(commsec_brokerage_cdia(100_000), 2) == 120.00
```

---

## 6. Investor Assumption: Fixed $100,000 Salary

### 6.1 Core rule

Assume the investor earns:

```text
salary = AUD $100,000 per Australian financial year
```

The salary is not part of the trading capital. It is not added to the portfolio. It exists only to calculate the investor's marginal tax position.

### 6.2 Important distinction

The salary does **not** change the CPI indexation calculation itself.

Indexation is about adjusting the asset cost base for inflation:

```text
indexed cost base = cost base × CPI at sale / CPI at purchase
```

The salary affects the **tax payable after the taxable or real capital gain is calculated**.

So the correct model is:

```text
1. Calculate capital gain or indexed real capital gain.
2. Add taxable gain on top of $100,000 salary.
3. Calculate incremental tax caused by the gain.
4. Deduct that incremental tax from the portfolio.
```

### 6.3 Why this matters

A person earning $100,000 is already inside the middle resident tax bracket under current Australian resident tax rates.

Therefore, the first dollar of taxable realised capital gain is usually taxed at the investor's marginal rate, not at the average tax rate on the whole salary.

In a simplified 2025-26 resident tax table excluding Medicare levy:

```text
$0 - $18,200:          0%
$18,201 - $45,000:     16%
$45,001 - $135,000:    30%
$135,001 - $190,000:   37%
Over $190,000:         45%
```

With a $100,000 salary, the next $35,000 of taxable capital gains would fall into the 30% bracket before the 37% bracket begins, ignoring deductions, offsets, Medicare levy, HELP debt, and other income.

---

## 7. Tax Calculation Architecture

### 7.1 Do tax at Australian financial year level

Do not calculate final tax trade-by-trade in isolation if you want a more realistic result.

Instead, every sale creates a disposal event. At the end of each Australian financial year, aggregate all disposal events for that year and calculate tax once.

Australian financial year:

```text
1 July to 30 June
```

A disposal on 15 August 2025 belongs to:

```text
FY2025-26
```

A disposal on 30 June 2026 belongs to:

```text
FY2025-26
```

A disposal on 1 July 2026 belongs to:

```text
FY2026-27
```

### 7.2 Disposal event schema

Create a disposal record every time a stock is sold:

```python
from dataclasses import dataclass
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
```

### 7.3 Financial year helper

```python
def australian_financial_year(date: pd.Timestamp) -> str:
    """
    Convert date to Australian financial year label.

    Examples
    --------
    2025-06-30 -> 'FY2024-25'
    2025-07-01 -> 'FY2025-26'
    """
    year = date.year
    if date.month >= 7:
        start = year
        end = year + 1
    else:
        start = year - 1
        end = year
    return f"FY{start}-{str(end)[-2:]}"
```

### 7.4 Tax table interface

Create `src/tax.py`:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class TaxBracket:
    lower: float
    upper: float | None
    rate: float


class ResidentTaxTable:
    def __init__(self, brackets_by_fy: dict[str, list[TaxBracket]]):
        self.brackets_by_fy = brackets_by_fy

    def tax_excluding_medicare(self, taxable_income: float, fy: str) -> float:
        brackets = self.brackets_by_fy[fy]
        tax = 0.0

        for bracket in brackets:
            lower = bracket.lower
            upper = bracket.upper
            rate = bracket.rate

            if taxable_income <= lower:
                continue

            taxable_in_bracket = (
                taxable_income - lower
                if upper is None
                else min(taxable_income, upper) - lower
            )

            if taxable_in_bracket > 0:
                tax += taxable_in_bracket * rate

        return tax
```

### 7.5 Example 2025-26 tax brackets

For a first working prototype, you can start with a single tax table and apply it across all years. This is simple but less historically accurate.

```python
BRACKETS_2025_26 = [
    TaxBracket(lower=0, upper=18_200, rate=0.00),
    TaxBracket(lower=18_200, upper=45_000, rate=0.16),
    TaxBracket(lower=45_000, upper=135_000, rate=0.30),
    TaxBracket(lower=135_000, upper=190_000, rate=0.37),
    TaxBracket(lower=190_000, upper=None, rate=0.45),
]
```

Better version:

```text
Use historical resident tax brackets for every financial year in the backtest.
Store them in data/tax_rates/australian_resident_tax_rates.csv.
```

CSV structure:

```csv
fy,lower,upper,rate
FY1996-97,0,5400,0.00
FY1996-97,5400,20700,0.20
...
FY2025-26,0,18200,0.00
FY2025-26,18200,45000,0.16
FY2025-26,45000,135000,0.30
FY2025-26,135000,190000,0.37
FY2025-26,190000,,0.45
```

### 7.6 Incremental tax due to investments

You should not deduct tax on the investor's salary from the portfolio. Salary tax is outside the portfolio.

Only deduct the extra tax caused by investment gains.

```python
def incremental_tax_due_to_investments(
    tax_table: ResidentTaxTable,
    fy: str,
    salary: float,
    investment_taxable_income: float,
) -> float:
    """
    Calculate extra income tax caused by investment taxable income.
    Salary is used only to determine the marginal tax position.
    """
    if investment_taxable_income <= 0:
        return 0.0

    tax_on_salary_only = tax_table.tax_excluding_medicare(salary, fy)
    tax_on_salary_plus_investments = tax_table.tax_excluding_medicare(
        salary + investment_taxable_income,
        fy,
    )

    return tax_on_salary_plus_investments - tax_on_salary_only
```

### 7.7 Example: $100,000 salary and $10,000 taxable capital gain

Using the simplified 2025-26 brackets excluding Medicare:

```text
Salary: $100,000
Taxable capital gain: $10,000
Total taxable income for marginal calculation: $110,000

The $10,000 gain falls inside the $45,001-$135,000 bracket.
Tax on the gain = 30% × $10,000 = $3,000
```

So the portfolio should deduct:

```text
$3,000
```

not the tax on the full $110,000 income.

---

## 8. Current Australian CGT Model

### 8.1 Simplified current CGT logic

For each financial year:

1. Collect all realised capital gains and capital losses.
2. Capital losses can offset capital gains.
3. Capital losses cannot offset salary.
4. Gains on assets held longer than 12 months may receive the 50% CGT discount.
5. Add the taxable net capital gain on top of the $100,000 salary.
6. Calculate incremental tax.
7. Deduct investment tax from portfolio cash after financial year end.

### 8.2 Loss allocation simplification

For a backtest, use this practical loss allocation rule:

```text
Apply capital losses against non-discountable gains first.
Then apply remaining losses against discountable gains.
Then apply the 50% discount to remaining discountable gains.
```

This is a reasonable simplification because it minimises taxable gains.

### 8.3 Current CGT calculation function

```python
def taxable_capital_gain_current_cgt(disposals: list[DisposalEvent]) -> float:
    short_gains = 0.0
    discountable_gains = 0.0
    losses = 0.0

    for d in disposals:
        gain = d.nominal_gain

        if gain < 0:
            losses += -gain
        elif d.eligible_for_12_month_discount:
            discountable_gains += gain
        else:
            short_gains += gain

    # Apply losses to short-term gains first.
    offset = min(short_gains, losses)
    short_gains -= offset
    losses -= offset

    # Apply remaining losses to discountable gains.
    offset = min(discountable_gains, losses)
    discountable_gains -= offset
    losses -= offset

    # Apply 50% discount after losses.
    taxable_discountable = discountable_gains * 0.50

    taxable_gain = short_gains + taxable_discountable
    return max(taxable_gain, 0.0)
```

### 8.4 Current CGT tax payable with $100,000 salary

```python
def current_cgt_tax_for_financial_year(
    disposals: list[DisposalEvent],
    fy: str,
    tax_table: ResidentTaxTable,
    salary: float = 100_000,
) -> float:
    taxable_gain = taxable_capital_gain_current_cgt(disposals)

    return incremental_tax_due_to_investments(
        tax_table=tax_table,
        fy=fy,
        salary=salary,
        investment_taxable_income=taxable_gain,
    )
```

---

## 9. Proposed Indexation CGT Model

### 9.1 Proposal context

The proposed model discussed for the 2026 budget would replace the 50% CGT discount with inflation-adjusted cost-base indexation from 1 July 2027, with a 30% minimum tax on net capital gains.

Because your backtest period is historical, you need to choose how to model the proposal:

```text
Mode A: counterfactual_all_history
    Pretend the proposed indexation system applied over the whole backtest.
    Best for comparing how the strategy behaves under the proposed regime.

Mode B: from_2027_only
    Use current rules historically, and proposed rules only from 1 July 2027.
    More legally realistic, but less useful for a 20-30 year historical experiment ending before 2027.
```

For your experiment, use:

```text
counterfactual_all_history
```

### 9.2 CPI indexation calculation

For each disposal:

```text
indexed_cost_base = cost_base × CPI_sell / CPI_buy
real_capital_gain = net_proceeds - indexed_cost_base
```

The fixed salary does not affect this CPI calculation.

The fixed salary affects the tax payable after the real gain is calculated.

### 9.3 CPI data structure

Create:

```text
data/cpi/australia_cpi_quarterly.csv
```

Example:

```csv
date,cpi
1996-03-31,67.1
1996-06-30,67.4
1996-09-30,67.8
...
2026-03-31,140.2
```

Use the latest CPI observation available on or before the buy/sell date.

```python
class CPISeries:
    def __init__(self, cpi: pd.Series):
        self.cpi = cpi.sort_index()

    def get_cpi(self, date: pd.Timestamp) -> float:
        valid = self.cpi.loc[self.cpi.index <= date]
        if valid.empty:
            raise ValueError(f"No CPI value available on or before {date}")
        return float(valid.iloc[-1])
```

### 9.4 Indexed disposal event

```python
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
```

### 9.5 Calculate real gain

```python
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
```

### 9.6 Handling losses under proposed indexation

The final law may specify exactly how indexed losses and nominal losses are handled. Until then, make this configurable.

Recommended prototype setting:

```text
indexation_loss_mode = "real_gains_nominal_losses"
```

Meaning:

```text
If a disposal has a real gain, count the real gain.
If a disposal has a nominal capital loss, count the nominal loss.
Do not allow CPI indexation to create an artificial larger capital loss.
```

Implementation:

```python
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
```

### 9.7 Net real capital gain for the financial year

```python
def net_real_capital_gain_proposed(
    disposals: list[DisposalEvent],
    cpi_series: CPISeries,
    loss_mode: str = "real_gains_nominal_losses",
) -> float:
    total = 0.0

    for d in disposals:
        indexed = calculate_indexed_disposal(d, cpi_series)
        total += proposed_real_gain_or_loss(indexed, mode=loss_mode)

    return max(total, 0.0)
```

### 9.8 Apply $100,000 salary and 30% minimum tax

For the proposed indexation model:

```text
1. Calculate net real capital gain after CPI indexation.
2. Calculate progressive incremental income tax caused by that gain on top of $100,000 salary.
3. Calculate 30% minimum tax on net real capital gain.
4. Tax payable is the greater of the two.
```

```python
def proposed_indexation_cgt_tax_for_financial_year(
    disposals: list[DisposalEvent],
    fy: str,
    tax_table: ResidentTaxTable,
    cpi_series: CPISeries,
    salary: float = 100_000,
    minimum_tax_rate: float = 0.30,
    loss_mode: str = "real_gains_nominal_losses",
) -> float:
    net_real_gain = net_real_capital_gain_proposed(
        disposals=disposals,
        cpi_series=cpi_series,
        loss_mode=loss_mode,
    )

    if net_real_gain <= 0:
        return 0.0

    progressive_tax = incremental_tax_due_to_investments(
        tax_table=tax_table,
        fy=fy,
        salary=salary,
        investment_taxable_income=net_real_gain,
    )

    minimum_tax = net_real_gain * minimum_tax_rate

    return max(progressive_tax, minimum_tax)
```

### 9.9 Example with $100,000 salary

Assume:

```text
Salary: $100,000
Nominal cost base: $10,000
Net sale proceeds: $20,000
CPI at buy: 100
CPI at sell: 125
```

Indexation:

```text
indexed cost base = $10,000 × 125 / 100 = $12,500
real gain = $20,000 - $12,500 = $7,500
```

Progressive tax using simplified 2025-26 brackets:

```text
Salary + real gain = $107,500
The $7,500 real gain falls in the 30% bracket.
Progressive tax on gain = $2,250
```

Minimum tax:

```text
30% × $7,500 = $2,250
```

Tax payable:

```text
max($2,250, $2,250) = $2,250
```

If the investor had a much lower salary, the 30% minimum could matter more. If the investor had a higher salary, the progressive marginal rate could exceed 30%.

---

## 10. Tax Payment Timing

### 10.1 Recommended first version

Deduct investment tax from the portfolio at the end of each financial year.

Suggested payment date:

```text
30 June, or the next available trading day after 30 June
```

This is a simplification. Real tax may be paid later through PAYG instalments or after assessment, but EOFY deduction keeps the model consistent and conservative.

### 10.2 Tax ledger object

```python
class FinancialYearTaxLedger:
    def __init__(self):
        self.disposals_by_fy: dict[str, list[DisposalEvent]] = {}

    def add_disposal(self, disposal: DisposalEvent):
        fy = australian_financial_year(disposal.sell_date)
        self.disposals_by_fy.setdefault(fy, []).append(disposal)

    def get_disposals(self, fy: str) -> list[DisposalEvent]:
        return self.disposals_by_fy.get(fy, [])
```

### 10.3 Paying tax from sleeves

Because the portfolio is sleeve-based, you need a rule for paying tax.

Recommended:

```text
Maintain a separate portfolio-level tax cash account.
When a stock is sold, proceeds stay inside that sleeve.
At EOFY, deduct tax proportionally from sleeves with cash.
If insufficient sleeve cash exists, sell down open positions proportionally to pay tax.
```

Simpler first version:

```text
Maintain a portfolio-level cash balance for tax.
When a sleeve sells, all cash remains in the sleeve.
At EOFY, deduct tax from total portfolio cash if available.
If not available, record tax_liability_unpaid and subtract it from ending value.
```

Most practical first implementation:

```python
portfolio.unpaid_tax_liability += max(0, tax_due - available_cash)
portfolio.cash -= min(tax_due, available_cash)
```

Then calculate portfolio value as:

```text
cash + market value - unpaid tax liability
```

This avoids forced selling complexity in version 1.

---

## 11. Signal Generation

### 11.1 Moving average

```python
def add_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sma_200"] = df["adjusted_close"].rolling(200).mean()
    df["above_sma_200"] = df["adjusted_close"] > df["sma_200"]
    df["below_sma_200"] = df["adjusted_close"] < df["sma_200"]

    df["buy_signal_raw"] = df["above_sma_200"].rolling(5).sum() == 5
    df["sell_signal_raw"] = df["below_sma_200"].rolling(5).sum() == 5

    # Shift by 1 day to avoid look-ahead bias.
    df["buy_signal"] = df["buy_signal_raw"].shift(1).fillna(False)
    df["sell_signal"] = df["sell_signal_raw"].shift(1).fillna(False)

    return df
```

### 11.2 Why shift the signal

The fifth close above the moving average is only known after that close happens.

Therefore:

```text
Signal date: t
Execution date: t+1
```

Without the shift, the backtest assumes you can trade at a closing price before knowing whether that closing price triggered the signal.

---

## 12. Allocation Weight Generation

### 12.1 Recommended constraints

```text
5 stocks
weights sum to 100%
minimum weight = 10%
maximum weight = 40%
weight step = 5%
```

### 12.2 Generate valid weights

Create `src/weights.py`:

```python
from itertools import product


def generate_weight_combinations(
    n_assets: int = 5,
    step: float = 0.05,
    min_weight: float = 0.10,
    max_weight: float = 0.40,
) -> list[tuple[float, ...]]:
    units_total = int(round(1.0 / step))
    min_units = int(round(min_weight / step))
    max_units = int(round(max_weight / step))

    combos = []

    for units in product(range(min_units, max_units + 1), repeat=n_assets):
        if sum(units) == units_total:
            combos.append(tuple(u * step for u in units))

    return combos


def choose_random_weights(valid_weight_combinations, rng):
    idx = rng.integers(0, len(valid_weight_combinations))
    return valid_weight_combinations[idx]
```

### 12.3 Unit test

```python
def test_generate_weight_combinations():
    combos = generate_weight_combinations(
        n_assets=5,
        step=0.05,
        min_weight=0.10,
        max_weight=0.40,
    )

    assert len(combos) > 0

    for combo in combos:
        assert len(combo) == 5
        assert abs(sum(combo) - 1.0) < 1e-9
        assert min(combo) >= 0.10
        assert max(combo) <= 0.40
```

---

## 13. Start Date Selection

### 13.1 Rule

Each trial must run for between 20 and 30 years.

Assume:

```text
end_date = latest available trading date in the dataset
```

Then:

```text
earliest_start = end_date - 30 years
latest_start   = end_date - 20 years
```

Choose a random trading day between those dates.

### 13.2 Code

```python
def choose_random_start_date(
    trading_days: pd.DatetimeIndex,
    end_date: pd.Timestamp,
    rng,
) -> pd.Timestamp:
    earliest = end_date - pd.DateOffset(years=30)
    latest = end_date - pd.DateOffset(years=20)

    candidates = trading_days[
        (trading_days >= earliest) &
        (trading_days <= latest)
    ]

    if len(candidates) == 0:
        raise ValueError("No valid trading days in 20-30 year start window.")

    return pd.Timestamp(rng.choice(candidates))
```

### 13.3 Ranking implication

Because trials have different lengths, do not rank by final value alone.

Rank by:

```text
after-tax CAGR
max drawdown
tax drag
brokerage drag
outperformance versus buy-and-hold
```

---

## 14. Eligible Universe Selection

### 14.1 Eligibility filters

For a given start date, a ticker is eligible if:

```text
it has at least 250 trading days of history before the start date
it has price data after the start date
it has sufficient liquidity before the start date
it has a minimum price above a threshold
it is not missing essential data
```

Example settings:

```python
MIN_HISTORY_DAYS = 250
DOLLAR_VOLUME_LOOKBACK_DAYS = 120
MIN_AVG_DOLLAR_VOLUME = 250_000
MIN_PRICE = 0.20
```

### 14.2 Code sketch

```python
def build_eligible_universe(price_data: dict[str, pd.DataFrame], start_date: pd.Timestamp):
    eligible = []

    for ticker, df in price_data.items():
        before = df[df.index < start_date]
        after = df[df.index >= start_date]

        if len(before) < 250:
            continue
        if after.empty:
            continue

        lookback = before.tail(120)
        if len(lookback) < 60:
            continue

        avg_price = lookback["adjusted_close"].mean()
        avg_dollar_volume = (lookback["adjusted_close"] * lookback["volume"]).mean()

        if avg_price < 0.20:
            continue
        if avg_dollar_volume < 250_000:
            continue

        eligible.append(ticker)

    return eligible
```

### 14.3 Randomly choose 5 stocks

```python
def choose_random_stocks(eligible_tickers: list[str], rng, n: int = 5) -> list[str]:
    if len(eligible_tickers) < n:
        raise ValueError("Not enough eligible stocks.")
    return rng.choice(eligible_tickers, size=n, replace=False).tolist()
```

---

## 15. Backtest State Objects

### 15.1 Sleeve state

```python
from dataclasses import dataclass
import pandas as pd


@dataclass
class SleeveState:
    ticker: str
    cash: float
    shares: int = 0
    in_market: bool = False

    # Open position tax tracking
    cost_base: float = 0.0
    buy_date: pd.Timestamp | None = None
    buy_price: float | None = None
    buy_brokerage: float = 0.0

    # Stats
    trades: int = 0
    brokerage_paid: float = 0.0
    realised_nominal_gain: float = 0.0
```

### 15.2 Portfolio state

```python
@dataclass
class PortfolioState:
    trial_id: int
    sleeves: list[SleeveState]
    unpaid_tax_liability: float = 0.0
    tax_paid: float = 0.0
```

---

## 16. Buy/Sell Execution

### 16.1 Max affordable shares

```python
def max_affordable_shares(cash: float, price: float) -> int:
    if cash <= 0 or price <= 0:
        return 0

    hi = int(cash // price)
    lo = 0

    while lo <= hi:
        mid = (lo + hi) // 2
        trade_value = mid * price
        brokerage = commsec_brokerage_cdia(trade_value)
        total_cost = trade_value + brokerage

        if total_cost <= cash:
            lo = mid + 1
        else:
            hi = mid - 1

    return hi
```

### 16.2 Execute buy

```python
def execute_buy(sleeve: SleeveState, date: pd.Timestamp, price: float):
    if sleeve.in_market:
        return None

    shares = max_affordable_shares(sleeve.cash, price)
    if shares <= 0:
        return None

    trade_value = shares * price
    brokerage = commsec_brokerage_cdia(trade_value)
    total_cost = trade_value + brokerage

    sleeve.cash -= total_cost
    sleeve.shares = shares
    sleeve.in_market = True
    sleeve.cost_base = total_cost
    sleeve.buy_date = date
    sleeve.buy_price = price
    sleeve.buy_brokerage = brokerage
    sleeve.trades += 1
    sleeve.brokerage_paid += brokerage

    return {
        "date": date,
        "ticker": sleeve.ticker,
        "side": "BUY",
        "price": price,
        "shares": shares,
        "trade_value": trade_value,
        "brokerage": brokerage,
        "cash_after": sleeve.cash,
    }
```

### 16.3 Execute sell

```python
def execute_sell(
    sleeve: SleeveState,
    date: pd.Timestamp,
    price: float,
    trial_id: int,
):
    if not sleeve.in_market or sleeve.shares <= 0:
        return None, None

    shares = sleeve.shares
    gross_proceeds = shares * price
    sell_brokerage = commsec_brokerage_cdia(gross_proceeds)
    net_proceeds = gross_proceeds - sell_brokerage
    nominal_gain = net_proceeds - sleeve.cost_base
    holding_days = (date - sleeve.buy_date).days

    disposal = DisposalEvent(
        trial_id=trial_id,
        ticker=sleeve.ticker,
        buy_date=sleeve.buy_date,
        sell_date=date,
        shares=shares,
        cost_base=sleeve.cost_base,
        gross_proceeds=gross_proceeds,
        sell_brokerage=sell_brokerage,
        net_proceeds=net_proceeds,
        nominal_gain=nominal_gain,
        holding_days=holding_days,
        eligible_for_12_month_discount=holding_days > 365,
    )

    sleeve.cash += net_proceeds
    sleeve.realised_nominal_gain += nominal_gain
    sleeve.shares = 0
    sleeve.in_market = False
    sleeve.cost_base = 0.0
    sleeve.buy_date = None
    sleeve.buy_price = None
    sleeve.buy_brokerage = 0.0
    sleeve.trades += 1
    sleeve.brokerage_paid += sell_brokerage

    trade = {
        "date": date,
        "ticker": sleeve.ticker,
        "side": "SELL",
        "price": price,
        "shares": shares,
        "trade_value": gross_proceeds,
        "brokerage": sell_brokerage,
        "net_proceeds": net_proceeds,
        "nominal_gain": nominal_gain,
        "cash_after": sleeve.cash,
    }

    return trade, disposal
```

---

## 17. Daily Backtest Loop

### 17.1 Main logic

For every trading day:

```text
for each sleeve:
    get the stock price
    if not in market and buy signal is true:
        buy
    if in market and sell signal is true:
        sell
    if dividend is paid and sleeve holds shares:
        add dividend cash
at financial year end:
    calculate investment tax using $100,000 salary assumption
    deduct tax from portfolio or record unpaid tax liability
record portfolio equity
```

### 17.2 Pseudocode

```python
def run_backtest(
    trial_id: int,
    price_data: dict[str, pd.DataFrame],
    signal_data: dict[str, pd.DataFrame],
    tickers: list[str],
    weights: list[float],
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    initial_capital: float,
    tax_model,
    tax_table: ResidentTaxTable,
    cpi_series: CPISeries | None = None,
    salary: float = 100_000,
):
    sleeves = [
        SleeveState(ticker=t, cash=initial_capital * w)
        for t, w in zip(tickers, weights)
    ]

    portfolio = PortfolioState(trial_id=trial_id, sleeves=sleeves)
    tax_ledger = FinancialYearTaxLedger()

    trade_log = []
    daily_equity = []
    disposal_log = []

    trading_days = build_master_trading_calendar(
        price_data=price_data,
        tickers=tickers,
        start_date=start_date,
        end_date=end_date,
    )

    previous_fy = None

    for date in trading_days:
        current_fy = australian_financial_year(date)

        # If a new financial year starts, pay tax for the previous FY.
        if previous_fy is not None and current_fy != previous_fy:
            disposals = tax_ledger.get_disposals(previous_fy)

            tax_due = tax_model.tax_for_financial_year(
                disposals=disposals,
                fy=previous_fy,
                tax_table=tax_table,
                cpi_series=cpi_series,
                salary=salary,
            )

            pay_tax_from_portfolio(portfolio, tax_due)

        previous_fy = current_fy

        for sleeve in sleeves:
            ticker = sleeve.ticker

            if not has_price(price_data, ticker, date):
                continue

            price = get_execution_price(price_data, ticker, date)
            buy_signal = get_buy_signal(signal_data, ticker, date)
            sell_signal = get_sell_signal(signal_data, ticker, date)

            if not sleeve.in_market and buy_signal:
                trade = execute_buy(sleeve, date, price)
                if trade is not None:
                    trade["trial_id"] = trial_id
                    trade_log.append(trade)

            elif sleeve.in_market and sell_signal:
                trade, disposal = execute_sell(
                    sleeve=sleeve,
                    date=date,
                    price=price,
                    trial_id=trial_id,
                )
                if trade is not None:
                    trade["trial_id"] = trial_id
                    trade_log.append(trade)
                    tax_ledger.add_disposal(disposal)
                    disposal_log.append(disposal)

            # Optional dividend handling.
            dividend = get_dividend(price_data, ticker, date)
            if dividend is not None and dividend > 0 and sleeve.in_market:
                sleeve.cash += sleeve.shares * dividend

        equity_row = calculate_daily_equity_row(
            date=date,
            portfolio=portfolio,
            price_data=price_data,
        )
        daily_equity.append(equity_row)

    # Pay tax for final partial/current FY if desired.
    final_fy = australian_financial_year(end_date)
    final_disposals = tax_ledger.get_disposals(final_fy)
    final_tax_due = tax_model.tax_for_financial_year(
        disposals=final_disposals,
        fy=final_fy,
        tax_table=tax_table,
        cpi_series=cpi_series,
        salary=salary,
    )
    pay_tax_from_portfolio(portfolio, final_tax_due)

    ending_mark_to_market = calculate_portfolio_value(
        portfolio=portfolio,
        price_data=price_data,
        date=end_date,
    )

    ending_after_tax_liquidation = estimate_after_tax_liquidation_value(
        portfolio=portfolio,
        price_data=price_data,
        date=end_date,
        tax_model=tax_model,
        tax_table=tax_table,
        cpi_series=cpi_series,
        salary=salary,
    )

    return {
        "daily_equity": pd.DataFrame(daily_equity),
        "trade_log": pd.DataFrame(trade_log),
        "disposal_log": disposal_log,
        "ending_mark_to_market": ending_mark_to_market,
        "ending_after_tax_liquidation": ending_after_tax_liquidation,
        "portfolio": portfolio,
    }
```

---

## 18. Tax Model Classes

### 18.1 Interface

```python
class TaxModel:
    name = "base"

    def tax_for_financial_year(
        self,
        disposals: list[DisposalEvent],
        fy: str,
        tax_table: ResidentTaxTable,
        cpi_series: CPISeries | None,
        salary: float,
    ) -> float:
        raise NotImplementedError
```

### 18.2 No tax model

```python
class NoTaxModel(TaxModel):
    name = "no_tax"

    def tax_for_financial_year(self, disposals, fy, tax_table, cpi_series, salary):
        return 0.0
```

### 18.3 Current CGT model

```python
class CurrentCGTModel(TaxModel):
    name = "current_cgt"

    def tax_for_financial_year(self, disposals, fy, tax_table, cpi_series, salary):
        taxable_gain = taxable_capital_gain_current_cgt(disposals)
        return incremental_tax_due_to_investments(
            tax_table=tax_table,
            fy=fy,
            salary=salary,
            investment_taxable_income=taxable_gain,
        )
```

### 18.4 Proposed indexation model

```python
class ProposedIndexationCGTModel(TaxModel):
    name = "proposed_indexation_cgt"

    def __init__(
        self,
        minimum_tax_rate: float = 0.30,
        loss_mode: str = "real_gains_nominal_losses",
    ):
        self.minimum_tax_rate = minimum_tax_rate
        self.loss_mode = loss_mode

    def tax_for_financial_year(self, disposals, fy, tax_table, cpi_series, salary):
        if cpi_series is None:
            raise ValueError("cpi_series is required for indexation CGT model")

        net_real_gain = net_real_capital_gain_proposed(
            disposals=disposals,
            cpi_series=cpi_series,
            loss_mode=self.loss_mode,
        )

        if net_real_gain <= 0:
            return 0.0

        progressive_tax = incremental_tax_due_to_investments(
            tax_table=tax_table,
            fy=fy,
            salary=salary,
            investment_taxable_income=net_real_gain,
        )

        minimum_tax = net_real_gain * self.minimum_tax_rate
        return max(progressive_tax, minimum_tax)
```

---

## 19. End-of-Backtest Liquidation Value

### 19.1 Why liquidation value matters

If one portfolio ends with large unrealised gains and another has already realised gains and paid tax, the mark-to-market comparison can be unfair.

Report both:

```text
ending_mark_to_market_value
ending_after_tax_liquidation_value
```

Use after-tax liquidation value for ranking.

### 19.2 Liquidation method

At the final date:

```text
Pretend all open positions are sold.
Apply sell brokerage.
Create disposal events.
Calculate final-year tax using $100,000 salary.
Subtract tax.
```

Do not mutate the actual backtest state unless you copy it first.

---

## 20. Metrics

### 20.1 Core metrics

For every trial, save:

```text
trial_id
seed
start_date
end_date
years_tested
stock tickers
weights
tax model
salary assumption
final mark-to-market value
final after-tax liquidation value
after-tax CAGR
max drawdown
number of buys
number of sells
total trades
brokerage paid
tax paid
unpaid tax liability
average cash percentage
average market exposure
realised nominal gain
realised indexed real gain, if applicable
```

### 20.2 Years tested

```python
def years_between(start_date, end_date):
    return (end_date - start_date).days / 365.25
```

### 20.3 CAGR

Use after-tax liquidation value:

```python
def calculate_cagr(start_value: float, end_value: float, years: float) -> float:
    if start_value <= 0 or end_value <= 0 or years <= 0:
        return float("nan")
    return (end_value / start_value) ** (1 / years) - 1
```

### 20.4 Max drawdown

```python
def calculate_max_drawdown(equity_curve: pd.Series) -> float:
    running_max = equity_curve.cummax()
    drawdown = equity_curve / running_max - 1.0
    return float(drawdown.min())
```

### 20.5 Brokerage drag

```python
brokerage_drag = total_brokerage_paid / initial_capital
```

Or annualised:

```python
annual_brokerage_drag = total_brokerage_paid / initial_capital / years_tested
```

### 20.6 Tax drag

```python
tax_drag = total_tax_paid / initial_capital
annual_tax_drag = total_tax_paid / initial_capital / years_tested
```

### 20.7 Buy-and-hold comparison

For each random trial, also calculate the buy-and-hold result for the same:

```text
start date
end date
5 stocks
starting weights
same brokerage assumptions
same tax model where applicable
same $100,000 salary assumption
```

Then save:

```text
strategy_after_tax_cagr
buy_hold_after_tax_cagr
excess_cagr_vs_buy_hold
strategy_final_value
buy_hold_final_value
excess_final_value
```

This is the most important comparison because it tests whether the 200-day rule actually adds value versus simply holding the same stocks.

---

## 21. Random Search Driver

### 21.1 Trial config

```python
@dataclass
class TrialConfig:
    trial_id: int
    seed: int
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    tickers: list[str]
    weights: tuple[float, ...]
    initial_capital: float
    tax_model_name: str
    salary: float = 100_000
```

### 21.2 Random search loop

```python
import time
import numpy as np
import pandas as pd


def run_random_search(
    price_data: dict[str, pd.DataFrame],
    signal_data: dict[str, pd.DataFrame],
    all_trading_days: pd.DatetimeIndex,
    tax_table: ResidentTaxTable,
    cpi_series: CPISeries,
    initial_capital: float = 10_000,
    salary: float = 100_000,
    max_trials: int = 100_000,
    max_runtime_seconds: int = 3600,
    batch_size: int = 1000,
    seed: int = 42,
):
    rng = np.random.default_rng(seed)

    valid_weight_combinations = generate_weight_combinations(
        n_assets=5,
        step=0.05,
        min_weight=0.10,
        max_weight=0.40,
    )

    end_date = get_latest_available_end_date(price_data)

    results = []
    trades = []
    start_time = time.time()

    for trial_id in range(max_trials):
        if time.time() - start_time >= max_runtime_seconds:
            break

        trial_seed = int(rng.integers(0, 2**32 - 1))
        trial_rng = np.random.default_rng(trial_seed)

        try:
            start_date = choose_random_start_date(
                trading_days=all_trading_days,
                end_date=end_date,
                rng=trial_rng,
            )

            eligible = build_eligible_universe(
                price_data=price_data,
                start_date=start_date,
            )

            tickers = choose_random_stocks(eligible, trial_rng, n=5)
            weights = choose_random_weights(valid_weight_combinations, trial_rng)

            tax_model = choose_tax_model(trial_rng)

            bt = run_backtest(
                trial_id=trial_id,
                price_data=price_data,
                signal_data=signal_data,
                tickers=tickers,
                weights=weights,
                start_date=start_date,
                end_date=end_date,
                initial_capital=initial_capital,
                tax_model=tax_model,
                tax_table=tax_table,
                cpi_series=cpi_series,
                salary=salary,
            )

            metrics = calculate_metrics(
                daily_equity=bt["daily_equity"],
                trade_log=bt["trade_log"],
                initial_capital=initial_capital,
                start_date=start_date,
                end_date=end_date,
                ending_after_tax_liquidation=bt["ending_after_tax_liquidation"],
            )

            row = {
                "trial_id": trial_id,
                "seed": trial_seed,
                "start_date": start_date,
                "end_date": end_date,
                "salary_assumption": salary,
                "tax_model": tax_model.name,
                "ticker_1": tickers[0],
                "ticker_2": tickers[1],
                "ticker_3": tickers[2],
                "ticker_4": tickers[3],
                "ticker_5": tickers[4],
                "weight_1": weights[0],
                "weight_2": weights[1],
                "weight_3": weights[2],
                "weight_4": weights[3],
                "weight_5": weights[4],
                **metrics,
            }

            results.append(row)

            if len(bt["trade_log"]) > 0:
                trades.append(bt["trade_log"])

        except Exception as e:
            results.append({
                "trial_id": trial_id,
                "seed": trial_seed,
                "error": str(e),
            })

        if (trial_id + 1) % batch_size == 0:
            save_results_batch(results, trades, batch_id=trial_id + 1)
            results = []
            trades = []

    if results:
        save_results_batch(results, trades, batch_id="final")
```

### 21.3 Tax model selection

Because your main question is about CGT effects, run separate batches for tax scenarios rather than randomly mixing them.

Recommended:

```text
Batch 1: no tax
Batch 2: current CGT with $100,000 salary
Batch 3: proposed indexation CGT with $100,000 salary
```

This makes results easier to compare.

If you want random model selection anyway:

```python
def choose_tax_model(rng):
    choice = rng.choice([
        "no_tax",
        "current_cgt",
        "proposed_indexation_cgt",
    ])

    if choice == "no_tax":
        return NoTaxModel()
    if choice == "current_cgt":
        return CurrentCGTModel()
    if choice == "proposed_indexation_cgt":
        return ProposedIndexationCGTModel()

    raise ValueError(choice)
```

---

## 22. Result Files

### 22.1 Save one CSV or Parquet per batch

Use Parquet if possible:

```text
outputs/results/results_batch_001.parquet
outputs/results/results_batch_002.parquet
outputs/trades/trades_batch_001.parquet
outputs/logs/errors_batch_001.csv
```

Parquet is better for large runs.

### 22.2 Results schema

```text
trial_id
seed
start_date
end_date
years_tested
salary_assumption
tax_model

ticker_1
ticker_2
ticker_3
ticker_4
ticker_5

weight_1
weight_2
weight_3
weight_4
weight_5

initial_capital
ending_mark_to_market
ending_after_tax_liquidation
after_tax_cagr
max_drawdown
number_of_trades
buy_count
sell_count
brokerage_paid
tax_paid
unpaid_tax_liability
average_cash_pct
average_market_exposure
realised_nominal_gain
realised_real_gain
buy_hold_ending_after_tax_liquidation
buy_hold_after_tax_cagr
excess_cagr_vs_buy_hold
error
```

---

## 23. Analysis After the Random Search

### 23.1 Do not only trust the best trial

The best trial may be a fluke.

Analyse:

```text
top 1% of trials
top 5% of trials
median trial
bottom 10% of trials
frequency of each stock among top trials
average weights of each stock among top trials
performance by start year
performance by tax model
performance versus buy-and-hold
```

### 23.2 Useful ranking filters

Example:

```text
Only keep trials where:
    after_tax_cagr > buy_hold_after_tax_cagr
    max_drawdown > -50%
    number_of_trades is not excessive
    ending_after_tax_liquidation > initial_capital
```

Then rank by:

```text
excess CAGR versus buy-and-hold
then after-tax CAGR
then lower max drawdown
then lower tax drag
```

### 23.3 Stock frequency report

```python
def stock_frequency_in_top_results(results: pd.DataFrame, top_n: int = 1000):
    top = results.sort_values("after_tax_cagr", ascending=False).head(top_n)
    tickers = pd.concat([
        top["ticker_1"],
        top["ticker_2"],
        top["ticker_3"],
        top["ticker_4"],
        top["ticker_5"],
    ])
    return tickers.value_counts()
```

### 23.4 Weight analysis

Convert results from wide to long:

```python
def weights_long(results: pd.DataFrame):
    rows = []
    for _, r in results.iterrows():
        for i in range(1, 6):
            rows.append({
                "trial_id": r["trial_id"],
                "ticker": r[f"ticker_{i}"],
                "weight": r[f"weight_{i}"],
                "after_tax_cagr": r["after_tax_cagr"],
                "max_drawdown": r["max_drawdown"],
            })
    return pd.DataFrame(rows)
```

Then analyse:

```text
average weight by ticker among top trials
median weight by ticker among top trials
best-performing weight ranges
```

---

## 24. Performance and Tractability

Each trial processes approximately:

```text
5 stocks × 5,000 to 7,500 trading days
```

This is tractable on a home computer.

Reasonable targets:

```text
10,000 trials: easy
100,000 trials: realistic with decent code
1,000,000 trials: possible if vectorised/optimised and data is preloaded
```

Speed tips:

```text
Precompute all 200-day signals for every ticker once.
Precompute valid weight combinations once.
Keep price data in memory.
Use Parquet instead of CSV for large outputs.
Save results in batches.
Avoid recalculating CPI lookups slowly inside tight loops.
Avoid Python object-heavy tax calculations unless needed.
```

For version 1, prioritise correctness over speed.

---

## 25. Validation Checklist

Before running a large search, test one hand-picked portfolio.

### 25.1 Signal validation

Check manually:

```text
The 200-day moving average starts only after 200 data points.
The buy signal appears only after 5 consecutive closes above the MA.
The sell signal appears only after 5 consecutive closes below the MA.
Signals are shifted by 1 day before execution.
```

### 25.2 Brokerage validation

Check:

```text
A $900 buy charges $5.
A $2,500 buy charges $10.
A $7,000 sell charges $19.95.
A $20,000 sell charges $29.95.
A $50,000 sell charges $60.
```

### 25.3 Tax validation with $100,000 salary

Check simple cases:

```text
No realised gains -> no investment tax.
$10,000 current taxable capital gain -> about $3,000 tax under 2025-26 simplified brackets.
$50,000 current taxable capital gain -> part at 30%, part at 37% because salary + gain exceeds $135,000.
Capital loss should not reduce salary tax.
Capital loss should offset other capital gains.
```

### 25.4 Portfolio validation

Check:

```text
Initial sleeve cash sums to $10,000.
Each sleeve only trades its own ticker.
Cash from one sleeve does not buy another ticker.
No fractional shares are bought.
Portfolio value equals cash + market value - unpaid tax liability.
```

### 25.5 End value validation

Report both:

```text
mark-to-market ending value
after-tax liquidation ending value
```

The after-tax liquidation value should be less than or equal to mark-to-market value if there are unrealised gains.

---

## 26. Configuration File Example

Create `config.yaml`:

```yaml
initial_capital: 10000
salary: 100000

strategy:
  moving_average_days: 200
  confirmation_days: 5
  execution_timing: next_close

random_search:
  seed: 42
  max_trials: 100000
  max_runtime_seconds: 3600
  batch_size: 1000
  min_years: 20
  max_years: 30

weights:
  n_assets: 5
  step: 0.05
  min_weight: 0.10
  max_weight: 0.40

universe:
  min_history_days_before_start: 250
  dollar_volume_lookback_days: 120
  min_average_daily_dollar_volume: 250000
  min_price: 0.20
  include_delisted: true

brokerage:
  model: commsec_cdia

cash:
  model: zero_interest

tax:
  models:
    - no_tax
    - current_cgt
    - proposed_indexation_cgt
  salary: 100000
  include_medicare_levy: false
  proposed_indexation:
    minimum_tax_rate: 0.30
    mode: counterfactual_all_history
    loss_mode: real_gains_nominal_losses
```

---

## 27. Implementation Order

Build in this order:

```text
1. Load and clean price data.
2. Generate 200-day / 5-day signals for all tickers.
3. Implement CommSec brokerage function and tests.
4. Implement weight generation and tests.
5. Implement one-sleeve buy/sell mechanics.
6. Implement 5-sleeve backtest without tax.
7. Add current CGT tax ledger with $100,000 salary.
8. Add proposed indexation CGT tax ledger with CPI and $100,000 salary.
9. Add buy-and-hold comparison.
10. Add random trial generation.
11. Add batch saving.
12. Add result analysis scripts.
```

---

## 28. Minimum Viable Version

The first working version should support:

```text
fixed $10,000 starting capital
fixed $100,000 salary
random start date between 20 and 30 years before end date
random 5 stocks
random fixed weights
200-day / 5-day buy-sell rule
CommSec brokerage
no tax model
current CGT model
proposed indexation CGT model
CSV/Parquet result output
```

Do not start with:

```text
franking credits
complex corporate action repair
forced tax-selling
PAYG instalment timing
monthly contribution plans
portfolio rebalancing
optimisation algorithms
```

Add those only after the base backtest works.

---

## 29. Known Simplifications to Document in Results

Every output report should state:

```text
This is a backtest, not a prediction.
The strategy rule is fixed at 200-day moving average and 5 consecutive closes.
The investor salary is assumed to be $100,000 per financial year.
Tax is estimated, not tax advice.
The proposed indexation CGT model is based on announced/proposed settings and may differ from final legislation.
The indexation model is counterfactual if applied to years before 1 July 2027.
Brokerage assumes CommSec online/app trades settled through CDIA or CommSec Margin Loan.
Results depend heavily on data quality, delisted-stock handling, dividends, and corporate actions.
```

---

## 30. Source Notes

The specification assumes:

- CommSec Australian shares online/app brokerage settled through CDIA or CommSec Margin Loan:
  - Up to $1,000: $5
  - Over $1,000 to $3,000: $10
  - Over $3,000 to $10,000: $19.95
  - Over $10,000 to $25,000: $29.95
  - Over $25,000: 0.12%
  - Source: https://www.commsec.com.au/support/rates-and-fees.html

- Simplified 2025-26 Australian resident tax brackets excluding Medicare levy:
  - $0-$18,200: 0%
  - $18,201-$45,000: 16%
  - $45,001-$135,000: 30%
  - $135,001-$190,000: 37%
  - Over $190,000: 45%
  - Source: Australian Taxation Office resident tax rates page and public 2025-26 tax table summaries.

- Proposed indexation CGT assumption:
  - From 1 July 2027, the 50% CGT discount would be replaced by cost-base indexation, with a 30% minimum tax on net capital gains.
  - This proposal may not be final law. Code it as a configurable scenario, not as a hard-coded permanent truth.
---

## 24. Live Web-Based Results Interface

### 24.1 Objective

Replace the idea of a pure CSV-only workflow with a live browser dashboard that updates while the random simulation is running.

The dashboard should show:

```text
1. Simulation progress
2. Number of completed trials
3. Best/winning portfolio so far
4. Winning portfolio's 5 stocks
5. Winning portfolio's fixed allocation weights
6. Winning portfolio's absolute dollar return
7. Winning portfolio's percentage return
8. Winning portfolio's CAGR
9. Winning portfolio's max drawdown
10. A time-series chart of portfolio value for many/all trials
11. Each trial's start and end date
12. All other experiments visible in the chart, coloured from worst return to best return
13. A sortable table of completed trials
```

The trading strategy remains fixed:

```text
Buy when close > 200-day moving average for 5 consecutive trading days.
Sell when close < 200-day moving average for 5 consecutive trading days.
```

The dashboard must not change or randomise the trading rule.

---

## 25. Recommended Dashboard Architecture

### 25.1 Use a simple local web stack

For this project, the simplest useful architecture is:

```text
Simulation runner process
    ↓ writes results continuously
SQLite database in WAL mode
    ↓ read by dashboard every few seconds
Dash + Plotly web dashboard
    ↓ viewed in browser
http://127.0.0.1:8050
```

Recommended stack:

```text
Python backtest engine:   existing simulation code
Database:                 SQLite
Dashboard framework:      Dash
Charting:                 Plotly
Data handling:            pandas
Optional storage:          Parquet for full detailed equity curves
```

Why this stack works well:

```text
Dash is Python-native.
Plotly handles interactive time-series charts.
SQLite avoids complex infrastructure.
SQLite WAL mode allows one writer and one dashboard reader at the same time.
The simulation can run in one terminal while the web app runs in another terminal.
```

### 25.2 Two-process model

Run the simulation and dashboard separately.

Terminal 1:

```bash
python run_random_search.py --db outputs/live/live_results.sqlite --max-runtime-seconds 3600
```

Terminal 2:

```bash
python web/dashboard_app.py --db outputs/live/live_results.sqlite
```

Then open:

```text
http://127.0.0.1:8050
```

This is easier than embedding the simulation inside the web app.

### 25.3 Why not only CSV?

CSV is fine for a final export, but not ideal for live monitoring.

Use SQLite as the live store and optionally export CSV/Parquet later.

```text
Live dashboard reads SQLite.
Final analysis can still export CSV or Parquet.
```

---

## 26. Updated Project Structure With Web Dashboard

Update the project structure to include a web folder and live database output.

```text
asx_backtest/
    data/
        prices/
        dividends/
        cpi/
        tax_rates/
        universes/

    outputs/
        live/
            live_results.sqlite
        results/
            results_batch_001.parquet
            results_batch_002.parquet
        trades/
        equity_curves/
            full_daily_top_trials/
            sampled_dashboard_curves/
        logs/

    src/
        config.py
        brokerage.py
        tax.py
        signals.py
        universe.py
        weights.py
        backtest.py
        metrics.py
        random_search.py
        live_store.py
        dashboard_sampling.py
        io.py
        analysis.py

    web/
        dashboard_app.py
        dashboard_data.py
        dashboard_figures.py
        dashboard_layout.py
        assets/
            custom.css

    tests/
        test_brokerage.py
        test_tax.py
        test_signals.py
        test_weights.py
        test_backtest_smoke.py
        test_live_store.py
        test_dashboard_sampling.py

    run_random_search.py
    analyse_results.py
```

---

## 27. Live Result Storage Design

### 27.1 Why use SQLite

The simulation produces many small records over time. A live dashboard needs to read those records while the simulation continues.

SQLite is suitable because:

```text
It is built into Python.
It has no server setup.
It supports local single-user workloads well.
WAL mode allows the dashboard to read while the simulation writes.
It can store trial summaries, equity points and run-state metadata.
```

### 27.2 Database file

Use:

```text
outputs/live/live_results.sqlite
```

### 27.3 Enable WAL mode

Create `src/live_store.py`:

```python
import sqlite3
from pathlib import Path


def connect_live_db(db_path: str | Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path, timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn
```

### 27.4 Database schema

Create these tables:

```sql
CREATE TABLE IF NOT EXISTS run_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    run_started_at TEXT,
    last_updated_at TEXT,
    status TEXT,
    max_trials INTEGER,
    completed_trials INTEGER,
    failed_trials INTEGER,
    max_runtime_seconds INTEGER,
    elapsed_seconds REAL,
    trials_per_minute REAL,
    best_trial_id INTEGER,
    best_score REAL,
    message TEXT
);

CREATE TABLE IF NOT EXISTS trials (
    trial_id INTEGER PRIMARY KEY,
    seed INTEGER,
    status TEXT,
    error TEXT,

    start_date TEXT,
    end_date TEXT,
    years_tested REAL,

    initial_capital REAL,
    salary_assumption REAL,
    tax_model TEXT,

    ticker_1 TEXT,
    ticker_2 TEXT,
    ticker_3 TEXT,
    ticker_4 TEXT,
    ticker_5 TEXT,

    weight_1 REAL,
    weight_2 REAL,
    weight_3 REAL,
    weight_4 REAL,
    weight_5 REAL,

    ending_mark_to_market REAL,
    ending_after_tax_liquidation REAL,
    absolute_return REAL,
    total_return_pct REAL,
    after_tax_cagr REAL,
    max_drawdown REAL,

    number_of_trades INTEGER,
    buy_count INTEGER,
    sell_count INTEGER,
    brokerage_paid REAL,
    tax_paid REAL,
    unpaid_tax_liability REAL,
    average_cash_pct REAL,
    average_market_exposure REAL,

    buy_hold_ending_after_tax_liquidation REAL,
    buy_hold_after_tax_cagr REAL,
    excess_cagr_vs_buy_hold REAL,

    created_at TEXT
);

CREATE TABLE IF NOT EXISTS trial_equity_points (
    trial_id INTEGER,
    point_index INTEGER,
    date TEXT,
    equity REAL,
    drawdown REAL,
    progress_pct REAL,
    PRIMARY KEY (trial_id, point_index),
    FOREIGN KEY (trial_id) REFERENCES trials(trial_id)
);

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trial_id INTEGER,
    date TEXT,
    ticker TEXT,
    side TEXT,
    price REAL,
    shares INTEGER,
    trade_value REAL,
    brokerage REAL,
    net_proceeds REAL,
    nominal_gain REAL,
    cash_after REAL
);

CREATE INDEX IF NOT EXISTS idx_trials_cagr ON trials(after_tax_cagr);
CREATE INDEX IF NOT EXISTS idx_trials_return ON trials(total_return_pct);
CREATE INDEX IF NOT EXISTS idx_trials_created ON trials(created_at);
CREATE INDEX IF NOT EXISTS idx_equity_trial ON trial_equity_points(trial_id);
```

### 27.5 Python schema creation

Add this to `src/live_store.py`:

```python
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    run_started_at TEXT,
    last_updated_at TEXT,
    status TEXT,
    max_trials INTEGER,
    completed_trials INTEGER,
    failed_trials INTEGER,
    max_runtime_seconds INTEGER,
    elapsed_seconds REAL,
    trials_per_minute REAL,
    best_trial_id INTEGER,
    best_score REAL,
    message TEXT
);

CREATE TABLE IF NOT EXISTS trials (
    trial_id INTEGER PRIMARY KEY,
    seed INTEGER,
    status TEXT,
    error TEXT,
    start_date TEXT,
    end_date TEXT,
    years_tested REAL,
    initial_capital REAL,
    salary_assumption REAL,
    tax_model TEXT,
    ticker_1 TEXT,
    ticker_2 TEXT,
    ticker_3 TEXT,
    ticker_4 TEXT,
    ticker_5 TEXT,
    weight_1 REAL,
    weight_2 REAL,
    weight_3 REAL,
    weight_4 REAL,
    weight_5 REAL,
    ending_mark_to_market REAL,
    ending_after_tax_liquidation REAL,
    absolute_return REAL,
    total_return_pct REAL,
    after_tax_cagr REAL,
    max_drawdown REAL,
    number_of_trades INTEGER,
    buy_count INTEGER,
    sell_count INTEGER,
    brokerage_paid REAL,
    tax_paid REAL,
    unpaid_tax_liability REAL,
    average_cash_pct REAL,
    average_market_exposure REAL,
    buy_hold_ending_after_tax_liquidation REAL,
    buy_hold_after_tax_cagr REAL,
    excess_cagr_vs_buy_hold REAL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS trial_equity_points (
    trial_id INTEGER,
    point_index INTEGER,
    date TEXT,
    equity REAL,
    drawdown REAL,
    progress_pct REAL,
    PRIMARY KEY (trial_id, point_index)
);

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trial_id INTEGER,
    date TEXT,
    ticker TEXT,
    side TEXT,
    price REAL,
    shares INTEGER,
    trade_value REAL,
    brokerage REAL,
    net_proceeds REAL,
    nominal_gain REAL,
    cash_after REAL
);

CREATE INDEX IF NOT EXISTS idx_trials_cagr ON trials(after_tax_cagr);
CREATE INDEX IF NOT EXISTS idx_trials_return ON trials(total_return_pct);
CREATE INDEX IF NOT EXISTS idx_trials_created ON trials(created_at);
CREATE INDEX IF NOT EXISTS idx_equity_trial ON trial_equity_points(trial_id);
"""


def initialise_live_db(conn: sqlite3.Connection):
    conn.executescript(SCHEMA_SQL)
    conn.execute(
        """
        INSERT OR IGNORE INTO run_state (
            id,
            status,
            completed_trials,
            failed_trials,
            elapsed_seconds,
            trials_per_minute
        ) VALUES (1, 'initialised', 0, 0, 0, 0)
        """
    )
    conn.commit()
```

---

## 28. Dashboard Equity Curves: Do Not Store Too Much

### 28.1 Problem

A 30-year daily backtest has roughly:

```text
7,500 trading days per trial
```

If you run 100,000 trials and store every daily point:

```text
100,000 × 7,500 = 750,000,000 equity points
```

That is too much for a simple browser dashboard.

### 28.2 Solution

Store two versions of equity curves:

```text
1. Full daily curve
   Store only for the current best trial, top N trials, or selected trials.

2. Downsampled dashboard curve
   Store for every completed trial.
```

The dashboard curve should have about:

```text
100 to 250 points per trial
```

This gives enough shape to see portfolio progress without overwhelming the browser.

### 28.3 Recommended setting

Use:

```python
DASHBOARD_EQUITY_POINTS = 150
```

For 100,000 trials:

```text
100,000 × 150 = 15,000,000 equity points
```

That is still large, but far more realistic than 750 million.

For a first home-computer version, use:

```python
DASHBOARD_EQUITY_POINTS = 100
MAX_CURVES_RENDERED_IN_BROWSER = 5000
```

The database can store all dashboard curves, but the browser may not be able to draw all of them smoothly once the run is very large.

### 28.4 Downsample function

Create `src/dashboard_sampling.py`:

```python
import numpy as np
import pandas as pd


def downsample_equity_curve_for_dashboard(
    daily_equity: pd.DataFrame,
    max_points: int = 150,
) -> pd.DataFrame:
    """
    Downsample a daily equity curve for browser display.

    Required input columns:
        date
        equity

    Output columns:
        point_index
        date
        equity
        drawdown
        progress_pct
    """
    if daily_equity.empty:
        return pd.DataFrame(columns=[
            "point_index",
            "date",
            "equity",
            "drawdown",
            "progress_pct",
        ])

    df = daily_equity.copy()
    df = df.sort_values("date").reset_index(drop=True)

    if len(df) <= max_points:
        sampled = df.copy()
    else:
        idx = np.linspace(0, len(df) - 1, max_points).round().astype(int)
        idx = np.unique(idx)
        sampled = df.iloc[idx].copy()

    sampled = sampled.reset_index(drop=True)
    sampled["point_index"] = sampled.index

    running_max = sampled["equity"].cummax()
    sampled["drawdown"] = sampled["equity"] / running_max - 1.0

    if len(sampled) == 1:
        sampled["progress_pct"] = 1.0
    else:
        sampled["progress_pct"] = sampled.index / (len(sampled) - 1)

    return sampled[["point_index", "date", "equity", "drawdown", "progress_pct"]]
```

### 28.5 Why use actual date and progress percentage

Your simulations start on random dates between 20 and 30 years before the end date.

The dashboard should support two chart modes:

```text
Actual date mode:
    X-axis = calendar date.
    This shows each simulation's actual start and end date.

Normalised progress mode:
    X-axis = percentage through backtest, from 0% to 100%.
    This makes 20-year and 30-year trials easier to compare.
```

Recommended default:

```text
Actual date mode
```

because you specifically want to see each simulation start and end date.

---

## 29. Writing Live Results From the Simulation

### 29.1 Trial summary calculation

Every successful trial should produce one row for the `trials` table.

Add these calculated fields:

```python
absolute_return = ending_after_tax_liquidation - initial_capital

total_return_pct = (
    ending_after_tax_liquidation / initial_capital - 1.0
)
```

Because trial lengths vary between 20 and 30 years, also calculate:

```python
after_tax_cagr
```

Use CAGR for the default ranking, but still show absolute and percentage returns in the dashboard.

### 29.2 Insert one trial result

Add to `src/live_store.py`:

```python
from datetime import datetime, timezone
import pandas as pd


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def insert_trial_result(
    conn: sqlite3.Connection,
    trial_summary: dict,
    dashboard_equity_curve: pd.DataFrame,
    trade_log: pd.DataFrame | None = None,
):
    """
    Insert one completed trial summary plus its downsampled equity curve.
    """
    trial_summary = dict(trial_summary)
    trial_summary.setdefault("created_at", utc_now_iso())
    trial_summary.setdefault("status", "completed")
    trial_summary.setdefault("error", None)

    columns = list(trial_summary.keys())
    placeholders = ", ".join(["?"] * len(columns))
    col_sql = ", ".join(columns)

    values = [trial_summary[c] for c in columns]

    with conn:
        conn.execute(
            f"""
            INSERT OR REPLACE INTO trials ({col_sql})
            VALUES ({placeholders})
            """,
            values,
        )

        curve_rows = []
        for _, row in dashboard_equity_curve.iterrows():
            curve_rows.append((
                trial_summary["trial_id"],
                int(row["point_index"]),
                pd.Timestamp(row["date"]).date().isoformat(),
                float(row["equity"]),
                float(row["drawdown"]),
                float(row["progress_pct"]),
            ))

        conn.executemany(
            """
            INSERT OR REPLACE INTO trial_equity_points (
                trial_id,
                point_index,
                date,
                equity,
                drawdown,
                progress_pct
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            curve_rows,
        )

        if trade_log is not None and not trade_log.empty:
            trade_rows = []
            for _, t in trade_log.iterrows():
                trade_rows.append((
                    int(t["trial_id"]),
                    pd.Timestamp(t["date"]).date().isoformat(),
                    str(t["ticker"]),
                    str(t["side"]),
                    float(t["price"]),
                    int(t["shares"]),
                    float(t["trade_value"]),
                    float(t["brokerage"]),
                    float(t.get("net_proceeds", 0.0) or 0.0),
                    float(t.get("nominal_gain", 0.0) or 0.0),
                    float(t.get("cash_after", 0.0) or 0.0),
                ))

            conn.executemany(
                """
                INSERT INTO trades (
                    trial_id,
                    date,
                    ticker,
                    side,
                    price,
                    shares,
                    trade_value,
                    brokerage,
                    net_proceeds,
                    nominal_gain,
                    cash_after
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                trade_rows,
            )
```

### 29.3 Insert failed trials

Failed trials should also be visible so you can debug bad data.

```python
def insert_failed_trial(
    conn: sqlite3.Connection,
    trial_id: int,
    seed: int,
    error: str,
):
    with conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO trials (
                trial_id,
                seed,
                status,
                error,
                created_at
            ) VALUES (?, ?, 'failed', ?, ?)
            """,
            (trial_id, seed, error, utc_now_iso()),
        )
```

### 29.4 Update run state

```python
def update_run_state(
    conn: sqlite3.Connection,
    *,
    status: str,
    max_trials: int,
    completed_trials: int,
    failed_trials: int,
    max_runtime_seconds: int,
    elapsed_seconds: float,
    best_trial_id: int | None,
    best_score: float | None,
    message: str = "",
):
    trials_per_minute = (
        completed_trials / elapsed_seconds * 60
        if elapsed_seconds > 0
        else 0.0
    )

    with conn:
        conn.execute(
            """
            INSERT INTO run_state (
                id,
                run_started_at,
                last_updated_at,
                status,
                max_trials,
                completed_trials,
                failed_trials,
                max_runtime_seconds,
                elapsed_seconds,
                trials_per_minute,
                best_trial_id,
                best_score,
                message
            ) VALUES (
                1,
                COALESCE((SELECT run_started_at FROM run_state WHERE id = 1), ?),
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                ?,
                ?
            )
            ON CONFLICT(id) DO UPDATE SET
                last_updated_at = excluded.last_updated_at,
                status = excluded.status,
                max_trials = excluded.max_trials,
                completed_trials = excluded.completed_trials,
                failed_trials = excluded.failed_trials,
                max_runtime_seconds = excluded.max_runtime_seconds,
                elapsed_seconds = excluded.elapsed_seconds,
                trials_per_minute = excluded.trials_per_minute,
                best_trial_id = excluded.best_trial_id,
                best_score = excluded.best_score,
                message = excluded.message
            """,
            (
                utc_now_iso(),
                utc_now_iso(),
                status,
                max_trials,
                completed_trials,
                failed_trials,
                max_runtime_seconds,
                elapsed_seconds,
                trials_per_minute,
                best_trial_id,
                best_score,
                message,
            ),
        )
```

---

## 30. Modify the Random Search Driver for Live Output

### 30.1 Add database argument

Update `run_random_search.py` so it accepts:

```bash
--db outputs/live/live_results.sqlite
```

Example CLI parser:

```python
import argparse


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="outputs/live/live_results.sqlite")
    parser.add_argument("--max-trials", type=int, default=100_000)
    parser.add_argument("--max-runtime-seconds", type=int, default=3600)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--dashboard-equity-points", type=int, default=150)
    return parser.parse_args()
```

### 30.2 Insert results as trials finish

Inside the random search loop, after a successful backtest:

```python
from src.dashboard_sampling import downsample_equity_curve_for_dashboard
from src.live_store import insert_trial_result, insert_failed_trial, update_run_state


dashboard_curve = downsample_equity_curve_for_dashboard(
    bt["daily_equity"],
    max_points=args.dashboard_equity_points,
)

trial_summary = {
    "trial_id": trial_id,
    "seed": trial_seed,
    "status": "completed",
    "error": None,
    "start_date": start_date.date().isoformat(),
    "end_date": end_date.date().isoformat(),
    "years_tested": metrics["years_tested"],
    "initial_capital": initial_capital,
    "salary_assumption": salary,
    "tax_model": tax_model.name,

    "ticker_1": tickers[0],
    "ticker_2": tickers[1],
    "ticker_3": tickers[2],
    "ticker_4": tickers[3],
    "ticker_5": tickers[4],

    "weight_1": weights[0],
    "weight_2": weights[1],
    "weight_3": weights[2],
    "weight_4": weights[3],
    "weight_5": weights[4],

    "ending_mark_to_market": metrics["ending_mark_to_market"],
    "ending_after_tax_liquidation": metrics["ending_after_tax_liquidation"],
    "absolute_return": metrics["ending_after_tax_liquidation"] - initial_capital,
    "total_return_pct": metrics["ending_after_tax_liquidation"] / initial_capital - 1.0,
    "after_tax_cagr": metrics["after_tax_cagr"],
    "max_drawdown": metrics["max_drawdown"],

    "number_of_trades": metrics["number_of_trades"],
    "buy_count": metrics["buy_count"],
    "sell_count": metrics["sell_count"],
    "brokerage_paid": metrics["brokerage_paid"],
    "tax_paid": metrics["tax_paid"],
    "unpaid_tax_liability": metrics["unpaid_tax_liability"],
    "average_cash_pct": metrics["average_cash_pct"],
    "average_market_exposure": metrics["average_market_exposure"],

    "buy_hold_ending_after_tax_liquidation": metrics["buy_hold_ending_after_tax_liquidation"],
    "buy_hold_after_tax_cagr": metrics["buy_hold_after_tax_cagr"],
    "excess_cagr_vs_buy_hold": metrics["excess_cagr_vs_buy_hold"],
}

insert_trial_result(
    conn=live_conn,
    trial_summary=trial_summary,
    dashboard_equity_curve=dashboard_curve,
    trade_log=bt["trade_log"],
)
```

### 30.3 Choose the winning portfolio

Because start dates vary from 20 to 30 years, use CAGR as the default winner metric.

Recommended default:

```text
winning trial = highest after_tax_cagr among completed trials
```

Also allow the dashboard user to switch ranking metric to:

```text
ending_after_tax_liquidation
absolute_return
total_return_pct
after_tax_cagr
excess_cagr_vs_buy_hold
lowest max_drawdown
```

### 30.4 Update run state every few trials

Do not update `run_state` after every single trial if performance suffers. Update every 5, 10, or 50 trials.

```python
if trial_id % 10 == 0:
    best = get_best_trial_from_db(live_conn, metric="after_tax_cagr")
    update_run_state(
        conn=live_conn,
        status="running",
        max_trials=max_trials,
        completed_trials=completed_trials,
        failed_trials=failed_trials,
        max_runtime_seconds=max_runtime_seconds,
        elapsed_seconds=time.time() - start_time,
        best_trial_id=best["trial_id"] if best else None,
        best_score=best["after_tax_cagr"] if best else None,
        message="Simulation running",
    )
```

---

## 31. Dashboard Layout Requirements

### 31.1 Main sections

The dashboard should have these sections:

```text
Header
    Title
    Run status
    Completed trials
    Trials per minute
    Elapsed time

Winning portfolio panel
    Winning trial id
    Start date
    End date
    Years tested
    Tax model
    Initial capital
    Final after-tax liquidation value
    Absolute return
    Total return percentage
    After-tax CAGR
    Max drawdown
    Brokerage paid
    Tax paid
    5-stock allocation table

Time-series chart
    All visible trials
    Lines coloured from least return to most return
    Winner highlighted
    Toggle: actual calendar date vs normalised progress
    Dropdown: colour by total return, CAGR, or excess CAGR
    Dropdown: winner metric

Results table
    Sortable completed trials
    Top N by selected metric
    Search/filter by ticker
    Filter by tax model
    Filter by start year
    Filter by minimum CAGR or maximum drawdown

Optional diagnostics
    Failed trial count
    Recent errors
    Distribution of CAGR
    Distribution of max drawdown
    Stock frequency among top trials
```

### 31.2 Suggested visual hierarchy

```text
Top row:
    Simulation status cards

Second row:
    Winning portfolio summary and allocation table

Third row:
    Main equity curve chart

Fourth row:
    Results table and filters
```

---

## 32. Dashboard Data Loading

Create `web/dashboard_data.py`.

### 32.1 Read run state

```python
import sqlite3
import pandas as pd


def read_run_state(db_path: str) -> dict:
    with sqlite3.connect(db_path, timeout=10) as conn:
        df = pd.read_sql_query("SELECT * FROM run_state WHERE id = 1", conn)

    if df.empty:
        return {
            "status": "not started",
            "completed_trials": 0,
            "failed_trials": 0,
            "elapsed_seconds": 0,
            "trials_per_minute": 0,
        }

    return df.iloc[0].to_dict()
```

### 32.2 Read best trial

```python
VALID_RANK_METRICS = {
    "after_tax_cagr": "DESC",
    "ending_after_tax_liquidation": "DESC",
    "absolute_return": "DESC",
    "total_return_pct": "DESC",
    "excess_cagr_vs_buy_hold": "DESC",
    "max_drawdown": "DESC",  # less negative is better
}


def read_best_trial(db_path: str, metric: str = "after_tax_cagr") -> pd.DataFrame:
    if metric not in VALID_RANK_METRICS:
        metric = "after_tax_cagr"

    direction = VALID_RANK_METRICS[metric]

    query = f"""
        SELECT *
        FROM trials
        WHERE status = 'completed'
          AND {metric} IS NOT NULL
        ORDER BY {metric} {direction}
        LIMIT 1
    """

    with sqlite3.connect(db_path, timeout=10) as conn:
        return pd.read_sql_query(query, conn)
```

### 32.3 Read trials for table

```python
def read_top_trials(
    db_path: str,
    metric: str = "after_tax_cagr",
    limit: int = 200,
    tax_model: str | None = None,
) -> pd.DataFrame:
    if metric not in VALID_RANK_METRICS:
        metric = "after_tax_cagr"

    direction = VALID_RANK_METRICS[metric]
    params = []

    where = "WHERE status = 'completed'"
    if tax_model and tax_model != "all":
        where += " AND tax_model = ?"
        params.append(tax_model)

    query = f"""
        SELECT *
        FROM trials
        {where}
        ORDER BY {metric} {direction}
        LIMIT ?
    """
    params.append(limit)

    with sqlite3.connect(db_path, timeout=10) as conn:
        return pd.read_sql_query(query, conn, params=params)
```

### 32.4 Read curves for chart

The chart should show all trials if the run is small. For large runs, use a display cap so the browser does not become unusable.

```python
def read_curve_trial_ids(
    db_path: str,
    max_curves: int = 5000,
    metric: str = "after_tax_cagr",
) -> list[int]:
    """
    Select trial ids to render.

    For small runs, render all completed trials.
    For larger runs, render:
        - top trials
        - bottom trials
        - a broad sample from the middle
    """
    with sqlite3.connect(db_path, timeout=10) as conn:
        trials = pd.read_sql_query(
            """
            SELECT trial_id, after_tax_cagr, total_return_pct
            FROM trials
            WHERE status = 'completed'
              AND after_tax_cagr IS NOT NULL
            """,
            conn,
        )

    if len(trials) <= max_curves:
        return trials["trial_id"].astype(int).tolist()

    trials = trials.sort_values(metric, ascending=True).reset_index(drop=True)

    n_top = max_curves // 5
    n_bottom = max_curves // 5
    n_middle = max_curves - n_top - n_bottom

    bottom = trials.head(n_bottom)
    top = trials.tail(n_top)
    middle = trials.iloc[n_bottom:-n_top]

    if len(middle) > n_middle:
        middle = middle.sample(n=n_middle, random_state=42)

    selected = pd.concat([bottom, middle, top], ignore_index=True)
    return selected["trial_id"].astype(int).tolist()
```

Note:

```text
All trial results remain in the database and tables.
The chart may render a representative subset once the run becomes very large.
For smaller runs, every experiment is visible.
```

### 32.5 Read equity curves

```python
def read_equity_curves(
    db_path: str,
    trial_ids: list[int],
) -> pd.DataFrame:
    if not trial_ids:
        return pd.DataFrame()

    placeholders = ",".join(["?"] * len(trial_ids))

    query = f"""
        SELECT
            e.trial_id,
            e.point_index,
            e.date,
            e.equity,
            e.drawdown,
            e.progress_pct,
            t.start_date,
            t.end_date,
            t.ticker_1,
            t.ticker_2,
            t.ticker_3,
            t.ticker_4,
            t.ticker_5,
            t.weight_1,
            t.weight_2,
            t.weight_3,
            t.weight_4,
            t.weight_5,
            t.ending_after_tax_liquidation,
            t.absolute_return,
            t.total_return_pct,
            t.after_tax_cagr,
            t.max_drawdown,
            t.excess_cagr_vs_buy_hold
        FROM trial_equity_points e
        JOIN trials t ON e.trial_id = t.trial_id
        WHERE e.trial_id IN ({placeholders})
        ORDER BY e.trial_id, e.point_index
    """

    with sqlite3.connect(db_path, timeout=10) as conn:
        df = pd.read_sql_query(query, conn, params=trial_ids)

    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df["start_date"] = pd.to_datetime(df["start_date"])
        df["end_date"] = pd.to_datetime(df["end_date"])

    return df
```

---

## 33. Time-Series Chart Design

### 33.1 What the chart should show

Each line represents one random portfolio experiment.

Line meaning:

```text
X-axis: date, or normalised progress through the trial
Y-axis: portfolio equity value
Line colour: final return, from worst to best
Line opacity: low for ordinary trials, high for winner
Winner: thicker highlighted line
```

### 33.2 Colour by least return to most return

Use a continuous colour scale.

Recommended default:

```text
Worst return = red/dark
Middle return = yellow/neutral
Best return = green/bright
```

Metrics that can drive colour:

```text
total_return_pct
absolute_return
after_tax_cagr
excess_cagr_vs_buy_hold
```

Because simulation length varies between 20 and 30 years, the most statistically fair colour metric is:

```text
after_tax_cagr
```

But because you specifically want absolute and percentage returns, the dashboard should allow a dropdown:

```text
Colour by:
    After-tax CAGR
    Total return %
    Absolute dollar return
    Excess CAGR vs buy-and-hold
```

### 33.3 Plotly figure builder

Create `web/dashboard_figures.py`:

```python
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import sample_colorscale


COLOUR_SCALES = {
    "return": "RdYlGn",
    "cagr": "RdYlGn",
    "excess": "RdYlGn",
}


def _normalise_series(s: pd.Series) -> pd.Series:
    s = s.astype(float)
    lo = s.min()
    hi = s.max()
    if pd.isna(lo) or pd.isna(hi) or hi == lo:
        return pd.Series([0.5] * len(s), index=s.index)
    return (s - lo) / (hi - lo)


def build_equity_curve_figure(
    curves: pd.DataFrame,
    best_trial_id: int | None,
    x_mode: str = "actual_date",
    colour_metric: str = "after_tax_cagr",
) -> go.Figure:
    """
    Build a chart of portfolio progress for many simulations.

    x_mode:
        'actual_date' uses real dates.
        'normalised' uses progress_pct from 0 to 1.

    colour_metric:
        after_tax_cagr
        total_return_pct
        absolute_return
        excess_cagr_vs_buy_hold
    """
    fig = go.Figure()

    if curves.empty:
        fig.update_layout(
            title="Portfolio simulation equity curves",
            xaxis_title="Date",
            yaxis_title="Portfolio value ($)",
        )
        return fig

    if colour_metric not in curves.columns:
        colour_metric = "after_tax_cagr"

    trial_metrics = (
        curves[["trial_id", colour_metric]]
        .drop_duplicates("trial_id")
        .set_index("trial_id")
    )
    trial_metrics["colour_rank"] = _normalise_series(trial_metrics[colour_metric])

    # Draw weaker/worse trials first and stronger/better trials last.
    ordered_trial_ids = (
        trial_metrics
        .sort_values("colour_rank")
        .index
        .tolist()
    )

    for trial_id in ordered_trial_ids:
        df = curves[curves["trial_id"] == trial_id]
        if df.empty:
            continue

        colour_rank = float(trial_metrics.loc[trial_id, "colour_rank"])
        colour = sample_colorscale("RdYlGn", [colour_rank])[0]

        is_best = best_trial_id is not None and int(trial_id) == int(best_trial_id)

        if x_mode == "normalised":
            x = df["progress_pct"] * 100
            x_title = "Progress through backtest (%)"
        else:
            x = df["date"]
            x_title = "Calendar date"

        first = df.iloc[0]
        tickers = [
            first["ticker_1"],
            first["ticker_2"],
            first["ticker_3"],
            first["ticker_4"],
            first["ticker_5"],
        ]
        weights = [
            first["weight_1"],
            first["weight_2"],
            first["weight_3"],
            first["weight_4"],
            first["weight_5"],
        ]
        allocation_text = ", ".join(
            f"{ticker} {weight:.0%}"
            for ticker, weight in zip(tickers, weights)
        )

        hover = (
            f"Trial {trial_id}<br>"
            f"Start: {first['start_date'].date()}<br>"
            f"End: {first['end_date'].date()}<br>"
            f"Allocation: {allocation_text}<br>"
            f"Final value: ${first['ending_after_tax_liquidation']:,.0f}<br>"
            f"Absolute return: ${first['absolute_return']:,.0f}<br>"
            f"Total return: {first['total_return_pct']:.1%}<br>"
            f"After-tax CAGR: {first['after_tax_cagr']:.2%}<br>"
            f"Max drawdown: {first['max_drawdown']:.1%}"
        )

        fig.add_trace(
            go.Scattergl(
                x=x,
                y=df["equity"],
                mode="lines",
                line={
                    "color": colour,
                    "width": 4 if is_best else 1,
                },
                opacity=1.0 if is_best else 0.20,
                name=f"Trial {trial_id}" + (" winner" if is_best else ""),
                hovertemplate=hover + "<br>Equity: $%{y:,.0f}<extra></extra>",
                showlegend=is_best,
            )
        )

    fig.update_layout(
        title="Portfolio simulation equity curves",
        xaxis_title=x_title,
        yaxis_title="Portfolio value ($)",
        hovermode="closest",
        template="plotly_white",
        margin={"l": 50, "r": 20, "t": 60, "b": 50},
    )

    return fig
```

### 33.4 Important browser limit

Plotly can slow down if you draw too many traces.

Recommended default:

```python
MAX_CURVES_RENDERED_IN_BROWSER = 5000
```

For larger simulations, keep all trials in SQLite but display:

```text
top performers
bottom performers
a random sample of the middle
```

This still shows the full spread from worst to best without freezing the browser.

If you truly want to render 50,000 to 100,000 equity curves at once, use a rasterised charting approach such as Datashader in a later version.

---

## 34. Winning Portfolio Panel

### 34.1 Winner definition

Because backtest lengths vary, default to:

```text
winner = highest after_tax_cagr
```

But display these values:

```text
Initial capital
Ending after-tax liquidation value
Absolute return in dollars
Total return percentage
After-tax CAGR
Max drawdown
Tax paid
Brokerage paid
Number of trades
Start date
End date
Years tested
```

### 34.2 Allocation table

Display the winning portfolio allocation as:

```text
Ticker | Weight | Starting sleeve value
```

Example:

```text
BHP | 25% | $2,500
CBA | 25% | $2,500
CSL | 20% | $2,000
WES | 15% | $1,500
MQG | 15% | $1,500
```

### 34.3 Helper to transform winner row

```python
def winner_allocation_table(winner: pd.Series) -> pd.DataFrame:
    rows = []
    initial_capital = float(winner["initial_capital"])

    for i in range(1, 6):
        ticker = winner[f"ticker_{i}"]
        weight = float(winner[f"weight_{i}"])
        rows.append({
            "Ticker": ticker,
            "Weight": f"{weight:.0%}",
            "Starting sleeve": f"${initial_capital * weight:,.0f}",
        })

    return pd.DataFrame(rows)
```

---

## 35. Dash App Implementation

Create `web/dashboard_app.py`.

### 35.1 Install requirements

Add to `requirements.txt`:

```text
dash
plotly
pandas
numpy
```

Optional:

```text
pyarrow
```

### 35.2 Full Dash skeleton

```python
import argparse

import dash
from dash import Dash, Input, Output, State, dcc, html, dash_table
import pandas as pd

from web.dashboard_data import (
    read_run_state,
    read_best_trial,
    read_top_trials,
    read_curve_trial_ids,
    read_equity_curves,
)
from web.dashboard_figures import build_equity_curve_figure


DEFAULT_DB_PATH = "outputs/live/live_results.sqlite"


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=DEFAULT_DB_PATH)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8050)
    return parser.parse_args()


def metric_options():
    return [
        {"label": "After-tax CAGR", "value": "after_tax_cagr"},
        {"label": "Final after-tax value", "value": "ending_after_tax_liquidation"},
        {"label": "Absolute return", "value": "absolute_return"},
        {"label": "Total return %", "value": "total_return_pct"},
        {"label": "Excess CAGR vs buy-and-hold", "value": "excess_cagr_vs_buy_hold"},
        {"label": "Max drawdown", "value": "max_drawdown"},
    ]


def make_card(title: str, value: str):
    return html.Div(
        className="metric-card",
        children=[
            html.Div(title, className="metric-title"),
            html.Div(value, className="metric-value"),
        ],
    )


def build_layout(db_path: str):
    return html.Div(
        className="page",
        children=[
            dcc.Store(id="db-path", data=db_path),
            dcc.Interval(id="refresh-interval", interval=3000, n_intervals=0),

            html.Div(
                className="header",
                children=[
                    html.H1("ASX 200-Day Moving Average Random Backtest"),
                    html.P(
                        "Live results dashboard. Strategy rule is fixed: "
                        "buy after 5 closes above the 200-day moving average, "
                        "sell after 5 closes below."
                    ),
                ],
            ),

            html.Div(id="status-cards", className="card-grid"),

            html.Div(
                className="controls",
                children=[
                    html.Div([
                        html.Label("Winner metric"),
                        dcc.Dropdown(
                            id="winner-metric",
                            options=metric_options(),
                            value="after_tax_cagr",
                            clearable=False,
                        ),
                    ], className="control"),

                    html.Div([
                        html.Label("Chart colour metric"),
                        dcc.Dropdown(
                            id="colour-metric",
                            options=metric_options(),
                            value="after_tax_cagr",
                            clearable=False,
                        ),
                    ], className="control"),

                    html.Div([
                        html.Label("X-axis"),
                        dcc.RadioItems(
                            id="x-mode",
                            options=[
                                {"label": "Actual dates", "value": "actual_date"},
                                {"label": "Normalised progress", "value": "normalised"},
                            ],
                            value="actual_date",
                            inline=True,
                        ),
                    ], className="control"),

                    html.Div([
                        html.Label("Max curves drawn"),
                        dcc.Input(
                            id="max-curves",
                            type="number",
                            min=100,
                            max=20000,
                            step=100,
                            value=5000,
                        ),
                    ], className="control"),
                ],
            ),

            html.Div(
                className="winner-section",
                children=[
                    html.H2("Winning portfolio so far"),
                    html.Div(id="winner-summary"),
                    html.Div(id="winner-allocation"),
                ],
            ),

            html.Div(
                className="chart-section",
                children=[
                    dcc.Loading(
                        dcc.Graph(
                            id="equity-curve-chart",
                            config={"displayModeBar": True},
                            style={"height": "760px"},
                        )
                    )
                ],
            ),

            html.Div(
                className="table-section",
                children=[
                    html.H2("Top completed trials"),
                    dash_table.DataTable(
                        id="top-trials-table",
                        page_size=25,
                        sort_action="native",
                        filter_action="native",
                        style_table={"overflowX": "auto"},
                        style_cell={
                            "fontFamily": "Arial",
                            "fontSize": 13,
                            "padding": "6px",
                            "textAlign": "left",
                        },
                    ),
                ],
            ),
        ],
    )


def format_money(x):
    if pd.isna(x):
        return "—"
    return f"${x:,.0f}"


def format_pct(x):
    if pd.isna(x):
        return "—"
    return f"{x:.2%}"


def register_callbacks(app: Dash):
    @app.callback(
        Output("status-cards", "children"),
        Input("refresh-interval", "n_intervals"),
        State("db-path", "data"),
    )
    def update_status_cards(n, db_path):
        state = read_run_state(db_path)
        elapsed = float(state.get("elapsed_seconds") or 0)
        elapsed_min = elapsed / 60

        return [
            make_card("Status", str(state.get("status", "unknown"))),
            make_card("Completed trials", f"{int(state.get('completed_trials') or 0):,}"),
            make_card("Failed trials", f"{int(state.get('failed_trials') or 0):,}"),
            make_card("Elapsed", f"{elapsed_min:,.1f} min"),
            make_card("Trials/min", f"{float(state.get('trials_per_minute') or 0):,.1f}"),
        ]

    @app.callback(
        Output("winner-summary", "children"),
        Output("winner-allocation", "children"),
        Input("refresh-interval", "n_intervals"),
        Input("winner-metric", "value"),
        State("db-path", "data"),
    )
    def update_winner(n, winner_metric, db_path):
        winner_df = read_best_trial(db_path, metric=winner_metric)

        if winner_df.empty:
            return html.Div("No completed trials yet."), html.Div()

        w = winner_df.iloc[0]

        summary = html.Div(
            className="winner-grid",
            children=[
                make_card("Trial", str(int(w["trial_id"]))),
                make_card("Start", str(w["start_date"])),
                make_card("End", str(w["end_date"])),
                make_card("Years tested", f"{float(w['years_tested']):.1f}"),
                make_card("Tax model", str(w["tax_model"])),
                make_card("Initial capital", format_money(w["initial_capital"])),
                make_card("Final after-tax value", format_money(w["ending_after_tax_liquidation"])),
                make_card("Absolute return", format_money(w["absolute_return"])),
                make_card("Total return", format_pct(w["total_return_pct"])),
                make_card("After-tax CAGR", format_pct(w["after_tax_cagr"])),
                make_card("Max drawdown", format_pct(w["max_drawdown"])),
                make_card("Brokerage", format_money(w["brokerage_paid"])),
                make_card("Tax paid", format_money(w["tax_paid"])),
                make_card("Trades", f"{int(w['number_of_trades'] or 0):,}"),
            ],
        )

        allocation_rows = []
        for i in range(1, 6):
            ticker = w[f"ticker_{i}"]
            weight = float(w[f"weight_{i}"])
            allocation_rows.append({
                "Ticker": ticker,
                "Weight": f"{weight:.0%}",
                "Starting sleeve": format_money(float(w["initial_capital"]) * weight),
            })

        allocation = dash_table.DataTable(
            columns=[
                {"name": "Ticker", "id": "Ticker"},
                {"name": "Weight", "id": "Weight"},
                {"name": "Starting sleeve", "id": "Starting sleeve"},
            ],
            data=allocation_rows,
            style_cell={
                "fontFamily": "Arial",
                "fontSize": 14,
                "padding": "6px",
            },
            style_header={"fontWeight": "bold"},
        )

        return summary, allocation

    @app.callback(
        Output("equity-curve-chart", "figure"),
        Input("refresh-interval", "n_intervals"),
        Input("winner-metric", "value"),
        Input("colour-metric", "value"),
        Input("x-mode", "value"),
        Input("max-curves", "value"),
        State("db-path", "data"),
    )
    def update_equity_chart(n, winner_metric, colour_metric, x_mode, max_curves, db_path):
        winner_df = read_best_trial(db_path, metric=winner_metric)
        best_trial_id = None
        if not winner_df.empty:
            best_trial_id = int(winner_df.iloc[0]["trial_id"])

        trial_ids = read_curve_trial_ids(
            db_path,
            max_curves=int(max_curves or 5000),
            metric=colour_metric if colour_metric != "max_drawdown" else "after_tax_cagr",
        )
        curves = read_equity_curves(db_path, trial_ids)

        return build_equity_curve_figure(
            curves=curves,
            best_trial_id=best_trial_id,
            x_mode=x_mode,
            colour_metric=colour_metric,
        )

    @app.callback(
        Output("top-trials-table", "data"),
        Output("top-trials-table", "columns"),
        Input("refresh-interval", "n_intervals"),
        Input("winner-metric", "value"),
        State("db-path", "data"),
    )
    def update_top_trials_table(n, winner_metric, db_path):
        df = read_top_trials(db_path, metric=winner_metric, limit=500)

        if df.empty:
            return [], []

        display_cols = [
            "trial_id",
            "start_date",
            "end_date",
            "years_tested",
            "tax_model",
            "ticker_1",
            "weight_1",
            "ticker_2",
            "weight_2",
            "ticker_3",
            "weight_3",
            "ticker_4",
            "weight_4",
            "ticker_5",
            "weight_5",
            "ending_after_tax_liquidation",
            "absolute_return",
            "total_return_pct",
            "after_tax_cagr",
            "max_drawdown",
            "number_of_trades",
            "brokerage_paid",
            "tax_paid",
            "excess_cagr_vs_buy_hold",
        ]

        df = df[display_cols].copy()

        for c in ["weight_1", "weight_2", "weight_3", "weight_4", "weight_5", "total_return_pct", "after_tax_cagr", "max_drawdown", "excess_cagr_vs_buy_hold"]:
            df[c] = df[c].map(lambda x: None if pd.isna(x) else round(float(x), 4))

        for c in ["ending_after_tax_liquidation", "absolute_return", "brokerage_paid", "tax_paid"]:
            df[c] = df[c].map(lambda x: None if pd.isna(x) else round(float(x), 2))

        columns = [{"name": c, "id": c} for c in df.columns]
        return df.to_dict("records"), columns


def main():
    args = parse_args()
    app = dash.Dash(__name__)
    app.title = "ASX Backtest Dashboard"
    app.layout = build_layout(args.db)
    register_callbacks(app)
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
```

---

## 36. Dashboard CSS

Create `web/assets/custom.css`.

Dash automatically serves files in the `assets` folder.

```css
body {
    margin: 0;
    font-family: Arial, Helvetica, sans-serif;
    background: #f6f7f9;
    color: #202124;
}

.page {
    padding: 24px;
}

.header {
    margin-bottom: 18px;
}

.header h1 {
    margin: 0 0 8px 0;
    font-size: 30px;
}

.header p {
    margin: 0;
    color: #5f6368;
}

.card-grid,
.winner-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 12px;
    margin-bottom: 20px;
}

.metric-card {
    background: white;
    border-radius: 12px;
    padding: 14px 16px;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}

.metric-title {
    font-size: 12px;
    color: #5f6368;
    margin-bottom: 6px;
}

.metric-value {
    font-size: 20px;
    font-weight: 700;
}

.controls {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
    gap: 14px;
    background: white;
    border-radius: 12px;
    padding: 14px;
    margin-bottom: 20px;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}

.control label {
    display: block;
    font-size: 13px;
    font-weight: 700;
    margin-bottom: 6px;
}

.winner-section,
.chart-section,
.table-section {
    background: white;
    border-radius: 12px;
    padding: 18px;
    margin-bottom: 20px;
    box-shadow: 0 1px 4px rgba(0, 0, 0, 0.08);
}

.winner-section h2,
.table-section h2 {
    margin-top: 0;
}
```

---

## 37. Live UI Behaviour

### 37.1 Refresh interval

Use:

```python
interval=3000
```

This refreshes every 3 seconds.

For slower machines, use:

```python
interval=5000
```

### 37.2 What updates live

Every refresh should update:

```text
status cards
winner panel
equity curve chart
top trials table
```

### 37.3 What the simulation writes live

After each trial, or after a small batch of trials, the simulation writes:

```text
trial summary row
sampled equity curve
trades, optional
run state
```

For smooth UI updates, commit every:

```text
1 to 10 trials
```

For maximum raw simulation speed, commit every:

```text
50 to 100 trials
```

---

## 38. Handling Many Experiments in the Time-Series Chart

### 38.1 Small runs

For up to around 1,000 to 5,000 trials:

```text
Draw every trial as a line.
Colour each line by final return or CAGR.
Highlight the winner.
```

### 38.2 Medium runs

For 5,000 to 20,000 trials:

```text
Use downsampled curves.
Use Scattergl.
Set opacity around 0.15 to 0.25.
Draw the winner last with a thicker line.
Consider rendering only the best, worst and representative middle trials.
```

### 38.3 Large runs

For 20,000+ trials:

The browser may become the bottleneck, not Python.

Use one of these options:

```text
Option A:
    Keep all results in SQLite.
    Render top, bottom and sampled middle curves.

Option B:
    Add a dropdown: 'Show all if possible' vs 'Sampled display'.

Option C:
    Add Datashader later for rasterised rendering of all curves.
```

### 38.4 Important interpretation

Even if the chart renders a representative subset for performance, the winning portfolio and ranking table must always be based on **all completed trials**, not only the visible chart subset.

---

## 39. Return Colour Mapping

### 39.1 Basic colour logic

For each completed trial:

```python
colour_rank = (trial_return - min_return) / (max_return - min_return)
```

Then:

```text
0.00 = worst return colour
0.50 = middle return colour
1.00 = best return colour
```

### 39.2 Recommended metrics

Use this default colour metric:

```text
after_tax_cagr
```

But allow:

```text
total_return_pct
absolute_return
excess_cagr_vs_buy_hold
```

### 39.3 Why CAGR should be default

Your trials vary from 20 to 30 years.

A 30-year trial has more compounding time than a 20-year trial, so final dollar value and total return percentage can favour longer trials.

CAGR makes trials more comparable.

Still display all of these in the winner panel:

```text
absolute return dollars
total return percentage
CAGR
```

---

## 40. Result Table Formatting

### 40.1 Top trials table

Columns to show:

```text
trial_id
start_date
end_date
years_tested
tax_model
ticker_1, weight_1
ticker_2, weight_2
ticker_3, weight_3
ticker_4, weight_4
ticker_5, weight_5
ending_after_tax_liquidation
absolute_return
total_return_pct
after_tax_cagr
max_drawdown
number_of_trades
brokerage_paid
tax_paid
excess_cagr_vs_buy_hold
```

### 40.2 Formatting recommendations

```text
Money:         $12,345
Percentages:   12.34%
Weights:       25%
Drawdown:     -35.20%
Dates:         YYYY-MM-DD
```

### 40.3 Filters to add later

Useful filters:

```text
Tax model
Start year range
Minimum CAGR
Maximum drawdown
Ticker contains
Minimum excess CAGR vs buy-and-hold
Maximum number of trades
```

---

## 41. Optional Additional Dashboard Charts

Add these after the first dashboard works.

### 41.1 Distribution of returns

Histogram:

```text
X-axis: after-tax CAGR
Y-axis: number of trials
```

### 41.2 Return vs drawdown scatter

Scatter plot:

```text
X-axis: max drawdown
Y-axis: after-tax CAGR
Colour: total return percentage
Hover: tickers and weights
```

This helps identify portfolios that are strong but not absurdly risky.

### 41.3 Stock frequency among top trials

Bar chart:

```text
Ticker frequency among top 100 / 500 / 1000 trials
```

This is useful because the single best trial may be luck, but repeated appearances in top trials are more informative.

### 41.4 Weight frequency among top trials

For each ticker that appears often:

```text
average weight in top trials
median weight in top trials
common weight range
```

---

## 42. Full Detailed Curves for Winning Trials

### 42.1 Store sampled curves for all trials

Use `trial_equity_points` for all trials.

### 42.2 Store full daily curves for top trials

When a new best trial appears, save its full daily curve to Parquet:

```text
outputs/equity_curves/full_daily_top_trials/trial_000123.parquet
```

Function:

```python
def save_full_curve_if_top_trial(
    daily_equity: pd.DataFrame,
    trial_id: int,
    output_dir: str = "outputs/equity_curves/full_daily_top_trials",
):
    from pathlib import Path

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    daily_equity.to_parquet(out / f"trial_{trial_id:06d}.parquet", index=False)
```

### 42.3 Optional detailed page later

Later, add a dashboard tab:

```text
Selected trial detail
```

It should show:

```text
full daily equity curve
trade list
drawdown chart
stock sleeve values over time
tax events
brokerage events
```

---

## 43. Simulation + Dashboard Startup Checklist

### 43.1 Install packages

```bash
pip install dash plotly pandas numpy pyarrow
```

### 43.2 Initialise live database

```python
from src.live_store import connect_live_db, initialise_live_db

conn = connect_live_db("outputs/live/live_results.sqlite")
initialise_live_db(conn)
conn.close()
```

### 43.3 Start simulation

```bash
python run_random_search.py \
  --db outputs/live/live_results.sqlite \
  --max-trials 100000 \
  --max-runtime-seconds 3600 \
  --dashboard-equity-points 150
```

### 43.4 Start dashboard

```bash
python web/dashboard_app.py \
  --db outputs/live/live_results.sqlite \
  --port 8050
```

### 43.5 Open browser

```text
http://127.0.0.1:8050
```

---

## 44. Validation Checks for the Dashboard

### 44.1 Check winner calculation

The winner shown in the dashboard should match this SQL query:

```sql
SELECT trial_id, after_tax_cagr
FROM trials
WHERE status = 'completed'
ORDER BY after_tax_cagr DESC
LIMIT 1;
```

### 44.2 Check absolute return

```text
absolute_return = ending_after_tax_liquidation - initial_capital
```

### 44.3 Check total return percentage

```text
total_return_pct = ending_after_tax_liquidation / initial_capital - 1
```

### 44.4 Check chart line starts and ends

For every plotted trial:

```text
first plotted date should equal or be close to trial start_date
last plotted date should equal trial end_date
first equity should be close to $10,000
last equity should be close to ending_mark_to_market or final after-tax value, depending on curve definition
```

Recommended curve definition:

```text
Daily equity curve should represent current mark-to-market portfolio equity after paid tax and unpaid tax liability.
The final displayed point may differ slightly from after-tax liquidation value if open positions have unrealised tax.
```

For the final winner card, use:

```text
ending_after_tax_liquidation
```

for final ranking.

### 44.5 Check colour direction

Confirm visually and numerically:

```text
lowest return trial gets low-end colour
highest return trial gets high-end colour
winner is highlighted and should also appear in the high-end colour range
```

---

## 45. Testing the Live Store

Create `tests/test_live_store.py`.

```python
import pandas as pd

from src.live_store import (
    connect_live_db,
    initialise_live_db,
    insert_trial_result,
)
from src.dashboard_sampling import downsample_equity_curve_for_dashboard


def test_insert_trial_result(tmp_path):
    db_path = tmp_path / "test_live.sqlite"
    conn = connect_live_db(db_path)
    initialise_live_db(conn)

    daily = pd.DataFrame({
        "date": pd.date_range("2000-01-01", periods=300, freq="B"),
        "equity": [10_000 + i for i in range(300)],
    })
    curve = downsample_equity_curve_for_dashboard(daily, max_points=50)

    summary = {
        "trial_id": 1,
        "seed": 123,
        "status": "completed",
        "error": None,
        "start_date": "2000-01-01",
        "end_date": "2026-05-21",
        "years_tested": 26.4,
        "initial_capital": 10_000,
        "salary_assumption": 100_000,
        "tax_model": "proposed_indexation_cgt",
        "ticker_1": "BHP",
        "ticker_2": "CBA",
        "ticker_3": "CSL",
        "ticker_4": "WES",
        "ticker_5": "MQG",
        "weight_1": 0.20,
        "weight_2": 0.20,
        "weight_3": 0.20,
        "weight_4": 0.20,
        "weight_5": 0.20,
        "ending_mark_to_market": 20_000,
        "ending_after_tax_liquidation": 19_000,
        "absolute_return": 9_000,
        "total_return_pct": 0.90,
        "after_tax_cagr": 0.025,
        "max_drawdown": -0.25,
        "number_of_trades": 10,
        "buy_count": 5,
        "sell_count": 5,
        "brokerage_paid": 100,
        "tax_paid": 900,
        "unpaid_tax_liability": 0,
        "average_cash_pct": 0.25,
        "average_market_exposure": 0.75,
        "buy_hold_ending_after_tax_liquidation": 18_000,
        "buy_hold_after_tax_cagr": 0.022,
        "excess_cagr_vs_buy_hold": 0.003,
    }

    insert_trial_result(conn, summary, curve)

    row_count = conn.execute("SELECT COUNT(*) FROM trials").fetchone()[0]
    curve_count = conn.execute("SELECT COUNT(*) FROM trial_equity_points").fetchone()[0]

    assert row_count == 1
    assert curve_count <= 50
```

---

## 46. Recommended MVP Build Order

Build this in stages.

### Stage 1: Live database only

```text
Create SQLite schema.
Make simulation write one trial row after each backtest.
Check rows appear in DB Browser for SQLite.
```

### Stage 2: Basic dashboard

```text
Show completed trial count.
Show top trial table.
Refresh every 3 seconds.
```

### Stage 3: Winning portfolio panel

```text
Show winner stocks.
Show weights.
Show absolute return.
Show percentage return.
Show CAGR and drawdown.
```

### Stage 4: Equity curve chart

```text
Save downsampled equity curves.
Draw all/sampled trials.
Colour by after-tax CAGR or total return percentage.
Highlight winner.
```

### Stage 5: Performance safeguards

```text
Limit max curves displayed.
Use top/bottom/middle sampling for chart.
Keep ranking based on all completed trials.
```

### Stage 6: Extra analytics

```text
Add return histogram.
Add return vs drawdown scatter.
Add stock frequency among top trials.
Add detailed selected-trial page.
```

---

## 47. Important Design Decisions to Lock In

### 47.1 Ranking metric

Default ranking should be:

```text
after_tax_cagr
```

Reason:

```text
Trial lengths vary from 20 to 30 years.
CAGR is more comparable than final dollar value.
```

But the dashboard must still show:

```text
absolute dollar return
total percentage return
```

### 47.2 Chart colour metric

Default colour metric should be:

```text
after_tax_cagr
```

Optional dropdown:

```text
total_return_pct
absolute_return
excess_cagr_vs_buy_hold
```

### 47.3 Equity curve displayed in chart

Use:

```text
mark-to-market portfolio equity during the backtest
```

Use the winner panel for:

```text
ending_after_tax_liquidation
```

This avoids forcing every plotted daily point to estimate a hypothetical liquidation tax every day, which would be slower.

### 47.4 Strategy rule

Do not put moving-average settings in the UI.

The rule is fixed:

```text
200-day moving average
5 consecutive closes above to buy
5 consecutive closes below to sell
```

### 47.5 Randomised variables

The simulation may randomise:

```text
start date between 20 and 30 years before end date
5 stocks
fixed allocation percentages
tax scenario if you choose to run mixed tax scenarios
```

But it should not randomise:

```text
moving average length
confirmation period
strategy rule
```

---

## 48. Final Dashboard Definition

The dashboard is successful when you can watch the simulation run and see:

```text
how many random experiments have completed
which portfolio is winning so far
the winning 5 stocks
the winning allocation weights
the winning absolute dollar return
the winning total return percentage
the winning CAGR
all or many experiment equity curves over time
curves coloured from least return to most return
the winner highlighted on the chart
```

The dashboard should remain a monitoring and analysis layer only.

It should not change the backtest logic.

