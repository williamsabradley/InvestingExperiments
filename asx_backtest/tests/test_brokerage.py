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
