"""Deterministic pricing engine (prompt Section 9).

Pure functions on Decimal only: no I/O, no floats, no LLM. Internal values keep
full precision; rounding happens once, at the final step (ADR-005).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

TWO_DP = Decimal("0.01")
RUPEE = Decimal("1")
DAYS_IN_YEAR = Decimal(365)


def q2(value: Decimal) -> Decimal:
    """Round to paise (2 dp), half-up: for display and reports only."""
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class CostInputs:
    """Per-unit cost components in INR."""

    material: Decimal
    conversion: Decimal
    packaging: Decimal
    freight: Decimal
    overhead_rate: Decimal = Decimal("0.12")


@dataclass(frozen=True)
class Terms:
    """Commercial terms that change the cost of serving this buyer."""

    credit_days: int
    risk_rate: Decimal
    annual_rate: Decimal = Decimal("0.12")


@dataclass(frozen=True)
class Band:
    """Director policy for one line: margins on price, absolute band, tier discount."""

    m_floor: Decimal = Decimal("0.12")
    m_target: Decimal = Decimal("0.22")
    m_anchor: Decimal = Decimal("0.30")
    director_floor: Decimal = Decimal("0")
    director_ceiling: Decimal | None = None
    tier_discount: Decimal = Decimal("0")


@dataclass(frozen=True)
class PriceCard:
    """Full per-unit price card. Exact fields keep full precision; *_price fields are final Rs 1 prices."""

    overhead: Decimal
    landed: Decimal
    capital: Decimal
    risk: Decimal
    cost_to_serve: Decimal
    floor: Decimal
    target: Decimal
    anchor: Decimal
    floor_price: Decimal
    target_price: Decimal
    anchor_price: Decimal


def price_at_margin(cost: Decimal, margin: Decimal) -> Decimal:
    """Price that earns `margin` on price (not markup): C / (1 - m)."""
    if not Decimal(0) <= margin < Decimal(1):
        raise ValueError(f"margin must be in [0, 1), got {margin}")
    return cost / (Decimal(1) - margin)


def _validate(cost: CostInputs, terms: Terms, band: Band) -> None:
    amounts = (cost.material, cost.conversion, cost.packaging, cost.freight, cost.overhead_rate)
    if any(a < 0 for a in amounts):
        raise ValueError("cost inputs must be non-negative")
    if terms.credit_days < 0 or terms.risk_rate < 0 or terms.annual_rate < 0:
        raise ValueError("terms must be non-negative")
    if not band.m_floor < band.m_target < band.m_anchor:
        raise ValueError("margins must satisfy floor < target < anchor")
    if not Decimal(0) <= band.tier_discount < Decimal(1):
        raise ValueError("tier discount must be in [0, 1)")


def build_price_card(cost: CostInputs, terms: Terms, band: Band) -> PriceCard:
    """Compute the price card exactly as specified in prompt Section 9."""
    _validate(cost, terms, band)
    overhead = cost.overhead_rate * (cost.material + cost.conversion)
    landed = cost.material + cost.conversion + overhead + cost.packaging + cost.freight
    capital = landed * terms.annual_rate * Decimal(terms.credit_days) / DAYS_IN_YEAR
    risk = landed * terms.risk_rate
    c = landed + capital + risk

    keep = Decimal(1) - band.tier_discount
    floor = max(price_at_margin(c, band.m_floor), band.director_floor)
    anchor_list = price_at_margin(c, band.m_anchor)
    if band.director_ceiling is not None:
        anchor_list = min(anchor_list, band.director_ceiling)
    target = max(price_at_margin(c, band.m_target) * keep, floor)
    anchor = max(anchor_list * keep, target)

    floor_price = floor.quantize(RUPEE, rounding=ROUND_CEILING)  # ADR-005: never below the true floor
    target_price = max(target.quantize(RUPEE, rounding=ROUND_HALF_UP), floor_price)
    anchor_price = max(anchor.quantize(RUPEE, rounding=ROUND_HALF_UP), target_price)
    return PriceCard(overhead, landed, capital, risk, c, floor, target, anchor,
                     floor_price, target_price, anchor_price)
