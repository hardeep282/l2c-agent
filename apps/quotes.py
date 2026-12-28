"""Quote drafts: make them, look at them, decide about them (steps 5.3 to 5.5). Plain code; a person decides.

Usage (python -m apps.quotes ...):
  make                                          a draft for every ready lead (also: make quotes)
  list                                          what waits for whom       (also: make approvals)
  show QD-00001                                 the approval card
  approve QD-00001/1 --as U-MGR-01 --why "..."  say yes to exactly this version
  reject  QD-00001/1 --as U-MGR-01 --why "..."  say no
  change  QD-00001/1 --as U-MGR-01 --why "..." --price 1=950 --credit-days 45 --get ADV_50
  document QD-00001                             write the quote page of an approved draft

--as is a claim, not a login: the code checks what the role may do, not who is typing (ADR-047).
Nothing here can contact a buyer.
"""
import argparse
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from adapters.db import quote_store as store
from adapters.indiamart.models import IST
from core.clock import Clock, SystemClock
from core.quotes.card import WHO, card, clean
from core.quotes.document import BuyerQuote, QuoteItem, render
from core.quotes.draft import APPROVED, EXPIRED, GETS, MUST_SAY_YES, REPLACED, WAITING, CannotChange, Draft, changed_draft, opening_draft
from core.quotes.money import inr
from core.quotes.offer import NotAllowed
from core.quotes.price import CREDIT_DAYS, NoPrice

SYSTEM = "L2C"
OUT = Path("out/quotes")
_REF = re.compile(r"(?:QD-)?0*(\d{1,9})(?:/(\d{1,6}))?", re.I)


class Refused(ValueError):
    """This is not possible. The text says why, in words the person can act on."""


@dataclass
class Made:
    rows: Counter = field(default_factory=Counter)              # new, changed, renewed, same
    saved: list[tuple[str, store.Saved]] = field(default_factory=list)
    persons: list[tuple[str, str]] = field(default_factory=list)      # (company, why code can't price it)


def make(conn: psycopg.Connection, clock: Clock) -> Made:
    """A draft for each ready lead. Unchanged leads are left alone; a waiting draft that ran out gets a fresh version."""
    out = Made()
    with conn.transaction():
        store.one_at_a_time(conn)
        tables, history = store.load_tables(conn)
        for lead in store.ready_leads(conn, history):
            try:
                draft = opening_draft(lead, tables)
            except NoPrice as exc:
                out.persons.append((lead.company or "no company", str(exc)))
                continue
            old = store.latest(conn, lead.source, lead.source_id)
            what = _what(old, draft, clock)
            saved = old if what == "same" else store.save(conn, draft, clock.now(), SYSTEM)
            out.rows[what] += 1
            out.saved.append((what, saved))
    return out


def _what(old: store.Saved | None, draft: Draft, clock: Clock) -> str:
    if old is None:
        return "new"
    if old.row["input_key"] != draft.key:
        return "changed"
    ran_out = old.status(_today(clock)) == EXPIRED and not any(s.what == "approve" for s in old.said)
    return "renewed" if ran_out else "same"


def _today(clock: Clock):
    return clock.now().astimezone(IST).date()


def find(conn: psycopg.Connection, ref: str, version_needed: bool = False) -> store.Saved:
    m = _REF.fullmatch(ref.strip())
    if not m:
        raise Refused(f"'{ref}' is not a quote number. It looks like QD-00001/1")
    quote_id = f"QD-{int(m[1]):05d}"
    newest = store.newest_version(conn, quote_id)
    if newest is None:
        raise Refused(f"there is no quote {quote_id}")
    if version_needed and not m[2]:
        raise Refused(f"name the version you looked at, for example {quote_id}/{newest}")
    saved = store.load(conn, quote_id, int(m[2] or newest))
    if saved is None:
        raise Refused(f"{quote_id} has no version {m[2]}, the newest is {newest}")
    return saved


