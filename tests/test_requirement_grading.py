"""Step 4.2: the marking itself has to be right before any score means something."""
from datetime import date, datetime

import pytest

from adapters.indiamart.models import IST
from core.leads.requirement import Requirement, RequirementLine
from evals import gold_set
from evals.leads_data import DATA
from evals.requirement_grading import BLANK, INVENTED, MISSED, RIGHT, WRONG, Total, grade, likely_range

NOW = datetime(2026, 12, 21, 11, 0, tzinfo=IST)
ELBOW = dict(product_type="ELB90", grade="304", size_nb_mm=50, quantity=40, unit="pcs")
TEE = dict(product_type="TEE", size_nb_mm=25, quantity=10, unit="pcs")


def req(*lines, **header) -> Requirement:
    return Requirement(lines=tuple(RequirementLine(**x) for x in lines), **header)


def test_a_perfect_reading():
    g = grade(req(ELBOW, TEE), req(ELBOW, TEE), NOW)
    assert g.all_right and g.details["product_type"][RIGHT] == 2 and g.details["grade"][BLANK] == 1


@pytest.mark.parametrize("change, pile", [({"grade": None}, MISSED), ({"grade": "316"}, WRONG), ({"schedule": "S40"}, INVENTED)])
def test_missed_wrong_and_invented_are_told_apart(change, pile):
    g = grade(req(ELBOW), req({**ELBOW, **change}), NOW)
    assert g.details[next(iter(change))][pile] == 1 and not g.all_right


def test_kilos_read_as_pieces_is_a_mistake():
    assert not grade(req({**ELBOW, "unit": "kg"}), req(ELBOW), NOW).all_right


def test_the_order_of_items_does_not_matter():
    assert grade(req(ELBOW, TEE), req(TEE, ELBOW), NOW).all_right


def test_a_forgotten_item_and_an_invented_item():
    g = grade(req(ELBOW, TEE), req(ELBOW), NOW)
    assert g.lines_missed == 1 and g.details["quantity"][MISSED] == 1
    g = grade(req(ELBOW), req(ELBOW, TEE), NOW)
    assert g.lines_extra == 1 and g.details["quantity"][INVENTED] == 1


def test_items_with_nothing_in_common_are_not_paired():
    g = grade(req(ELBOW), req({"product_type": "CAP", "quantity": 7, "unit": "set"}), NOW)
    assert g.lines_missed == g.lines_extra == 1


def test_pairing_picks_the_best_match_overall():
    a, b = {**ELBOW, "size_nb_mm": 25}, ELBOW
    g = grade(req(a, b), req({**ELBOW, "size_nb_mm": 50}, {**ELBOW, "size_nb_mm": 25}), NOW)
    assert g.all_right


def test_the_header_is_marked_but_does_not_change_the_item_score():
    g = grade(req(ELBOW, needed_by=date(2026, 12, 31), certifications=("MTC", "IBR")),
              req(ELBOW, needed_in_days=10, certifications=("IBR", "MTC"), urgent=True), NOW)
    assert g.all_right
    assert g.details["due"][RIGHT] == g.details["certifications"][RIGHT] == g.details["urgent"][INVENTED] == 1


def test_nothing_asked_and_nothing_read_is_right():
    assert grade(req(), req(), NOW).all_right


def test_totals_add_up():
    t = Total()
    t.add("good", grade(req(ELBOW), req(ELBOW), NOW))
    t.add("bad", grade(req(ELBOW), req({**ELBOW, "grade": None}), NOW))
    assert (t.n, t.all_right, t.failed) == (2, 1, ["bad"])
    assert t.stated() == 10 and t.pile(MISSED) == 1 and t.not_stated() == 6


def test_the_likely_range_gets_narrower_with_more_messages():
    low, high = likely_range(40, 50)
    assert 0.66 < low < 0.68 and 0.88 < high < 0.89     # worked out by hand for 40 of 50
    assert likely_range(400, 500)[0] > low
    assert likely_range(0, 0) == (0.0, 1.0)


@pytest.mark.skipif(not DATA.exists(), reason="local dataset not generated")
def test_the_repaired_gold_set_counts():
    rows, problems = gold_set.load()
    assert len(rows) == 457 and problems["no words"] == 43
    assert problems["product not in message"] == 25 and problems["detail in message, label empty"] == 5


def test_a_message_counts_once_however_much_is_invented():
    t = Total()
    t.add("two in one", grade(req(TEE), req({**TEE, "grade": "304", "schedule": "S40"}), NOW))
    t.add("a city he never gave", grade(req(ELBOW), req(ELBOW, delivery_city="Cuttack"), NOW))     # outside the items counts too
    t.add("missed, not invented", grade(req(ELBOW), req({**ELBOW, "grade": None}), NOW))
    assert t.inventing == 2 and t.pile(INVENTED) == 2 and t.n == 3
