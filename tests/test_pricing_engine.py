"""Tests for the pricing engine. The worked example is mandatory (prompt Section 9)."""
from decimal import Decimal as D

import pytest

from core.pricing.engine import Band, CostInputs, Terms, build_price_card, price_at_margin, q2

WORKED_COST = CostInputs(material=D("420"), conversion=D("85"), packaging=D("15"), freight=D("22"))
WORKED_TERMS = Terms(credit_days=45, risk_rate=D("0.015"))


def test_worked_example_matches_prompt_to_the_paisa():
    card = build_price_card(WORKED_COST, WORKED_TERMS, Band())
    assert q2(card.landed) == D("602.60")
    assert q2(card.capital) == D("8.92")
    assert q2(card.risk) == D("9.04")
    assert q2(card.cost_to_serve) == D("620.55")
    assert q2(card.floor) == D("705.18")
    assert q2(card.target) == D("795.58")
    assert q2(card.anchor) == D("886.51")


def test_final_prices_round_to_rupee_with_floor_rounded_up():
    card = build_price_card(WORKED_COST, WORKED_TERMS, Band())
    assert (card.floor_price, card.target_price, card.anchor_price) == (D("706"), D("796"), D("887"))
    assert card.floor_price >= card.floor


def test_price_at_margin_is_margin_on_price_not_markup():
    assert price_at_margin(D("78"), D("0.22")) == D("100")


def test_director_floor_binds_when_higher_than_margin_floor():
    card = build_price_card(WORKED_COST, WORKED_TERMS, Band(director_floor=D("750")))
    assert card.floor == D("750") and card.floor_price == D("750")


def test_director_ceiling_caps_anchor_but_never_below_target():
    card = build_price_card(WORKED_COST, WORKED_TERMS, Band(director_ceiling=D("850")))
    assert card.anchor == D("850")
    low = build_price_card(WORKED_COST, WORKED_TERMS, Band(director_ceiling=D("700")))
    assert low.anchor == low.target


def test_volume_tier_reduces_target_and_anchor_but_never_below_floor():
    tiered = build_price_card(WORKED_COST, WORKED_TERMS, Band(tier_discount=D("0.06")))
    base = build_price_card(WORKED_COST, WORKED_TERMS, Band())
    assert tiered.target < base.target and tiered.anchor < base.anchor
    deep = build_price_card(WORKED_COST, WORKED_TERMS, Band(tier_discount=D("0.5")))
    assert deep.target == deep.floor and deep.target_price >= deep.floor_price


def test_advance_payment_removes_capital_and_risk_cost():
    advance = build_price_card(WORKED_COST, Terms(credit_days=0, risk_rate=D("0")), Band())
    assert advance.capital == 0 and advance.risk == 0
    assert advance.cost_to_serve == advance.landed


@pytest.mark.parametrize("band", [
    Band(m_floor=D("0.3"), m_target=D("0.22")),
    Band(tier_discount=D("1")),
])
def test_invalid_band_is_rejected(band):
    with pytest.raises(ValueError):
        build_price_card(WORKED_COST, WORKED_TERMS, band)


def test_invalid_inputs_are_rejected():
    with pytest.raises(ValueError):
        build_price_card(CostInputs(D("-1"), D("0"), D("0"), D("0")), WORKED_TERMS, Band())
    with pytest.raises(ValueError):
        build_price_card(WORKED_COST, Terms(credit_days=-1, risk_rate=D("0")), Band())
    with pytest.raises(ValueError):
        price_at_margin(D("100"), D("1"))
