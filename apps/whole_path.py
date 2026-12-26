"""make whole-path: follow one lead from the buyer's words to the quote page (step 5.6).

Usage:  python -m apps.whole_path [QD-00001]
Without a number it takes the first approved draft, or else the first one. It only reads what is saved: no LLM call, no
cost, no decision, nothing sent. Each stage says who does the work: the LLM agent, plain code or a person.
"""
import os
import sys

import psycopg
from dotenv import load_dotenv

from adapters.db import quote_store as store
from adapters.indiamart.models import IST
from apps.quotes import Refused, _today, buyer_quote, find
from core.clock import Clock, SystemClock
from core.leads.clarify import describe
from core.leads.requirement import Requirement
from core.quotes.card import WHO, clean, quoted
from core.quotes.document import taxes
from core.quotes.draft import APPROVED
from core.quotes.money import inr

LLM, CODE, PERSON = "LLM AGENT", "PLAIN CODE", "PERSON"
LEAD = """
SELECT l.received_at, l.message, l.company, l.city, d.interest, d.score, d.priority, d.action, d.repeat_buyer, r.model, r.cost_usd,
       r.requirement, n.requirement, n.next_step
FROM ingest_leads l JOIN ingest_decisions d USING (source, source_id) JOIN lead_next_steps n USING (source, source_id)
JOIN lead_readings r USING (source, source_id, setup)
WHERE (l.source, l.source_id) = (%s, %s)
"""


def pick(conn: psycopg.Connection, clock: Clock) -> store.Saved:
    drafts = store.all_latest(conn)
    if not drafts:
        raise Refused("there are no drafts yet. Run `make quotes` first")
    return next((d for d in drafts if d.status(_today(clock)) == APPROVED), drafts[0])


def items(requirement: dict) -> str:
    return "; ".join(describe(x) or "not our product" for x in Requirement.model_validate(requirement).lines) or "no item"


def path(conn: psycopg.Connection, saved: store.Saved, clock: Clock) -> str:
    r, state = saved.row, saved.status(_today(clock))
    at, message, company, city, interest, score, priority, action, repeat, model, cost, answer, checked, step = conn.execute(
        LEAD, (r["source"], r["source_id"])).fetchone()
    who = f"{model}, {cost:.4f} US dollars, paid once"
    out = [f"THE WHOLE PATH OF {saved.ref}", "",
           _stage(1, CODE, "The lead comes in and is cleaned", [f"{clean(company) or 'no company'}, {at.astimezone(IST):%d %b %Y %H:%M}", *quoted(message or "")]),
           _stage(2, CODE, "Interest and priority", [f"{interest} interest, {score} points, {priority}, {action}{', repeat buyer' if repeat else ''}"]),
           _stage(3, LLM, "The message is read", [items(answer) if answer else "no usable answer", who]),
           _stage(4, CODE, "The answer is checked", [f"{items(checked)}: {step}", *(f"look twice: {h}" for h in r["look_twice"])]),
           _stage(5, CODE, "The price is worked out", [
               *(f"{x['sku']}: offer {inr(x['offer_price'])}, target {inr(x['target_price'])}, floor {inr(x['floor_price'])}" for x in saved.lines),
               f"whole order Rs {inr(r['offer_value'])}, costs of {r['cost_month']}, freight to {r['deliver_to']}, {r['credit_days']} days credit"]),
           _stage(6, CODE, "The price is checked and addressed", [f"{r['verdict']}: {r['verdict_reason']}",
                                                                  f"goes to: {WHO[saved.approver]}, because: {r['why_approver']}"]),
           _stage(7, PERSON, "Somebody decides", [f"{s.user_id} ({s.role}): {s.what}. {clean(s.why)}" for s in saved.said] or ["nobody has decided yet"])]
    if state == APPROVED:
        q = buyer_quote(saved, company, city)
        net = sum(x.amount for x in q.items)
        tax = taxes(q.items, q.deliver_to)
        lines = [f"Rs {inr(net, True)} + {' + '.join(f'{t.name} {inr(t.amount, True)}' for t in tax)} = Rs {inr(net + sum(t.amount for t in tax), True)}",
                 f"write the page: python -m apps.quotes document {r['quote_id']}"]
    else:
        lines = [f"not yet: the draft is {state}"]
    out.append(_stage(8, CODE, "The quote page", lines))
    out.append("No LLM call was made now, and nothing was sent to a buyer.")
    return "\n".join(out)


def _stage(n: int, who: str, title: str, lines: list[str]) -> str:
    return "\n".join([f"{n}. [{who}] {title}", *(f"     {x.strip()}" for x in lines), ""])


def main(argv: list[str] | None = None, clock: Clock | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    clock = clock or SystemClock()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    with psycopg.connect(os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://"), autocommit=True) as conn:
        try:
            print(path(conn, find(conn, argv[0]) if argv else pick(conn, clock), clock))
        except Refused as exc:
            print(f"Not possible: {exc}.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
