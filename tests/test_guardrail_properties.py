"""Property-based tests (prompt Section 9): 10,000 random offers never pass below floor.

Hypothesis generates random costs, terms, policies, quantities, negotiation states
and offers, then checks rules that must hold for every single one of them.
"""
from decimal import Decimal as D

from hypothesis import event, given, settings
from hypothesis import strategies as st

from core.pricing.engine import Band, CostInputs, Terms, build_price_card
from core.pricing.guardrail import Line, NegotiationState, Policy, Verdict, check_price_band

PASSED = {Verdict.ALLOW, Verdict.ALLOW_FLAG}
money = st.decimals(min_value=0, max_value=2000, places=2, allow_nan=False, allow_infinity=False)


@st.composite
def price_cards(draw):
    cost = CostInputs(material=draw(money), conversion=draw(money), packaging=draw(money), freight=draw(money))
    terms = Terms(credit_days=draw(st.sampled_from([0, 15, 30, 45])),
                  risk_rate=draw(st.sampled_from([D("0"), D("0.005"), D("0.01"), D("0.015")])))
    band = Band(director_floor=draw(st.sampled_from([D("0"), D("500"), D("1500")])),
                tier_discount=draw(st.sampled_from([D("0"), D("0.03"), D("0.06")])))
    card = build_price_card(cost, terms, band)
    if card.floor_price <= 0:  # zero-cost product: nothing to protect
        card = build_price_card(CostInputs(D("1"), D("0"), D("0"), D("0")), terms, band)
    return card


@st.composite
def deals(draw, max_lines=3):
    lines = []
    for _ in range(draw(st.integers(1, max_lines))):
        card = draw(price_cards())
        top = int(card.anchor_price * 2) + 1
        lines.append(Line(card=card, qty=draw(st.integers(1, 5000)), offer=D(draw(st.integers(1, top)))))
    state = NegotiationState(
        previous_offer_value=draw(st.one_of(st.none(), st.decimals(min_value=1, max_value=10**8, places=0))),
        last_step=draw(st.one_of(st.none(), st.decimals(min_value=1, max_value=10**6, places=0))),
        steps_taken=draw(st.integers(0, 5)),
        gets_this_step=draw(st.integers(0, 3)),
    )
    return lines, state


@settings(max_examples=10_000, deadline=None)
@given(deals())
def test_no_offer_below_any_line_floor_ever_passes(deal):
    lines, state = deal
    decision = check_price_band(lines, state, Policy())
    below = any(ln.offer < ln.card.floor_price for ln in lines)
    event(f"{decision.verdict.value}{' (offer below floor)' if below else ''}")
    if decision.verdict in PASSED:
        assert all(ln.offer >= ln.card.floor_price >= ln.card.floor for ln in lines)


@settings(max_examples=2_000, deadline=None)
@given(deals())
def test_cross_subsidy_never_passes_below_deal_floor_margin(deal):
    lines, state = deal
    policy = Policy(cross_subsidy_allowed=True)
    decision = check_price_band(lines, state, policy)
    if decision.verdict in PASSED:
        value = sum(ln.offer * ln.qty for ln in lines)
        cost = sum(ln.card.cost_to_serve * ln.qty for ln in lines)
        assert (value - cost) / value >= policy.deal_floor_margin


@settings(max_examples=2_000, deadline=None)
@given(deals())
def test_a_counter_never_suggests_a_price_below_the_deal_floor(deal):
    lines, state = deal
    decision = check_price_band(lines, state, Policy())
    if decision.verdict is Verdict.COUNTER:
        assert decision.counter_value >= sum(ln.card.floor_price * ln.qty for ln in lines)
