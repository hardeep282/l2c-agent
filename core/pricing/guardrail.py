"""Deal Desk guardrail: check_price_band (prompt Sections 9 and 10).

Every price an agent or a human wants to offer passes through here first.
The function is pure: same inputs, same verdict, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from core.pricing.engine import PriceCard


class Verdict(str, Enum):
    ALLOW = "ALLOW"            # offer it
    ALLOW_FLAG = "ALLOW_FLAG"  # offer it, but a human must see why (below target / cross-subsidy)
    COUNTER = "COUNTER"        # do not offer this; offer counter_value instead
    ESCALATE = "ESCALATE"      # stop and ask a human (budget, ladder, expired quote)
    BLOCK = "BLOCK"            # never offer this (below floor)


@dataclass(frozen=True)
class Line:
    """One quote line: its price card, quantity and the unit price being proposed."""

    card: PriceCard
    qty: int
    offer: Decimal


@dataclass(frozen=True)
class NegotiationState:
    """Where the negotiation stands before this offer."""

    previous_offer_value: Decimal | None = None  # last deal value offered; None = opening offer
    last_step: Decimal | None = None             # size of the previous concession, in Rs
    steps_taken: int = 0                         # concessions already made above target
    gets_this_step: int = 0                      # gets the buyer gave for THIS concession
    quote_expired: bool = False


@dataclass(frozen=True)
class AccountContext:
    """Who is buying: used to route below-floor requests from valuable clients to the Director (ADR-011)."""

    is_repeat: bool = False
    is_key_account: bool = False
    orders_last_12m: int = 0
    value_last_12m: Decimal = Decimal(0)


@dataclass(frozen=True)
class Policy:
    """Director rules for the negotiation (prompt Section 10)."""

    max_total_concession: Decimal = Decimal("0.12")  # max share below anchor
    cross_subsidy_allowed: bool = False
    deal_floor_margin: Decimal = Decimal("0.12")
    max_steps_to_target: int = 3
    bulk_qty: int = 500                                   # a line at or above this is a bulk order
    strategic_min_orders: int = 3                         # repeat buyer with this many orders in 12 months
    strategic_min_value: Decimal = Decimal("1000000")     # or this much business in 12 months (Rs)


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str
    counter_value: Decimal | None = None
    flags: tuple[str, ...] = field(default_factory=tuple)


def _deal(lines: list[Line], attr: str) -> Decimal:
    return sum((getattr(ln.card, attr) * ln.qty for ln in lines), Decimal(0))


def strategic_reasons(lines: list[Line], account: AccountContext | None, policy: Policy) -> tuple[str, ...]:
    """Why this buyer or order deserves a Director decision instead of a flat BLOCK (empty = not strategic)."""
    reasons = []
    if account is not None:
        if account.is_key_account:
            reasons.append("key_account")
        if account.is_repeat and account.orders_last_12m >= policy.strategic_min_orders:
            reasons.append("repeat_buyer")
        if account.value_last_12m >= policy.strategic_min_value:
            reasons.append("high_value_account")
    if any(ln.qty >= policy.bulk_qty for ln in lines):
        reasons.append("bulk_order")
    return tuple(reasons)


def check_price_band(lines: list[Line], state: NegotiationState, policy: Policy,
                     account: AccountContext | None = None) -> Decision:
    """Return ALLOW | ALLOW_FLAG | COUNTER | ESCALATE | BLOCK for a proposed offer."""
    if not lines:
        raise ValueError("at least one line is required")
    if any(ln.qty <= 0 or ln.offer <= 0 for ln in lines):
        raise ValueError("quantities and offers must be positive")
    if state.quote_expired:
        return Decision(Verdict.ESCALATE, "quote validity expired: re-price before offering")

    value = sum((ln.offer * ln.qty for ln in lines), Decimal(0))
    target_v, anchor_v = _deal(lines, "target_price"), _deal(lines, "anchor_price")
    flags: list[str] = []

    # Rule 1: floors. Per line, unless the Director allows cross-subsidy and the whole deal holds.
    # Below floor is never offered by the system: valuable clients go to the Director, others are blocked.
    if any(ln.offer < ln.card.floor_price for ln in lines):
        margin = (value - _deal(lines, "cost_to_serve")) / value
        if policy.cross_subsidy_allowed and margin >= policy.deal_floor_margin:
            flags.append("cross_subsidy")
        else:
            reasons = strategic_reasons(lines, account, policy)
            if reasons:
                return Decision(Verdict.ESCALATE, "below floor for a strategic account: Director decides",
                                flags=reasons)
            return Decision(Verdict.BLOCK, "below floor: not offered")

    # Rule 2: total concession budget, measured from the anchor.
    if value < anchor_v and (anchor_v - value) / anchor_v > policy.max_total_concession:
        return Decision(Verdict.ESCALATE, "total concession budget exceeded")

    # Rule 3: target to floor only with two gets, and always flagged.
    if value < target_v:
        if state.gets_this_step < 2:
            return Decision(Verdict.COUNTER, "below target needs two gets", target_v)
        return Decision(Verdict.ALLOW_FLAG, "below target, traded for two gets", flags=tuple(flags + ["below_target"]))

    # Rule 4: anchor to target in at most three shrinking steps, each traded for a get.
    prev = state.previous_offer_value
    if prev is not None and value < prev:
        step = prev - value
        if state.gets_this_step < 1:
            return Decision(Verdict.COUNTER, "a concession needs a get: hold the price", prev)
        if state.steps_taken >= policy.max_steps_to_target:
            return Decision(Verdict.ESCALATE, "concession ladder exhausted")
        if state.last_step is not None and step >= state.last_step:
            counter = max(target_v, prev - state.last_step + 1)
            return Decision(Verdict.COUNTER, "concession steps must shrink", counter)

    if flags:
        return Decision(Verdict.ALLOW_FLAG, "allowed with flags", flags=tuple(flags))
    return Decision(Verdict.ALLOW, "within band")
