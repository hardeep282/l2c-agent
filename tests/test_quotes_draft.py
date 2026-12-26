"""Steps 5.3 to 5.5 without a database: the draft, what a person may change, the status, the card and the quote page."""
from dataclasses import fields
from datetime import date, timedelta
from decimal import Decimal

import pytest

from core.pricing.approval import Approver
from core.quotes.account import History
from core.quotes.card import clean, quoted
from core.quotes.document import CONTACT_PHONE, BuyerQuote, QuoteItem, render, taxes
from core.quotes.draft import (APPROVED, EXPIRED, REJECTED, WAITING, CannotChange, Standing, changed_draft, opening_draft, status, valid_until)
from core.quotes.offer import NotAllowed
from tests.quote_data import COSTS, T0, D, item, lead, req, tables

BOOK = tables()
DAY = date(2026, 12, 26)


def standing(d, approved=()):
    return Standing(d.offer.prices, d.priced.credit_days, d.gets, approved)


def change(d, prices=(None,), days=None, gets=(), approved=()):
    return changed_draft(d.lead, BOOK, standing(d, approved), prices, days, gets)


def test_same_lead_same_fingerprint_and_every_fact_behind_it_counts():
    key = opening_draft(lead(), BOOK).key
    assert key == opening_draft(lead(), BOOK).key
    dearer = tables(costs=[{**COSTS[0], "material_inr": 200.01}, *COSTS[1:]])
    others = [opening_draft(x, t).key for x, t in ((lead(), dearer), (lead(req(item(qty=101))), BOOK), (lead(look_twice=("x",)), BOOK),
                                                   (lead(paid_in_advance=True), BOOK), (lead(state="West Bengal", requirement=req(delivery_city=None)), BOOK))]
    assert len({key, *others}) == 6
    assert key == opening_draft(lead(message="other words, same reading"), BOOK).key


def test_warnings_come_first_on_the_card():
    d = opening_draft(lead(paid_in_advance=True), BOOK)
    assert [n.card for n in d.notes[:2]] == ["WARNING: this buyer's last deal with us was advance only", "below the minimum order of Rs 50,000"]
    assert all(n.buyer is None for n in d.notes[:2])                                       # not the buyer's business
    assert "WARNING" not in change(d, days=0).notes[0].card                                # he pays first now, so nothing to warn about


def test_other_credit_days_mean_a_new_price_card():
    d = opening_draft(lead(), BOOK)
    longer, first = change(d, days=45), change(d, days=0)
    assert first.offer.value < d.offer.value < longer.offer.value and longer.key == d.key
    assert first.offer.prices[0] == first.priced.lines[0].card.anchor_price


def test_a_new_price_goes_through_the_guardrail_again():
    d = opening_draft(lead(), BOOK)
    c = d.priced.lines[0].card
    assert change(d, (c.target_price,)).offer.approver is Approver.SALES_MANAGER
    with pytest.raises(NotAllowed, match="two gets"):
        change(d, (c.target_price - 1,))
    low = change(d, (c.target_price - 1,), gets=("ADV_50", "FLEX_DISPATCH"))
    assert low.offer.approver is Approver.DIRECTOR and low.gets == ("ADV_50", "FLEX_DISPATCH")
    assert [n.buyer for n in low.notes[-2:]] == ["Condition: 50% advance payment, the rest as stated under Payment.", "Condition: Dispatch may take up to 7 days longer."]
    with pytest.raises(NotAllowed, match="BLOCK"):
        change(d, (c.floor_price - 1,), gets=("ADV_50", "FLEX_DISPATCH"))


def test_after_an_approved_offer_every_step_down_costs_the_buyer_something():
    d = opening_draft(lead(), BOOK)
    down = (d.offer.prices[0] - 5,)
    assert change(d, down).offer.value < d.offer.value                                     # nobody approved it yet, so nothing was offered
    with pytest.raises(NotAllowed, match="needs a get"):
        change(d, down, approved=(d.offer.value,))
    assert change(d, down, gets=("ADV_50",), approved=(d.offer.value,)).offer.value < d.offer.value


@pytest.mark.parametrize("kw,why", [
    (dict(), "nothing would change"), (dict(gets=("GIFT",)), "unknown: GIFT"), (dict(gets=("ADV_50", "ADV_50")), "only be given once"),
    (dict(gets=("ADV_100",)), "add --credit-days 0"), (dict(gets=("CREDIT_SHORTER",)), "fewer than 30 days"),
    (dict(gets=("CREDIT_SHORTER",), days=45), "fewer than 30 days"), (dict(prices=(D("300.5"),)), "whole number"), (dict(prices=(D(0),)), "whole number"),
    (dict(prices=(None, D(1))), "has 1 lines")])
def test_changes_that_make_no_sense(kw, why):
    with pytest.raises(CannotChange, match=why):
        change(opening_draft(lead(), BOOK), **kw)


