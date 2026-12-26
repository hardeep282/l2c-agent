"""One quote draft: a ready lead, priced, checked and addressed to the person who decides (step 5.3).

Plain code, no AI, no database. The same lead and the same tables always give the same draft, and the
fingerprint `key` proves it: if anything behind the price changes, the key changes too.
"""
import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum

from core.leads.requirement import Requirement
from core.leads.spec_hints import read_line
from core.pricing.approval import Approver
from core.pricing.guardrail import AccountContext, Decision, Verdict
from core.quotes.offer import NotAllowed, Offer, ladder, make_offer, opening_offer
from core.quotes.price import DEFAULT_DAYS, Note, PricedRequest, PriceTables, price_request

RULES_VERSION = "phase5-v1"        # raise it when a rule in core/quotes changes: old drafts then need a new look
VALID_DAYS = 7                     # A-07, counted from the day the draft is made (ADR-044)
MANAGER, DIRECTOR, FINANCE = "manager", "director", "finance"          # role codes in crm_users
MUST_SAY_YES = {Approver.SALES_MANAGER: (MANAGER,), Approver.DIRECTOR: (DIRECTOR,), Approver.DIRECTOR_AND_FINANCE: (DIRECTOR, FINANCE)}
WAITING, APPROVED, REJECTED, EXPIRED = "waiting", "approved", "rejected", "expired"
REPLACED = "replaced"              # an old version, whatever was said about it

# What a buyer can give for a lower price (reference_gets_catalogue), as the condition printed on the quote.
# Missing on purpose: VOL_UP (another quantity is another request) and PICKUP (it changes freight and GST; not in the MVP).
GETS = {"ADV_50": "50% advance payment, the rest as stated under Payment.", "ADV_100": "100% advance payment.", "CREDIT_SHORTER": "Payment within the credit days stated here.",
        "FLEX_DISPATCH": "Dispatch may take up to 7 days longer.",
        "RATE_CONTRACT_6M": "A 6-month rate contract with monthly call-offs."}


@dataclass(frozen=True)
class ReadyLead:
    """Everything a draft needs to know about a lead. The message is only ever shown, never used."""
    source: str
    source_id: str
    received_at: datetime
    message: str
    product: str | None
    company: str | None
    city: str | None
    state: str | None
    priority: str
    requirement: Requirement
    look_twice: tuple[str, ...]
    account: AccountContext = AccountContext()
    paid_in_advance: bool = False


@dataclass(frozen=True)
class Draft:
    lead: ReadyLead
    priced: PricedRequest
    offer: Offer
    notes: tuple[Note, ...]
    gets: tuple[str, ...]
    key: str                       # fingerprint of the automatic opening draft, also on versions a person changed


class CannotChange(ValueError):
    """The change makes no sense. The text says why."""


def _notes(lead: ReadyLead, priced: PricedRequest, offer: Offer, gets: Sequence[str]) -> tuple[Note, ...]:
    extra = []
    if lead.paid_in_advance and priced.credit_days:
        extra.append(Note("WARNING: this buyer's last deal with us was advance only"))
    if offer.below_minimum:
        extra.append(Note("below the minimum order of Rs 50,000"))
    return (*extra, *priced.notes, *(Note(f"the buyer gives {g}", f"Condition: {GETS[g]}") for g in gets))


def _price(lead: ReadyLead, tables: PriceTables, days: int) -> PricedRequest:
    page = read_line(lead.product) if lead.product else None
    return price_request(lead.requirement, lead.received_at, lead.state, tables, page, days)


def _fingerprint(lead: ReadyLead, priced: PricedRequest, offer: Offer, notes: Sequence[Note]) -> str:
    facts = {"rules": RULES_VERSION, "priced": asdict(priced), "offer": asdict(offer), "notes": [asdict(n) for n in notes],
             "look_twice": lead.look_twice, "company": lead.company, "city": lead.city}
    return hashlib.sha256(json.dumps(facts, default=str, sort_keys=True).encode()).hexdigest()[:16]


def opening_draft(lead: ReadyLead, tables: PriceTables) -> Draft:
    """The draft the system makes by itself: standard terms, opening price. Raises NoPrice when code cannot price it."""
    priced = _price(lead, tables, DEFAULT_DAYS)
    offer = opening_offer(priced, lead.account)
    notes = _notes(lead, priced, offer, ())
    return Draft(lead, priced, offer, notes, (), _fingerprint(lead, priced, offer, notes))


def changed_draft(lead: ReadyLead, tables: PriceTables, now: "Standing", prices: Sequence[Decimal | None],
                  credit_days: int | None, gets: Sequence[str]) -> Draft:
    """The draft as a person wants it. The price card is worked out again and the guardrail looks at it again.

    prices: one per line, None = leave it. With other credit days a line without a new price goes back to its opening price,
    because every price of the old card was worked out for the old terms.
    """
    days = now.credit_days if credit_days is None else credit_days
    unknown = sorted(set(gets) - set(GETS))
    if unknown:
        raise CannotChange(f"unknown: {', '.join(unknown)}. Possible: {', '.join(GETS)}")
    if len(set(gets)) != len(gets):
        raise CannotChange("the same thing can only be given once")
    if "ADV_100" in gets and days:
        raise CannotChange("100% advance means 0 credit days: add --credit-days 0")
    if "CREDIT_SHORTER" in gets and days >= now.credit_days:
        raise CannotChange(f"shorter credit means fewer than {now.credit_days} days: add --credit-days")
    if any(p is not None and (p <= 0 or p != p.to_integral_value()) for p in prices):
        raise CannotChange("a price is a whole number of rupees above zero")
    priced = _price(lead, tables, days)
    if len(prices) != len(priced.lines):
        raise CannotChange(f"this draft has {len(priced.lines)} lines")
    old = now.prices if days == now.credit_days else tuple(x.card.anchor_price for x in priced.lines)
    new = tuple(o if p is None else p for o, p in zip(old, prices, strict=True))
    if new == now.prices and days == now.credit_days and tuple(gets) == now.gets:
        raise CannotChange("nothing would change")
    offer = make_offer(priced, new, lead.account, ladder(now.approved_values if days == now.credit_days else (), len(gets)))
    return Draft(lead, priced, offer, _notes(lead, priced, offer, gets), tuple(gets), opening_draft(lead, tables).key)


@dataclass(frozen=True)
class Standing:
    """The latest saved version, as far as a change needs to know it."""
    prices: tuple[Decimal, ...]
    credit_days: int
    gets: tuple[str, ...] = ()
    approved_values: tuple[Decimal, ...] = ()      # of approved versions with the same credit days, oldest first


def valid_until(made: date) -> date:
    return made + timedelta(days=VALID_DAYS)


def status(approver: Approver, said: Sequence[tuple[str, str]], until: date, today: date) -> str:
    """said: (role, 'approve' or 'reject') of one version. One no is enough to stop it; a yes is needed from everybody named."""
    if any(what == "reject" for _, what in said):
        return REJECTED
    if set(MUST_SAY_YES[approver]) <= {role for role, what in said if what == "approve"}:
        return APPROVED if today <= until else EXPIRED
    return WAITING if today <= until else EXPIRED
