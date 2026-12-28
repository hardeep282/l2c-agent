"""The approval card: everything the person who decides should see, on one screen (step 5.4). Plain code, no AI.

The buyer's words are shown as quoted text, each line behind a bar, with control characters removed, so a message
can't look like a part of the card.
"""
import re
from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Decimal

from core.leads.clarify import describe
from core.leads.requirement import Requirement
from core.pricing.approval import Approver
from core.quotes.document import payment
from core.quotes.draft import APPROVED, WAITING
from core.quotes.money import inr

WHO = {Approver.SALES_MANAGER: "Sales Manager", Approver.DIRECTOR: "Director", Approver.DIRECTOR_AND_FINANCE: "Director and Finance Head"}
CERTIFICATE = {"MTC": "MTC, mill test certificate: the maker's own test report for this steel",
               "IBR": "IBR, Indian Boiler Regulations: approval for parts of a steam boiler",
               "TPI": "TPI, third-party inspection: an independent company checks the goods before they leave us",
               "OTHER": "another certificate, see the message"}
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def clean(text: object) -> str:
    """Text from outside, made safe to print: no control characters, no tricks with the writing direction."""
    return _CONTROL.sub("", str(text or "").replace("\t", " "))


def quoted(message: str) -> list[str]:
    return [f"  | {line}" for line in clean(message).split("\n") if line.strip()] or ["  | (no words, only a click)"]


def card(row: Mapping, lines: Iterable[Mapping], state: str, message: str, company: str | None, received: datetime) -> str:
    """row and lines: one stored version (quote_drafts, quote_draft_lines). state: waiting, approved, rejected or expired."""
    o, target, floor, cost = (Decimal(row[k]) for k in ("offer_value", "target_value", "floor_value", "cost_value"))
    approver = Approver(row["approver"])
    read = Requirement.model_validate(row["requirement"])
    out = [f"QUOTE {row['quote_id']}/{row['version']}   {state.upper()}   valid until {row['valid_until']:%d %b %Y}",
           f"Buyer: {clean(company) or 'no company'}   lead from {received:%d %b %Y}", "",
           "The buyer wrote:", *quoted(message), "",
           "What was read:", *(f"  {n}. {describe(x)}" for n, x in enumerate(read.lines, 1)),
           *(f"  Also asked for: {CERTIFICATE[c]}" for c in read.certifications)]
    if row["look_twice"]:
        out += ["", "LOOK TWICE:", *(f"  - {h}" for h in row["look_twice"])]
    out += ["", f"{'Line':<5}{'Product':<26}{'Pieces':>7}{'Offer':>9}{'Target':>9}{'Floor':>9}{'Margin':>9}"]
    for x in lines:
        price = Decimal(x["offer_price"])
        margin = (price - Decimal(x["cost_to_serve"])) / price
        mark = "  BELOW FLOOR" if price < x["floor_price"] else "  below target" if price < x["target_price"] else ""
        out.append(f"{x['line_no']:<5}{x['sku']:<26}{x['qty']:>7}{inr(price):>9}{inr(x['target_price']):>9}{inr(x['floor_price']):>9}{margin:>9.1%}{mark}")
    out += [f"{'Whole order, Rs, without GST':<38}{inr(o):>9}{inr(target):>9}{inr(floor):>9}{(o - cost) / o:>9.1%}", "",
            f"Payment: {payment(row['credit_days'])}", "Please note:",
            *(f"  - {clean(n['card'])}" for n in row["notes"]), "",
            f"Price check: {row['verdict']} ({row['verdict_reason']}{'; ' + ', '.join(row['flags']) if row['flags'] else ''})",
            f"Who decides: {WHO[approver]}, because: {row['why_approver']}"]
    if state in (WAITING, APPROVED):
        out.append("Nothing has been sent to the buyer.")
    return "\n".join(out)