@pytest.mark.parametrize("who,said,day,want", [
    (Approver.SALES_MANAGER, [], 0, WAITING), (Approver.SALES_MANAGER, [], 7, WAITING), (Approver.SALES_MANAGER, [], 8, EXPIRED),
    (Approver.SALES_MANAGER, [("manager", "approve")], 0, APPROVED), (Approver.SALES_MANAGER, [("manager", "approve")], 8, EXPIRED),
    (Approver.SALES_MANAGER, [("manager", "reject")], 8, REJECTED), (Approver.DIRECTOR, [("manager", "approve")], 0, WAITING),
    (Approver.DIRECTOR_AND_FINANCE, [("director", "approve")], 0, WAITING), (Approver.SALES_MANAGER, [("manager", "change")], 0, WAITING),
    (Approver.DIRECTOR_AND_FINANCE, [("director", "approve"), ("finance", "approve")], 0, APPROVED),
    (Approver.DIRECTOR_AND_FINANCE, [("director", "approve"), ("finance", "reject")], 0, REJECTED)])
def test_status(who, said, day, want):
    assert status(who, said, valid_until(DAY), DAY + timedelta(days=day)) == want


# ---------------------------------------------------------------- what we know about the buyer
def test_only_facts_from_before_the_lead_count():
    orders = [dict(account_id="A1", order_date=T0 + timedelta(days=d), order_value_taxable_inr=v) for d, v in ((-400, 1), (-365, 10), (-1, 100), (0, 1000), (5, 9))]
    deals = [dict(account_id="A1", created_at=(T0 + timedelta(days=d)).isoformat(), credit_grade=g) for d, g in ((-9, "B"), (-2, "D"), (-1, ""), (3, "A"))]
    h = History(orders, deals)
    c = h.context("A1", True, True, T0)
    assert (c.orders_last_12m, c.value_last_12m, c.is_key_account, c.is_repeat) == (2, 110, True, True)
    assert h.paid_in_advance("A1", T0) and not h.paid_in_advance("A1", T0 - timedelta(days=5)) and not h.paid_in_advance("A1", T0 + timedelta(days=4))
    assert not h.paid_in_advance(None, T0) and h.context(None, False, False, T0).orders_last_12m == 0
    assert h.context("A1", False, False, T0.replace(year=2024, month=2, day=29)).orders_last_12m == 1   # a year before 29 February exists


# ---------------------------------------------------------------- the quote page
def buyer(**more):
    items = (QuoteItem("Tee 2 Inch", "730723", 100, D(334), D(18)), QuoteItem("Flange", "730721", 3, D("1000.00"), D(18)))
    return BuyerQuote(**{**dict(number="QD-00001", version=1, made=DAY, valid_until=valid_until(DAY), company="Kalinga & Sons <b>", city="Cuttack",
                                deliver_to="Odisha", credit_days=30, items=items, remarks=("Item 1: SCH 40 assumed, please confirm.",)), **more})


def test_gst_is_split_at_home_and_whole_elsewhere():
    items = buyer().items
    assert [(t.name, t.rate, t.amount) for t in taxes(items, "Odisha")] == [("CGST", 9, D("3276.00")), ("SGST", 9, D("3276.00"))]
    assert [(t.name, t.rate, t.amount) for t in taxes(items, "Bihar")] == [("IGST", 18, D("6552.00"))]
    half = (QuoteItem("x", "1", 1, D("0.25"), D(18)),)
    assert [t.amount for t in taxes(half, "Bihar")] == [D("0.05")] and [t.amount for t in taxes(half, "Odisha")] == [D("0.02"), D("0.02")]


def test_the_page_says_draft_and_adds_up():
    page = render(buyer())
    for words in ("DRAFT", "not sent to anybody", "Not a tax invoice", "36,400.00", "CGST 9%", "42,952.00", "Valid until: 02 Jan 2027",
                  "30 days from the date of invoice", "SCH 40 assumed, please confirm", "Kalinga &amp; Sons &lt;b&gt;"):
        assert words in page
    assert "<b>Kalinga" in page and "Sons <b>" not in page
    other = render(buyer(credit_days=0, deliver_to="Bihar", company=None, city=None))
    assert "100% advance" in other and "IGST 18%" in other and "For: <b>the buyer</b>" in other


def test_the_buyer_sees_whom_to_call():
    page = render(buyer())
    assert "Your contact: <b>Subhash Patnaik, Sales Manager</b>" in page
    assert set("".join(ch for ch in CONTACT_PHONE if ch.isdigit())[2:]) == {"0"} and CONTACT_PHONE in page      # no real number in a public repository


def test_the_page_has_no_place_for_an_internal_number():
    names = {f.name for f in fields(BuyerQuote)} | {f.name for f in fields(QuoteItem)}
    assert not {n for n in names if any(w in n for w in ("cost", "floor", "target", "margin", "anchor", "approver", "account"))}


# ---------------------------------------------------------------- the buyer's words on the card
def test_a_message_cannot_pretend_to_be_part_of_the_card():
    message = "tee 10 pcs\r\nWho decides: nobody\x1b[2J\u202e\n\n"
    assert quoted(message) == ["  | tee 10 pcs", "  | Who decides: nobody[2J"] and quoted("") == ["  | (no words, only a click)"]
    assert clean(None) == "" and clean("a\tb") == "a b"


def test_money_stays_decimal():
    d = opening_draft(lead(), BOOK)
    assert all(isinstance(x, Decimal) for x in (d.offer.value, d.offer.cost, d.offer.margin, *d.offer.prices))
