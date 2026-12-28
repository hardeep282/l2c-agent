"""Step 5.2: which price is allowed, and who has to say yes."""
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from core.pricing.approval import Approver
from core.pricing.guardrail import AccountContext, NegotiationState, Verdict
from core.quotes.offer import NotAllowed, ladder, make_offer, opening_offer, policy_for
from core.quotes.price import price_request
from tests.quote_data import T0, D, item, req, tables

NOBODY, KEY = AccountContext(), AccountContext(is_key_account=True)
BOOK = tables()


def priced(*lines, days=30):
    return price_request(req(*lines), T0, "Odisha", BOOK, credit_days=days)


def prices(p, field):
    return [getattr(x.card, field) for x in p.lines]


def test_the_opening_offer_is_the_anchor_and_goes_to_the_sales_manager():
    p = priced(item(qty=10))
    o = opening_offer(p, NOBODY)
    assert o.prices == tuple(prices(p, "anchor_price")) and o.verdict is Verdict.ALLOW
    assert o.approver is Approver.SALES_MANAGER and o.below_minimum and D("0.29") < o.margin < D("0.31")


def test_bigger_orders_go_to_the_director_and_then_to_finance_too():
    assert opening_offer(priced(item(qty=1500)), NOBODY).approver is Approver.DIRECTOR
    assert opening_offer(priced(item(qty=9000)), NOBODY).approver is Approver.DIRECTOR_AND_FINANCE


def test_below_target_needs_two_things_in_return_and_then_the_director():
    p = priced()
    middle = [t - 1 for t in prices(p, "target_price")]
    with pytest.raises(NotAllowed, match="two gets; Rs"):
        make_offer(p, middle, NOBODY, NegotiationState(gets_this_step=1))
    o = make_offer(p, middle, NOBODY, NegotiationState(gets_this_step=2))
    assert o.approver is Approver.DIRECTOR and o.verdict is Verdict.ALLOW_FLAG


def test_more_than_12_percent_off_is_the_directors_question_with_or_without_gets():
    """Rule 2 of the Phase 2 guardrail comes before the two gets: a large discount is not countered, it is escalated."""
    p = priced()
    o = make_offer(p, prices(p, "floor_price"), NOBODY)
    assert o.approver is Approver.DIRECTOR and o.verdict is Verdict.ESCALATE and "concession budget" in o.verdict_reason


def test_below_the_floor_is_refused_for_everybody_or_goes_to_the_director():
    p = priced()
    low = [x - 1 for x in prices(p, "floor_price")]
    with pytest.raises(NotAllowed, match="BLOCK: below floor"):
        make_offer(p, low, NOBODY, NegotiationState(gets_this_step=5))
    o = make_offer(p, low, KEY)
    assert o.approver is Approver.DIRECTOR and o.verdict is Verdict.ESCALATE and "key_account" in o.flags


def test_one_line_below_its_floor_goes_to_the_director_even_if_the_deal_looks_fine():
    """The gap this step closes: the approval rule of Phase 2 only looks at the total, and the total is above target here."""
    p = priced(item("FLGSO", qty=1), item("FLGSO", qty=100))
    assert policy_for(p).cross_subsidy_allowed
    offer = [p.lines[0].card.floor_price - 1, p.lines[1].card.anchor_price]
    o = make_offer(p, offer, NOBODY)
    assert o.value > o.target and o.flags == ("cross_subsidy",) and o.approver is Approver.DIRECTOR and o.why_approver == "a line is below its floor"


def test_the_strictest_policy_counts_when_lines_differ():
    assert not policy_for(priced(item("FLGSO"), item("TEE"))).cross_subsidy_allowed


def test_a_used_up_ladder_goes_to_the_director():
    p = priced()
    anchor = prices(p, "anchor_price")[0]
    o = make_offer(p, [anchor - 3], NOBODY, NegotiationState(previous_offer_value=(anchor - 2) * 100, last_step=D(200), steps_taken=3, gets_this_step=1))
    assert o.verdict is Verdict.ESCALATE and o.approver is Approver.DIRECTOR and "ladder" in o.why_approver


def test_only_approved_offers_count_as_steps():
    assert ladder((), 2) == NegotiationState(gets_this_step=2)
    assert ladder((D(100), D(90), D(95), D(91)), 1) == NegotiationState(previous_offer_value=D(91), last_step=D(4), steps_taken=2, gets_this_step=1)


@settings(max_examples=400, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["TEE", "FLGSO"]), st.integers(1, 6000), st.integers(-60, 60)), min_size=1, max_size=4),
       st.integers(0, 6), st.booleans(), st.integers(0, 5), st.sampled_from([0, 15, 30, 45]))
def test_no_offer_below_a_floor_ever_passes_without_the_director(wanted, gets, key, orders, days):
    p = priced(*[item(kind, qty) for kind, qty, _ in wanted], days=days)
    offer = [max(Decimal(1), x.card.floor_price + move) for x, (_, _, move) in zip(p.lines, wanted)]
    account = AccountContext(is_repeat=orders > 0, is_key_account=key, orders_last_12m=orders)
    try:
        o = make_offer(p, offer, account, NegotiationState(gets_this_step=gets))
    except NotAllowed:
        return
    if any(price < x.card.floor_price for x, price in zip(p.lines, offer)):
        assert o.approver is not Approver.SALES_MANAGER
    if o.approver is Approver.SALES_MANAGER:
        assert o.value >= o.target and o.value < 500_000 and o.verdict is not Verdict.ESCALATE
