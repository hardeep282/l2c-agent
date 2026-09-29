"""ADR-011: below-floor requests from valuable clients go to the Director; others are blocked.

Either way the system itself never offers a price below the floor.
"""
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from core.pricing.engine import Band, CostInputs, Terms, build_price_card
from core.pricing.guardrail import (AccountContext, Line, NegotiationState, Policy, Verdict,
                                    check_price_band, strategic_reasons)

CARD = build_price_card(CostInputs(D("420"), D("85"), D("15"), D("22")),
                        Terms(credit_days=45, risk_rate=D("0.015")), Band())
POLICY = Policy()
BELOW_FLOOR = [Line(CARD, 10, D("700"))]  # floor is 706


def test_new_buyer_below_floor_is_blocked():
    d = check_price_band(BELOW_FLOOR, NegotiationState(), POLICY, AccountContext())
    assert d.verdict is Verdict.BLOCK


def test_key_account_below_floor_goes_to_director():
    d = check_price_band(BELOW_FLOOR, NegotiationState(), POLICY, AccountContext(is_key_account=True))
    assert d.verdict is Verdict.ESCALATE and d.flags == ("key_account",)


def test_repeat_high_value_buyer_below_floor_goes_to_director_with_reasons():
    account = AccountContext(is_repeat=True, orders_last_12m=6, value_last_12m=D("1800000"))
    d = check_price_band(BELOW_FLOOR, NegotiationState(), POLICY, account)
    assert d.verdict is Verdict.ESCALATE
    assert d.flags == ("repeat_buyer", "high_value_account")


def test_occasional_repeat_buyer_is_not_strategic():
    account = AccountContext(is_repeat=True, orders_last_12m=1, value_last_12m=D("90000"))
    assert strategic_reasons(BELOW_FLOOR, account, POLICY) == ()


def test_bulk_order_below_floor_goes_to_director_even_for_new_buyer():
    bulk = [Line(CARD, 800, D("700"))]
    d = check_price_band(bulk, NegotiationState(), POLICY)
    assert d.verdict is Verdict.ESCALATE and d.flags == ("bulk_order",)


def test_strategic_account_at_or_above_floor_follows_normal_rules():
    account = AccountContext(is_key_account=True)
    assert check_price_band([Line(CARD, 10, D("887"))], NegotiationState(), POLICY, account).verdict is Verdict.ALLOW


@settings(max_examples=2_000, deadline=None)
@given(price=st.integers(1, 705), qty=st.integers(1, 5000),
       key=st.booleans(), repeat=st.booleans(), orders=st.integers(0, 50),
       value=st.integers(0, 5_000_000))
def test_below_floor_never_passes_whoever_the_buyer_is(price, qty, key, repeat, orders, value):
    account = AccountContext(is_repeat=repeat, is_key_account=key, orders_last_12m=orders, value_last_12m=D(value))
    d = check_price_band([Line(CARD, qty, D(price))], NegotiationState(gets_this_step=3), POLICY, account)
    assert d.verdict in (Verdict.BLOCK, Verdict.ESCALATE)
