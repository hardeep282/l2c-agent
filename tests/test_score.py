"""Step 3.10: rough order value and lead score."""
from datetime import datetime
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from adapters.indiamart.models import IST
from core.leads.flags import CORE, OUT, UNKNOWN, Flags
from core.leads.match import Account
from core.leads.normalise import RawEnquiry, normalise
from core.leads.score import P1, P2, P3, SMALL_NEW_BUYER, WEIGHTS, score, score_parts
from core.leads.spec_hints import LineHint, SpecHints
from core.leads.value import PriceBook, fill_from_listing, order_value

NOW = datetime(2025, 6, 10, 11, 0, tzinfo=IST)


def product(kind, grade, nb, schedule, kg):
    return {"sku": f"{kind}-{grade}-{nb}-{schedule}", "product_type": kind, "grade": grade, "size_nb_mm": nb,
            "schedule_or_class": schedule, "weight_kg": kg}


def cost(sku, month, material):
    return {"sku": sku, "month": month, "material_inr": material, "conversion_inr": "20", "overhead_rate": "0.12",
            "packaging_inr": "3"}


BOOK = PriceBook(
    [product("TEE", "304", "50", "S40", "1.0"), product("TEE", "316", "50", "S40", "1.0"),
     product("FLGSO", "304", "50", "Class 150", "2.0")],
    [cost("TEE-304-50-S40", "2025-05", "200"), cost("TEE-304-50-S40", "2025-07", "900"),
     cost("TEE-316-50-S40", "2025-05", "350"), cost("FLGSO-304-50-Class 150", "2025-05", "400")],
    [{"state": "Odisha", "freight_zone": "A", "freight_inr_per_kg": "6"},
     {"state": "Delhi", "freight_zone": "C", "freight_inr_per_kg": "14"}])
TEE = LineHint("TEE", "304", 50, "S40", 100)


# ---------------------------------------------------------------- order value
def test_unit_price_is_the_engines_target_price_worked_by_hand():
    # landed 200 + 20 + 12% overhead 26.40 + 3 + freight 6 = 255.40
    # capital 255.40 x 12% x 30/365 = 2.519, risk 1% = 2.554, cost 260.473; / (1 - 0.22) = 333.94
    assert BOOK.unit_price(TEE, NOW, "Odisha") == Decimal(334)


def test_price_uses_the_cost_month_known_then_not_a_later_one():
    later = BOOK.unit_price(TEE, datetime(2025, 7, 2, tzinfo=IST), "Odisha")
    assert later > 3 * BOOK.unit_price(TEE, NOW, "Odisha")
    assert BOOK.unit_price(TEE, datetime(2024, 1, 1, tzinfo=IST), "Odisha") is None


def test_unknown_state_pays_the_highest_freight_and_big_lines_get_the_volume_tier():
    assert BOOK.unit_price(TEE, NOW, None) == BOOK.unit_price(TEE, NOW, "Delhi") > BOOK.unit_price(TEE, NOW, "Odisha")
    assert BOOK.unit_price(LineHint("TEE", "304", 50, "S40", 500), NOW, "Odisha") == Decimal(324)   # 3% off


def test_order_value_adds_the_lines_it_can_price():
    hints = SpecHints((TEE, LineHint("FLGSO", None, 50, None, 10), LineHint("TEE", "304", 25, None, 10), LineHint("TEE")))
    flange = BOOK.unit_price(LineHint("FLGSO", "304", 50, None, 10), NOW, "Odisha")
    assert order_value(hints, None, NOW, "Odisha", BOOK) == Decimal(33400) + 10 * flange
    assert order_value(SpecHints((LineHint("TEE"),)), None, NOW, "Odisha", BOOK) is None


def test_missing_details_come_from_the_listing_only_for_the_same_product():
    asked = LineHint("TEE", None, None, None, 5)
    assert fill_from_listing(asked, "Stainless Steel 316 Equal Tee Buttweld 2 Inch SCH 40") == LineHint("TEE", "316", 50, "S40", 5)
    assert fill_from_listing(asked, "Stainless Steel 316 End Cap 2 Inch") == asked
    assert fill_from_listing(asked, None) == asked


# ---------------------------------------------------------------- score
FULL = dict.fromkeys(WEIGHTS, 1.0)
parts = st.fixed_dictionaries({k: st.floats(0, 1) for k in WEIGHTS})


