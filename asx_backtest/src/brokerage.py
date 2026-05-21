def commsec_brokerage_cdia(trade_value: float) -> float:
    """
    CommSec Australian shares online brokerage assumption:
    online/app trade, CHESS Participant Sponsored with CommSec,
    settlement through CDIA or CommSec Margin Loan.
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
