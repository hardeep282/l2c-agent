"""Which price is offered, whether it is allowed, and who has to say yes (step 5.2).

Plain code, no AI. Three questions, always in this order: what do we offer, what does the guardrail say, who
decides. Both rules come from Phase 2. This file adds one thing: a line below its floor always goes to the
Director, also when the deal as a whole looks fine (ADR-045).
"""
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from core.pricing.approval import Approver, approval_route
from core.pricing.guardrail import AccountContext, Decision, Line, NegotiationState, Policy, Verdict, check_price_band
from core.quotes.money import inr
from core.quotes.price import PricedRequest

MINIMUM_ORDER = Decimal(50_000)
OPENING = NegotiationState()


class NotAllowed(ValueError):
    """The guardrail refuses this price for everybody. `decision` says why, and what would be possible."""

    def __init__(self, decision: Decision):
        self.decision = decision
        hint = f"; Rs {inr(decision.counter_value)} for the whole order would be possible" if decision.counter_value else ""
        super().__init__(f"{decision.verdict.value}: {decision.reason}{hint}")


@dataclass(frozen=True)
class Offer:
    prices: tuple[Decimal, ...]        # per piece, one for each line
    value: Decimal                     # all lines together, without GST
    target: Decimal
    floor: Decimal
    cost: Decimal                      # what the order costs us, credit and risk included
    verdict: Verdict
    verdict_reason: str
    flags: tuple[str, ...]
    approver: Approver
    why_approver: str

    @property
    def margin(self) -> Decimal:
        """Share of the price that is left after all costs."""
        return (self.value - self.cost) / self.value

    @property
    def below_minimum(self) -> bool:
        return self.value < MINIMUM_ORDER


def policy_for(priced: PricedRequest) -> Policy:
    """Lines can fall under different policies: the strictest one counts for the whole order."""
    return Policy(max_total_concession=min(x.max_concession for x in priced.lines),
                  cross_subsidy_allowed=all(x.cross_subsidy for x in priced.lines))


def make_offer(priced: PricedRequest, prices: Sequence[Decimal], account: AccountContext, state: NegotiationState = OPENING) -> Offer:
    """Check one offer. Raises NotAllowed when nobody may make it."""
    lines = [Line(x.card, x.qty, p) for x, p in zip(priced.lines, prices, strict=True)]
    said = check_price_band(lines, state, policy_for(priced), account)
    if said.verdict in (Verdict.BLOCK, Verdict.COUNTER):
        raise NotAllowed(said)
    total = lambda field: sum((getattr(x.card, field) * x.qty for x in priced.lines), Decimal(0))  # noqa: E731
    value = sum((x.offer * x.qty for x in lines), Decimal(0))
    target, floor = total("target_price"), total("floor_price")
    route = approval_route(value, target, floor, priced.credit_days)
    approver, why = route.approver, route.reason
    if approver is Approver.SALES_MANAGER:
        if any(x.offer < x.card.floor_price for x in lines):
            approver, why = Approver.DIRECTOR, "a line is below its floor"
        elif said.verdict is Verdict.ESCALATE:
            approver, why = Approver.DIRECTOR, said.reason
    return Offer(tuple(prices), value, target, floor, total("cost_to_serve"), said.verdict, said.reason, said.flags, approver, why)


def opening_offer(priced: PricedRequest, account: AccountContext) -> Offer:
    """We open at the anchor, as in every old first quote (ADR-043)."""
    return make_offer(priced, [x.card.anchor_price for x in priced.lines], account)


def ladder(approved: Sequence[Decimal], gets: int) -> NegotiationState:
    """Where the talk stands, from the values approved so far. A draft nobody approved was never offered, so it does not count."""
    drops = [a - b for a, b in zip(approved, approved[1:]) if b < a]
    return NegotiationState(previous_offer_value=approved[-1] if approved else None, last_step=drops[-1] if drops else None,
                            steps_taken=len(drops), gets_this_step=gets)