def test_weights_add_up_to_100_and_the_ends_are_0_and_100():
    assert sum(WEIGHTS.values()) == 100
    assert score_parts(FULL).total == 100 and score_parts(dict.fromkeys(WEIGHTS, 0.0)).total == 0


@pytest.mark.parametrize("value,urgency,total,priority", [
    (1.0, 1.0, 70.0, P1), (0.995, 1.0, 69.9, P2), (0.25, 0.0, 50.0, P2), (0.245, 0.0, 49.9, P3)])
def test_priority_cut_offs(value, urgency, total, priority):
    # niche 25 + spec 10 + repeat 10 = 45 points before order value (20) and urgency (5)
    s = score_parts({"niche": 1.0, "value": value, "geo": 0.0, "buyer": 0.0, "spec": 1.0, "repeat": 1.0, "urgency": urgency})
    assert (s.total, s.priority) == (total, priority)


@given(parts)
def test_score_stays_in_range_and_its_points_add_up(p):
    s = score_parts(p)
    assert 0 <= s.total <= 100
    assert abs(sum(s.points().values()) - s.total) < 0.1


@given(parts, st.sampled_from(sorted(WEIGHTS)), st.floats(0, 1))
def test_a_better_part_never_lowers_the_score_or_priority(p, name, better):
    before, after = score_parts(p), score_parts({**p, name: max(p[name], better)})
    assert after.total >= before.total and after.priority <= before.priority


@pytest.mark.parametrize("bad", [{**FULL, "niche": 1.2}, {"niche": 1.0}])
def test_bad_parts_are_refused(bad):
    with pytest.raises(ValueError):
        score_parts(bad)


def enq(**kw):
    return normalise(RawEnquiry("indiamart", "1", NOW, **kw))


ACCOUNT = Account("A1", "Kalinga Engineering", "Cuttack", "Odisha", True, "A", False, False, None)
CLEAN = Flags(CORE, "", None, ())


def test_a_perfect_enquiry_scores_100_with_every_good_reason():
    s = score(enq(company="Kalinga Engineering", email="raj@kalinga.example"), CLEAN, SpecHints((TEE,), urgent=True),
              ACCOUNT, True, Decimal(250000), "A")
    assert (s.total, s.priority) == (100, P1)
    assert s.reasons == ("core_product", "large_order", "home_state", "verified_company", "complete_spec",
                         "repeat_buyer", "needed_soon")


def test_an_unknown_new_buyer_scores_low_and_says_why():
    s = score(enq(email="someone@gmail.com"), Flags(UNKNOWN, "", None, ()), SpecHints(), None, False, None, None)
    assert s.priority == P3 and s.parts["value"] == 0.3
    assert {"small_or_unknown_value", "far_away", "company_not_verified", "details_missing", "new_buyer",
            "no_deadline"} == set(s.reasons)


@pytest.mark.parametrize("days,urgent", [(15, 1.0), (16, 0.0), (None, 0.0)])
def test_urgency_needs_a_deadline_within_15_days(days, urgent):
    assert score(enq(), CLEAN, SpecHints(days_to_need=days), None, False, None, "A").parts["urgency"] == urgent


@pytest.mark.parametrize("flags", [Flags(OUT, "", None, ()), Flags(CORE, "", "student", ())])
def test_other_products_and_noise_get_no_niche_points(flags):
    assert score(enq(), flags, SpecHints(), None, False, None, "A").parts["niche"] == 0


# ---------------------------------------------------------------- small orders from new buyers (Q-02, ADR-029)
def _scored(value, repeat):
    return score(enq(company="Kalinga Engineering", email="raj@kalinga.example"), CLEAN, SpecHints((TEE,), urgent=True),
                 ACCOUNT, repeat, value, "A")


@pytest.mark.parametrize("value, repeat, capped", [
    (Decimal(49999), False, True),      # new and below the minimum order: back of the queue
    (Decimal(50000), False, False),     # exactly the minimum order is fine
    (Decimal(49999), True, False),      # a repeat buyer is never pushed back for a small order
    (None, False, False)])              # value not known: no reason to assume it is small
def test_only_a_small_order_from_a_new_buyer_goes_to_p3(value, repeat, capped):
    s = _scored(value, repeat)
    assert (s.priority == P3) == capped == (SMALL_NEW_BUYER in s.reasons)


def test_the_cap_moves_the_place_in_the_queue_not_the_points():
    s = _scored(Decimal(10000), False)
    assert s.priority == P3 and s.total == score_parts(s.parts).total >= 70
