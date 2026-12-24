"""Match an enquiry to an account we already know (step 3.9).

Plain rules, no AI. Keys are tried from the most to the least reliable, and a key
only counts when it points at exactly ONE account: many companies share a name or
an email domain, and joining two strangers is worse than creating a new account.
"""
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, Mapping

from core.leads.normalise import (NormalisedEnquiry, clean_text, email_domain, is_free_mail,
                                  normalise_city, normalise_email, normalise_mobile)

MOBILE, EMAIL, DOMAIN, COMPANY_CITY, NONE = "mobile", "email", "email_domain", "company_city", "none"
_LEGAL = re.compile(r"\b(private|pvt|limited|ltd|llp|co|company|corp|inc|india)\b\.?", re.I)


@dataclass(frozen=True)
class Account:
    account_id: str
    company: str | None
    city: str | None
    state: str | None
    has_gstin: bool
    freight_zone: str | None
    blacklisted: bool
    key_account: bool
    customer_since: date | None


@dataclass(frozen=True)
class Match:
    account: Account | None
    contact_id: str | None
    method: str            # which key decided: mobile, email, email_domain, company_city or none
    ambiguous: bool = False  # a key matched several accounts, so nothing was joined

    @property
    def certain(self) -> bool:
        """Mobile and business email identify a person; the other two only a company."""
        return self.method in (MOBILE, EMAIL)


def company_key(name: object) -> str | None:
    """Company name without legal endings and punctuation: 'ABC Pvt. Ltd' -> 'abc'."""
    text = clean_text(name)
    if text is None:
        return None
    text = re.sub(r"[^a-z0-9]+", " ", _LEGAL.sub(" ", text.lower())).strip()
    return text or None


def _bool(value: object) -> bool:
    return value is True or str(value).strip().lower() in ("true", "t", "1")


def _date(value: object) -> date | None:
    if value in (None, ""):
        return None
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def account_from_row(r: Mapping) -> Account:
    """A crm accounts row, from the CSV or the database."""
    return Account(
        account_id=r["account_id"], company=clean_text(r["company_name"]), city=normalise_city(r["city"])[0],
        state=clean_text(r["state"]), has_gstin=bool(clean_text(r["gstin"])), freight_zone=clean_text(r["freight_zone"]),
        blacklisted=_bool(r["blacklisted"]), key_account=_bool(r["key_account"]), customer_since=_date(r["customer_since"]))


class Crm:
    """Lookup tables over accounts, contacts and past orders."""

    def __init__(self, accounts: Iterable[Mapping], contacts: Iterable[Mapping], orders: Iterable[Mapping] = ()):
        self.accounts = {r["account_id"]: account_from_row(r) for r in accounts}
        self._mobile: dict[str, set] = defaultdict(set)
        self._email: dict[str, set] = defaultdict(set)
        self._domain: dict[str, set] = defaultdict(set)
        self._company: dict[tuple, set] = defaultdict(set)
        self._first_order: dict[str, datetime] = {}
        for c in contacts:
            person = (c["account_id"], c["contact_id"])
            mobile, email = normalise_mobile(c["mobile_e164"]), normalise_email(c["email"])
            if mobile:
                self._mobile[mobile].add(person)
            if email:
                self._email[email].add(person)
                if not is_free_mail(email):
                    self._domain[email_domain(email)].add((c["account_id"], None))
        for a in self.accounts.values():
            if company_key(a.company) and a.city:
                self._company[(company_key(a.company), a.city)].add((a.account_id, None))
        for o in orders:
            placed = o["order_date"] if isinstance(o["order_date"], datetime) else datetime.fromisoformat(o["order_date"])
            known = self._first_order.get(o["account_id"])
            self._first_order[o["account_id"]] = min(placed, known) if known else placed

    def match(self, e: NormalisedEnquiry) -> Match:
        domain = e.email_domain if e.email and not e.free_mail else None
        company = (company_key(e.company), e.city) if company_key(e.company) and e.city else None
        ambiguous = False
        for method, table, key in ((MOBILE, self._mobile, e.mobile), (EMAIL, self._email, e.email),
                                   (DOMAIN, self._domain, domain), (COMPANY_CITY, self._company, company)):
            found = table.get(key, set()) if key else set()
            if len({account for account, _ in found}) == 1:
                account_id, contact_id = next(iter(found))
                return Match(self.accounts[account_id], contact_id if len(found) == 1 else None, method)
            ambiguous |= len(found) > 1
        return Match(None, None, NONE, ambiguous)

    def is_repeat(self, account: Account | None, at: datetime) -> bool:
        """Did this account buy from us BEFORE this moment? Never looks into the future."""
        if account is None:
            return False
        if account.customer_since and account.customer_since < at.date():
            return True
        first = self._first_order.get(account.account_id)
        return first is not None and first < at
