"""Step 4.3: the requirement shape, the plain-code reader behind it, and the fake LLM."""
from datetime import date, datetime

import pytest
from pydantic import ValidationError

from adapters.indiamart.models import IST
from agents.fake_extractor import FakeExtractor
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import OTHER, ExtractorError, Requirement, RequirementLine

NOW = datetime(2026, 12, 21, 11, 0, tzinfo=IST)


def line(**kw) -> RequirementLine:
    return RequirementLine(**kw)


@pytest.mark.parametrize("bad", [
    {"product_type": "VALVE"}, {"grade": "202"}, {"size_nb_mm": 55}, {"schedule": "SCH 40"}, {"quantity": 0},
    {"quantity": -5}, {"quantity": 2_000_000}, {"unit": "box"}, {"pressure_class": 175}, {"price": 100}])
def test_a_value_outside_the_allowed_list_is_refused(bad):
    with pytest.raises(ValidationError):
        line(**{"product_type": "TEE", **bad})


def test_a_line_must_say_something():
    with pytest.raises(ValidationError):
        line()
    with pytest.raises(ValidationError):
        line(product_type=None, quantity=None)


def test_a_line_may_leave_the_product_out():
    assert line(size_nb_mm=50, quantity=20).product_type is None


def test_reducer_small_end_must_be_smaller():
    assert line(product_type="REDC", size_nb_mm=50, small_end_nb_mm=25).small_end_nb_mm == 25
    with pytest.raises(ValidationError):
        line(product_type="REDC", size_nb_mm=25, small_end_nb_mm=50)


def test_not_said_and_not_sold_are_different():
    assert line(product_type="ELB90").grade is None
    assert line(product_type="ELB90", grade=OTHER).grade == OTHER


def test_nobody_can_slip_a_price_or_an_approval_in():
    for extra in ({"price": 1}, {"approved": True}, {"discount_pct": 90}):
        with pytest.raises(ValidationError):
            Requirement(**extra)


def test_an_answer_cannot_be_changed_after_it_is_checked():
    with pytest.raises(ValidationError):
        Requirement().urgent = True


def test_the_due_date_is_worked_out_in_code():
    assert Requirement(needed_in_days=10).due(NOW) == date(2026, 12, 31)
    assert Requirement(needed_by=date(2027, 1, 5)).due(NOW) == date(2027, 1, 5)
    assert Requirement().due(NOW) is None


def test_plain_code_reads_a_clear_message():
    got = PlainCodeExtractor().extract("SS 316L elbow 2 inch sch 40 50 pcs; tee 1 inch. Within 10 days. Urgent", NOW)
    assert got.requirement.lines == (
        line(product_type="ELB90", grade="316L", size_nb_mm=50, schedule="S40", quantity=50, unit="pcs"),
        line(product_type="TEE", size_nb_mm=25))
    assert got.requirement.urgent and got.requirement.needed_in_days == 10
    assert got.usage.cost_usd == 0 and got.usage.model == "plain-code"


def test_plain_code_survives_odd_input():
    read = PlainCodeExtractor().extract
    assert read("", NOW).requirement == Requirement()
    assert read("tee 0 pcs", NOW).requirement.lines[0].quantity is None
    assert read("need tee by 01 Jan 2020", NOW).requirement.needed_in_days is None  # a date in the past


def test_the_fake_plays_back_answers_counts_calls_and_can_fail():
    want = Requirement(lines=(line(product_type="CAP", quantity=5, unit="pcs"),))
    fake = FakeExtractor({"5 caps": want, "slow": ExtractorError("timed out")})
    assert fake.extract("5 caps", NOW).requirement == want
    assert fake.extract("5 caps", NOW).usage.tokens_in > 0
    for message in ("slow", "never seen"):
        with pytest.raises(ExtractorError):
            fake.extract(message, NOW)
    assert fake.calls == ["5 caps", "5 caps", "slow", "never seen"]