def _may_decide(conn: psycopg.Connection, ref: str, user_id: str, why: str, clock: Clock, *, change: bool = False):
    """Every reason to say no, in one place. Returns the version, the role, the lead and the price tables."""
    if len(why.strip()) < 3:
        raise Refused("say why, in a few words")
    who = store.role_of(conn, user_id)
    if who is None:
        raise Refused(f"nobody has the user number {user_id}")
    saved, role = find(conn, ref, version_needed=True), who[0]
    quote_id, version = saved.row["quote_id"], saved.row["version"]
    newest = store.newest_version(conn, quote_id)
    if version != newest:
        raise Refused(f"{saved.ref} is an old version. Look at {quote_id}/{newest} first")
    state = saved.status(_today(clock))
    if state == EXPIRED:
        raise Refused(f"{saved.ref} ran out on {saved.row['valid_until']}. Run `make quotes` for a fresh draft")
    if state != WAITING and not (change and state == APPROVED):
        raise Refused(f"{saved.ref} is already {state}")
    if role not in MUST_SAY_YES[saved.approver]:
        raise Refused(f"{who[1]} ({role}) may not decide this one. It needs: {WHO[saved.approver]}")
    if not change and any(s.role == role and s.what in ("approve", "reject") for s in saved.said):
        raise Refused(f"{role} has already answered. It still needs: {WHO[saved.approver]}")
    tables, history = store.load_tables(conn)
    lead = next(iter(store.ready_leads(conn, history, saved.row["source"], saved.row["source_id"])), None)
    try:
        same = lead is not None and opening_draft(lead, tables).key == saved.row["input_key"]
    except NoPrice:
        same = False
    if not same:
        raise Refused(f"something behind {saved.ref} has changed (the reading, a cost or a policy). Run `make quotes` and look again")
    return saved, role, lead, tables


def decide(conn: psycopg.Connection, what: str, ref: str, user_id: str, why: str, clock: Clock) -> store.Saved:
    """'approve' or 'reject' exactly one version. Saved together with who, why and when."""
    with conn.transaction():
        store.one_at_a_time(conn)
        saved, role, _, _ = _may_decide(conn, ref, user_id, why, clock)
        store.say(conn, saved, what, user_id, role, why, clock.now())
        return store.load(conn, saved.row["quote_id"], saved.row["version"])


def change(conn: psycopg.Connection, ref: str, user_id: str, why: str, clock: Clock, prices: dict[int, Decimal] | None = None,
           credit_days: int | None = None, gets: tuple[str, ...] = ()) -> store.Saved:
    """Another price or other terms: a new version that has to be approved again. A refused price is written down too."""
    refused = None
    with conn.transaction():
        store.one_at_a_time(conn)
        saved, role, lead, tables = _may_decide(conn, ref, user_id, why, clock, change=True)
        n, prices = len(saved.lines), prices or {}
        if wrong := sorted(set(prices) - set(range(1, n + 1))):
            raise Refused(f"there is no line {wrong[0]}, this draft has {n}")
        try:
            draft = changed_draft(lead, tables, store.standing(conn, saved), [prices.get(i) for i in range(1, n + 1)], credit_days, gets)
        except (CannotChange, NoPrice) as exc:
            raise Refused(str(exc)) from exc
        except NotAllowed as exc:
            asked = ", ".join(f"line {i}: Rs {p}" for i, p in sorted(prices.items())) or "no new price"
            store.say(conn, saved, "change_refused", user_id, role, why, clock.now(), f"{exc} (asked: {asked})")
            refused = exc                              # raised after the commit, so that the note about it stays
        else:
            new = store.save(conn, draft, clock.now(), user_id)
            store.say(conn, saved, "change", user_id, role, why, clock.now(), f"new version {new.ref}")
    if refused:
        raise Refused(f"the price check says {refused}")
    return new


def buyer_quote(saved: store.Saved, company: str | None, city: str | None) -> BuyerQuote:
    """Only what a buyer may see leaves this function."""
    r = saved.row
    items = tuple(QuoteItem(x["name"], x["hsn"], x["qty"], x["offer_price"], x["gst_rate"]) for x in saved.lines)
    return BuyerQuote(r["quote_id"], r["version"], r["made_at"].astimezone(IST).date(), r["valid_until"], clean(company) or None,
                      clean(city) or None, r["deliver_to"], r["credit_days"], items, tuple(n["buyer"] for n in r["notes"] if n["buyer"]))


def document(conn: psycopg.Connection, ref: str, clock: Clock, folder: Path = OUT) -> Path:
    """The quote page. Only for an approved, still valid, newest version."""
    saved = find(conn, ref)
    if saved.row["version"] != store.newest_version(conn, saved.row["quote_id"]):
        raise Refused(f"{saved.ref} is an old version")
    state = saved.status(_today(clock))
    if state != APPROVED:
        raise Refused(f"{saved.ref} is {state}. Only an approved draft becomes a quote page")
    company, city = _lead(conn, saved)[2:4]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{saved.row['quote_id']}-v{saved.row['version']}.html"
    path.write_text(render(buyer_quote(saved, company, city)), encoding="utf-8")
    return path


def _lead(conn: psycopg.Connection, saved: store.Saved):
    """(message, received at, company, city)"""
    return conn.execute("SELECT message, received_at, company, city FROM ingest_leads WHERE (source, source_id) = (%s, %s)",
                        (saved.row["source"], saved.row["source_id"])).fetchone()


