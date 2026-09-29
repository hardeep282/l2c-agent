"""Approval matrix tests, including the exact rupee boundaries."""
from decimal import Decimal as D

import pytest

from core.pricing.approval import Approver, approval_route

TARGET, FLOOR = D("100000"), D("80000")


def route(value, target=TARGET, floor=FLOOR, credit_days=30, **kw):
    return approval_route(D(value), target, floor, credit_days, **kw).approver


def test_small_deal_at_target_goes_to_sales_manager():
    assert route("120000") is Approver.SALES_MANAGER


def test_below_target_goes_to_director():
    assert route("90000") is Approver.DIRECTOR


def test_below_floor_exception_goes_to_director():
    assert route("70000") is Approver.DIRECTOR


@pytest.mark.parametrize("value, expected", [
    ("499999", Approver.SALES_MANAGER),
    ("500000", Approver.DIRECTOR),
    ("2500000", Approver.DIRECTOR),
    ("2500001", Approver.DIRECTOR_AND_FINANCE),
])
def test_value_boundaries(value, expected):
    assert route(value, target=D("1"), floor=D("1")) is expected


def test_credit_beyond_policy_needs_finance():
    assert route("120000", credit_days=60) is Approver.DIRECTOR_AND_FINANCE


def test_non_standard_terms_need_finance():
    assert route("120000", non_standard_terms=True) is Approver.DIRECTOR_AND_FINANCE


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValueError):
        approval_route(D("0"), TARGET, FLOOR, 30)
    with pytest.raises(ValueError):
        approval_route(D("1000"), TARGET, FLOOR, -1)
