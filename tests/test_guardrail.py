"""Rule-by-rule tests for check_price_band, using the prompt's worked example.

Worked example per unit: floor 706, target 796, anchor 887 (Rs).
"""
from decimal import Decimal as D

import pytest

from core.pricing.engine import Band, CostInputs, Terms, build_price_card
from core.pricing.guardrail import Line, NegotiationState, Policy, Verdict, check_price_band

CARD = build_price_card(CostInputs(D("420"), D("85"), D("15"), D("22")),
                        Terms(credit_days=45, risk_rate=D("0.015")), Band())
POLICY = Policy()


def offer(price, qty=10, card=CARD):
    return [Line(card=card, qty=qty, offer=D(price))]


def test_opening_at_anchor_is_allowed():
    assert check_price_band(offer(887), NegotiationState(), POLICY).verdict is Verdict.ALLOW


def test_below_floor_is_blocked():
    d = check_price_band(offer(705), NegotiationState(gets_this_step=5), POLICY)
    assert d.verdict is Verdict.BLOCK


def test_concession_without_a_get_holds_the_price():
    d = check_price_band(offer(850), NegotiationState(previous_offer_value=D("8870")), POLICY)
    assert d.verdict is Verdict.COUNTER and d.counter_value == D("8870")


def test_concession_with_a_get_is_allowed():
    state = NegotiationState(previous_offer_value=D("8870"), gets_this_step=1)
    assert check_price_band(offer(850), state, POLICY).verdict is Verdict.ALLOW


def test_steps_must_shrink():
    state = NegotiationState(previous_offer_value=D("8500"), last_step=D("300"), steps_taken=1, gets_this_step=1)
    d = check_price_band(offer(810), state, POLICY)  # step 400 >= last step 300
    assert d.verdict is Verdict.COUNTER and d.counter_value == D("8201")


def test_fourth_step_escalates():
    state = NegotiationState(previous_offer_value=D("8100"), last_step=D("100"), steps_taken=3, gets_this_step=1)
    assert check_price_band(offer(805), state, POLICY).verdict is Verdict.ESCALATE


def test_below_target_needs_two_gets():
    one = check_price_band(offer(790), NegotiationState(gets_this_step=1), POLICY)
    assert one.verdict is Verdict.COUNTER and one.counter_value == D("7960")
    two = check_price_band(offer(790), NegotiationState(gets_this_step=2), POLICY)
    assert two.verdict is Verdict.ALLOW_FLAG and "below_target" in two.flags


def test_concession_budget_escalates():
    tight = Policy(max_total_concession=D("0.05"))
    assert check_price_band(offer(800), NegotiationState(gets_this_step=2), tight).verdict is Verdict.ESCALATE


def test_expired_quote_escalates():
    assert check_price_band(offer(887), NegotiationState(quote_expired=True), POLICY).verdict is Verdict.ESCALATE


def test_holding_or_raising_price_is_allowed():
    state = NegotiationState(previous_offer_value=D("8500"))
    assert check_price_band(offer(850), state, POLICY).verdict is Verdict.ALLOW
    assert check_price_band(offer(900), NegotiationState(), POLICY).verdict is Verdict.ALLOW


def test_cross_subsidy_only_when_allowed_and_deal_margin_holds():
    cheap = build_price_card(CostInputs(D("100"), D("20"), D("5"), D("5")), Terms(0, D("0")), Band())
    lines = [Line(CARD, 10, D("887")), Line(cheap, 10, D(str(cheap.floor_price - 1)))]
    assert check_price_band(lines, NegotiationState(), POLICY).verdict is Verdict.BLOCK
    allowed = Policy(cross_subsidy_allowed=True)
    d = check_price_band(lines, NegotiationState(), allowed)
    assert d.verdict is Verdict.ALLOW_FLAG and "cross_subsidy" in d.flags
    thin = [Line(CARD, 1, D("706")), Line(cheap, 100, D("100"))]
    assert check_price_band(thin, NegotiationState(), allowed).verdict is Verdict.BLOCK


@pytest.mark.parametrize("lines", [[], [Line(CARD, 0, D("887"))], [Line(CARD, 1, D("0"))]])
def test_invalid_requests_are_rejected(lines):
    with pytest.raises(ValueError):
        check_price_band(lines, NegotiationState(), POLICY)