def show(conn: psycopg.Connection, ref: str, clock: Clock) -> str:
    saved = find(conn, ref)
    message, received, company, _ = _lead(conn, saved)
    newest = store.newest_version(conn, saved.row["quote_id"])
    state = saved.status(_today(clock)) if newest == saved.row["version"] else REPLACED
    text = card(saved.row, saved.lines, state, message or "", company, received.astimezone(IST))
    said = [f"  {s.at:%d %b %Y %H:%M} {s.user_id} ({s.role}): {s.what}. {clean(s.why)}{' [' + s.detail + ']' if s.detail else ''}" for s in saved.said]
    old = [f"This is an old version. The newest is {saved.row['quote_id']}/{newest}."] if state == REPLACED else []
    return "\n".join([text, *(["", "Said so far:", *said] if said else []), *old])


def listing(conn: psycopg.Connection, clock: Clock) -> str:
    drafts = store.all_latest(conn)
    if not drafts:
        return "No drafts yet. Run `make read-leads`, then `make quotes`."
    today, out = _today(clock), [f"{'Quote':<13}{'State':<10}{'Who decides':<27}{'Rs':>11}  Buyer"]
    count = Counter()
    for s in drafts:
        state = s.status(today)
        count[state] += 1
        warn = [m for m, on in (("below minimum", any("minimum order" in n["card"] for n in s.row["notes"])),
                                ("advance only last time", any(n["card"].startswith("WARNING") for n in s.row["notes"])),
                                ("look twice", bool(s.row["look_twice"]))) if on]
        out.append(f"{s.ref:<13}{state:<10}{WHO[s.approver]:<27}{inr(s.row['offer_value']):>11}  "
                   f"{clean(_lead(conn, s)[2]) or 'no company'}{'  [' + ', '.join(warn) + ']' if warn else ''}")
    out.append(", ".join(f"{k} {count[k]}" for k in (WAITING, "approved", "rejected", EXPIRED)))
    return "\n".join(out)


def print_made(r: Made) -> None:
    if not r.saved and not r.persons:
        print("No lead is ready to be priced. Run `make read-leads` first.")
        return
    for what, s in r.saved:
        print(f"{s.ref:<13}{what:<9}{inr(s.row['offer_value']):>11}  {WHO[s.approver]}")
    for company, why in r.persons:
        print(f"a person     {clean(company)}: {why}")
    print(f"drafts: {', '.join(f'{k} {r.rows[k]}' for k in ('new', 'changed', 'renewed', 'same'))}; no price, a person takes over: {len(r.persons)}")
    print("No draft becomes a quote without a person's yes. Nothing was sent.")


def _price(text: str) -> tuple[int, Decimal]:
    """'2=950' is line 2, '950' is line 1."""
    line, _, price = text.rpartition("=")
    try:
        return int(line or 1), Decimal(price)
    except (ValueError, InvalidOperation):
        raise argparse.ArgumentTypeError(f"'{text}': write it as line=price, for example 1=950") from None


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m apps.quotes", description="Quote drafts: make, look, decide.")
    sub = p.add_subparsers(dest="do", required=True)
    sub.add_parser("make")
    sub.add_parser("list")
    for name in ("show", "document"):
        sub.add_parser(name).add_argument("quote")
    for name in ("approve", "reject", "change"):
        x = sub.add_parser(name)
        x.add_argument("quote")
        x.add_argument("--as", dest="user", required=True, help="your user number, for example U-MGR-01")
        x.add_argument("--why", required=True)
        if name == "change":
            x.add_argument("--price", type=_price, action="append", default=[], help="line=price, for example 1=950")
            x.add_argument("--credit-days", type=int, choices=CREDIT_DAYS)
            x.add_argument("--get", action="append", default=[], help=f"what the buyer gives: {', '.join(GETS)}")
    return p


def run(conn: psycopg.Connection, a: argparse.Namespace, clock: Clock) -> None:
    if a.do == "make":
        print_made(make(conn, clock))
    elif a.do == "list":
        print(listing(conn, clock))
    elif a.do == "show":
        print(show(conn, a.quote, clock))
    elif a.do == "document":
        print(f"Written: {document(conn, a.quote, clock)}\nOpen it in your browser. It was not sent to anybody.")
    elif a.do == "change":
        new = change(conn, a.quote, a.user, a.why, clock, dict(a.price), a.credit_days, tuple(a.get))
        print(f"New version {new.ref}: Rs {inr(new.row['offer_value'])}, waits for: {WHO[new.approver]}. The old version stays as it was.")
    else:
        s = decide(conn, a.do, a.quote, a.user, a.why, clock)
        print(f"{s.ref} is {s.status(_today(clock))}. Saved with your name, the reason and the time. Nothing was sent.")


def main(argv: list[str] | None = None, clock: Clock | None = None) -> int:
    a = parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url, autocommit=True) as conn:
        try:
            run(conn, a, clock or SystemClock())
        except Refused as exc:
            print(f"Not possible: {exc}.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
