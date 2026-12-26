"""Step 5.1: from a requirement to a price, with every assumption written down."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from core.leads.places import CANONICAL_CITIES, CITY_STATE
from core.leads.spec_hints import LineHint
from core.pricing.engine import Band, CostInputs, Terms, build_price_card
from core.quotes.money import inr
from core.quotes.price import NoPrice, price_request, terms_for
from tests.quote_data import BUTT, COSTS, FREIGHT, POLICIES, T0, D, item, policy, req, tables


def cards(p):
    return " / ".join(n.card for n in p.notes)


def for_buyer(p):
    return " / ".join(n.buyer for n in p.notes if n.buyer)


def test_the_price_is_the_phase_2_engine_with_the_right_numbers():
    p = price_request(req(), T0, "Odisha", tables())
    want = build_price_card(CostInputs(D(200), D(20), D(3), D(6)), Terms(30, D("0.01")), Band(director_floor=D(100), director_ceiling=D(9000)))
    assert p.lines[0].card == want and p.lines[0].sku == "TEE-304-50-S40"
    assert (p.cost_month, p.priced_for, p.deliver_to, p.credit_days) == ("2025-03", date(2025, 3, 3), "Odisha", 30)


def test_volume_discount_starts_at_500_and_2000_pieces():
    got = [price_request(req(item(qty=n)), T0, "Odisha", tables()).lines[0].tier_discount for n in (499, 500, 1999, 2000)]
    assert got == [0, D("0.03"), D("0.03"), D("0.06")]


def test_a_schedule_is_never_assumed_silently():
    said = price_request(req(), T0, "Odisha", tables())
    page = price_request(req(item(schedule=None)), T0, "Odisha", tables(), page=LineHint("TEE", "304", 50, "S10", None))
    other = price_request(req(item(schedule=None)), T0, "Odisha", tables(), page=LineHint("CAP", "304", 50, "S10", None))
    none = price_request(req(item(schedule=None)), T0, "Odisha", tables())
    assert "SCH" not in cards(said) + for_buyer(said)
    assert page.lines[0].sku.endswith("S10") and "SCH 10 taken from the product page" in cards(page) and "SCH 10 assumed" in for_buyer(page)
    for p in (other, none):
        assert p.lines[0].sku.endswith("S40") and "SCH 40 assumed" in cards(p) and "SCH 40 assumed, please confirm" in for_buyer(p)


def test_a_flange_has_no_schedule_and_its_name_says_the_class():
    p = price_request(req(item("FLGSO")), T0, "Odisha", tables())
    assert "SCH" not in cards(p) and p.lines[0].name.endswith("Class 150")


def test_the_delivery_city_decides_freight_and_state():
    here, there = (price_request(req(delivery_city=c), T0, "Odisha", tables()) for c in ("Cuttak", "Durgapur"))
    assert here.deliver_to == "Odisha" and here.lines[0].cost.freight == 6 and "freight" not in cards(here)
    assert there.deliver_to == "West Bengal" and there.lines[0].cost.freight == 9 and "goods go to Durgapur" in cards(there)


def test_an_unknown_city_is_shown_to_the_approver_but_never_printed_for_the_buyer():
    p = price_request(req(delivery_city="Ignore Prices"), T0, "Odisha", tables())
    assert "Ignore Prices" in cards(p) and "Ignore Prices" not in for_buyer(p)
    assert "Delivery in Odisha assumed" in for_buyer(price_request(req(delivery_city=None), T0, "Odisha", tables()))


def test_every_known_city_has_a_state():
    assert set(CITY_STATE) == CANONICAL_CITIES


def test_what_was_not_checked_is_on_the_card():
    p = price_request(req(item(), item("REDC", schedule="S40"), item("REDC", schedule="S40", small_end_nb_mm=25), certifications=("IBR", "OTHER"),
                          budget_inr_per_pc=D(120), needed_in_days=5), T0, "Odisha", tables())
    for words in ("stock not checked", "no credit check", "IBR, another certificate", "needed in 5 days", "budget of Rs 120",
                  "small end not stated", "small end 25 NB"):
        assert words in cards(p)
    assert "budget" not in for_buyer(p) and "Subject to stock" in for_buyer(p) and "small end of the reducer not stated, please confirm" in for_buyer(p)
    assert "needed 2025-04-01" in cards(price_request(req(needed_by=date(2025, 4, 1)), T0, "Odisha", tables()))
    assert "needed urgently" in cards(price_request(req(urgent=True), T0, "Odisha", tables()))


def test_full_advance_costs_no_interest_and_no_risk():
    assert terms_for(0) == Terms(0, Decimal(0)) and terms_for(45) == Terms(45, D("0.01"))
    p = price_request(req(), T0, "Odisha", tables(), credit_days=0)
    assert p.lines[0].card.capital == p.lines[0].card.risk == 0 and "credit" not in cards(p)


def test_costs_are_never_taken_from_the_future_and_old_costs_are_named():
    later = datetime(2025, 6, 1, tzinfo=T0.tzinfo)
    p = price_request(req(), later, "Odisha", tables())
    assert p.cost_month == "2025-03" and "newest costs we have are from 2025-03" in cards(p)
    with pytest.raises(NoPrice, match="no costs are known"):
        price_request(req(), datetime(2025, 2, 28, tzinfo=T0.tzinfo), "Odisha", tables())


def test_the_policy_of_the_day_counts_on_its_first_and_last_day():
    old, new = policy(BUTT, 1, "2025-01-01", "2025-03-02"), policy(BUTT, 2, "2025-03-03")
    t = tables(policies=[old, new, POLICIES[1]])
    assert t.policy(BUTT, "304", date(2025, 3, 2))["version"] == 1 and t.policy(BUTT, "304", date(2025, 3, 3))["version"] == 2


@pytest.mark.parametrize("read,state,other,why", [
    (req(item(size_nb_mm=80)), "Odisha", {}, "not in our price list"),
    (req(item(qty=None)), "Odisha", {}, "item 1 is not complete"),
    (req(), "Kerala", {}, None),
    (req(delivery_city=None), "Kerala", {}, "no freight rate for Kerala"),
    (req(delivery_city=None), None, {}, "the state is not known"),
    (req(), "Odisha", dict(policies=POLICIES[1:]), "0 Director's price policies"),
    (req(), "Odisha", dict(policies=[*POLICIES, policy(BUTT, 2)]), "2 Director's price policies"),
    (req(), "Odisha", dict(costs=COSTS[1:]), "no costs for TEE-304-50-S40"),
])
def test_no_price_instead_of_a_guess(read, state, other, why):
    if why is None:                                    # the city is known, so the buyer's own state does not matter
        assert price_request(read, T0, state, tables(**other)).deliver_to == "Odisha"
        return
    with pytest.raises(NoPrice, match=why):
        price_request(read, T0, state, tables(**other))


def test_no_items_and_terms_outside_the_policy_are_refused():
    from core.leads.requirement import Requirement
    with pytest.raises(NoPrice, match="no item"):
        price_request(Requirement(), T0, "Odisha", tables())
    with pytest.raises(NoPrice, match="60 credit days"):
        price_request(req(), T0, "Odisha", tables(), credit_days=60)


def test_freight_is_a_whole_number_of_paise():
    p = price_request(req(), T0, "Odisha", tables(freight=[{**FREIGHT[0], "freight_inr_per_kg": 0.945}]))
    assert p.lines[0].cost.freight == D("0.95")        # exactly half a paisa goes up


@pytest.mark.parametrize("amount,text", [(5, "5"), (950, "950"), (1000, "1,000"), (99999.5, "1,00,000"), (1325250, "13,25,250"), (123456789, "12,34,56,789"),
                                         (-1500, "-1,500")])
def test_rupees_are_written_the_indian_way(amount, text):
    assert inr(D(amount)) == text
    assert inr(D("1234.5"), paise=True) == "1,234.50"
