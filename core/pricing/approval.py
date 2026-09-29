"""Approval matrix (prompt Section 10): who must say yes before a deal is committed.

Pure function: deal numbers in, required approver out. The workflow (Phase 6-7)
pauses the deal and waits for exactly this person.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class Approver(str, Enum):
    SALES_MANAGER = "SALES_MANAGER"
    DIRECTOR = "DIRECTOR"
    DIRECTOR_AND_FINANCE = "DIRECTOR_AND_FINANCE"


@dataclass(frozen=True)
class ApprovalRules:
    manager_limit: Decimal = Decimal("500000")     # below Rs 5 lakh at or above target: Sales Manager
    director_limit: Decimal = Decimal("2500000")   # above Rs 25 lakh: Director + Finance
    max_credit_days: int = 45                      # longer credit needs Finance


@dataclass(frozen=True)
class Route:
    approver: Approver
    reason: str


def approval_route(deal_value: Decimal, target_value: Decimal, floor_value: Decimal, credit_days: int,
                   non_standard_terms: bool = False, rules: ApprovalRules = ApprovalRules()) -> Route:
    """Return the most senior approval any rule requires (checked from most to least senior)."""
    if deal_value <= 0 or credit_days < 0:
        raise ValueError("deal value must be positive and credit days non-negative")
    if deal_value > rules.director_limit:
        return Route(Approver.DIRECTOR_AND_FINANCE, "deal above Rs 25 lakh")
    if credit_days > rules.max_credit_days:
        return Route(Approver.DIRECTOR_AND_FINANCE, "credit beyond policy")
    if non_standard_terms:
        return Route(Approver.DIRECTOR_AND_FINANCE, "non-standard terms")
    if deal_value < floor_value:
        return Route(Approver.DIRECTOR, "policy exception below floor")
    if deal_value < target_value:
        return Route(Approver.DIRECTOR, "price between floor and target")
    if deal_value >= rules.manager_limit:
        return Route(Approver.DIRECTOR, "deal between Rs 5 and 25 lakh")
    return Route(Approver.SALES_MANAGER, "at or above target, under Rs 5 lakh")
