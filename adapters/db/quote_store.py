"""Save quote drafts and decisions in Postgres. Rows are only added; the database refuses anything else (steps 5.3, 5.4).

Table names are never qualified, so tests can run the same code inside a throwaway schema.
"""
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from adapters.indiamart.models import IST
from core.leads.requirement import Requirement
from core.pricing.approval import Approver
from core.quotes.account import History
from core.quotes.draft import RULES_VERSION, Draft, ReadyLead, Standing, status, valid_until
from core.quotes.price import PriceTables

LOCK = 7_301_300          # not the ones of the ingest and the reading

READY = """
SELECT w.source, w.source_id, w.received_at, w.message, w.product, w.company, w.city, w.state, w.priority, w.requirement, w.look_twice,
       w.account_id, w.repeat_buyer, coalesce(a.key_account, false) AS key_account
FROM lead_worklist w LEFT JOIN crm_accounts a USING (account_id)
WHERE w.next_step = 'ready' AND (%(source)s::text IS NULL OR (w.source, w.source_id) = (%(source)s, %(source_id)s))
ORDER BY w.priority, w.score DESC, w.received_at DESC, w.source, w.source_id
"""


@dataclass(frozen=True)
class Said:
    what: str
    user_id: str
    role: str
    why: str
    detail: str | None
    at: datetime


@dataclass(frozen=True)
class Saved:
    """One stored version with its lines and everything said about it."""
    row: dict
    lines: tuple[dict, ...]
    said: tuple[Said, ...]

    @property
    def ref(self) -> str:
        return f"{self.row['quote_id']}/{self.row['version']}"

    @property
    def approver(self) -> Approver:
        return Approver(self.row["approver"])

    def status(self, today: date) -> str:
        return status(self.approver, [(s.role, s.what) for s in self.said], self.row["valid_until"], today)


def one_at_a_time(conn: Connection) -> None:
    """Two people deciding at the same moment: the second one waits and then sees what the first one did."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))


def _rows(conn: Connection, sql: str, values=None) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, values).fetchall()


def load_tables(conn: Connection) -> tuple[PriceTables, History]:
    """What prices and account facts are made of. Never reads truth_* or eval_* tables."""
    table = lambda name: _rows(conn, f"SELECT * FROM {name}")  # noqa: E731
    return (PriceTables(table("reference_products"), table("reference_cost_components_monthly"), table("reference_freight_zones"),
                        table("reference_price_policies")),
            History(table("o2c_sales_orders"), table("deals_deals")))


def ready_leads(conn: Connection, history: History, source: str | None = None, source_id: str | None = None) -> list[ReadyLead]:
    """Leads whose message is complete, best first. Times come back in IST: the cost month depends on the day in India."""
    out = []
    for r in _rows(conn, READY, {"source": source, "source_id": source_id}):
        at = r["received_at"].astimezone(IST)
        out.append(ReadyLead(r["source"], r["source_id"], at, r["message"] or "", r["product"], r["company"], r["city"], r["state"],
                             r["priority"], Requirement.model_validate_json(json.dumps(r["requirement"])), tuple(r["look_twice"]),
                             history.context(r["account_id"], r["key_account"], r["repeat_buyer"], at),
                             history.paid_in_advance(r["account_id"], at)))
    return out


def latest(conn: Connection, source: str, source_id: str) -> Saved | None:
    row = conn.execute("SELECT quote_id, version FROM quote_latest WHERE (source, source_id) = (%s, %s)", (source, source_id)).fetchone()
    return load(conn, *row) if row else None


def newest_version(conn: Connection, quote_id: str) -> int | None:
    return conn.execute("SELECT max(version) FROM quote_drafts WHERE quote_id = %s", (quote_id,)).fetchone()[0]


def load(conn: Connection, quote_id: str, version: int) -> Saved | None:
    key = (quote_id, version)
    rows = _rows(conn, "SELECT * FROM quote_drafts WHERE (quote_id, version) = (%s, %s)", key)
    if not rows:
        return None
    lines = _rows(conn, "SELECT * FROM quote_draft_lines WHERE (quote_id, version) = (%s, %s) ORDER BY line_no", key)
    said = _rows(conn, "SELECT * FROM quote_decisions WHERE (quote_id, version) = (%s, %s) ORDER BY decision_id", key)
    return Saved(rows[0], tuple(lines), tuple(Said(s["what"], s["user_id"], s["role"], s["why"], s["detail"], s["decided_at"].astimezone(IST))
                                              for s in said))


def all_latest(conn: Connection) -> list[Saved]:
    return [load(conn, *key) for key in conn.execute("SELECT quote_id, version FROM quote_latest ORDER BY quote_id").fetchall()]


def standing(conn: Connection, saved: Saved) -> Standing:
    """What a change starts from: this version, and what was approved before under the same credit days."""
    r = saved.row
    before = [load(conn, r["quote_id"], v) for v in range(1, r["version"] + 1)]
    approved = [Decimal(b.row["offer_value"]) for b in before if b.row["credit_days"] == r["credit_days"]
                and b.row["input_key"] == r["input_key"] and b.status(date.min) == "approved"]
    return Standing(tuple(x["offer_price"] for x in saved.lines), r["credit_days"], tuple(r["gets"]), tuple(approved))


def _insert(table: str, row: dict) -> str:
    return f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join(f'%({c})s' for c in row)})"


def save(conn: Connection, draft: Draft, at: datetime, by: str) -> Saved:
    """Store a draft as the next version of its quote. One quote number for each lead."""
    lead, p, o = draft.lead, draft.priced, draft.offer
    old = latest(conn, lead.source, lead.source_id)
    quote_id = old.row["quote_id"] if old else "QD-{:05d}".format(conn.execute("SELECT nextval('quote_numbers')").fetchone()[0])
    version = old.row["version"] + 1 if old else 1
    row = {"quote_id": quote_id, "version": version, "source": lead.source, "source_id": lead.source_id, "made_at": at, "made_by": by,
           "valid_until": valid_until(at.astimezone(IST).date()), "priced_for": p.priced_for, "cost_month": p.cost_month,
           "deliver_to": p.deliver_to, "credit_days": p.credit_days, "gets": list(draft.gets), "offer_value": o.value,
           "target_value": o.target, "floor_value": o.floor, "cost_value": o.cost, "verdict": o.verdict.value,
           "verdict_reason": o.verdict_reason, "flags": list(o.flags), "approver": o.approver.value, "why_approver": o.why_approver,
           "notes": Jsonb([{"card": n.card, "buyer": n.buyer} for n in draft.notes]),
           "requirement": Jsonb(lead.requirement.model_dump(mode="json")), "look_twice": list(lead.look_twice),
           "input_key": draft.key, "rules_version": RULES_VERSION}
    conn.execute(_insert("quote_drafts", row), row)
    for n, (x, price) in enumerate(zip(p.lines, o.prices, strict=True), 1):
        line = {"quote_id": quote_id, "version": version, "line_no": n, "sku": x.sku, "name": x.name, "hsn": x.hsn, "gst_rate": x.gst_rate,
                "qty": x.qty, "offer_price": price, "floor_price": x.card.floor_price, "target_price": x.card.target_price,
                "anchor_price": x.card.anchor_price, "cost_to_serve": x.card.cost_to_serve, "tier_discount": x.tier_discount,
                "policy_id": x.policy_id, "policy_version": x.policy_version}
        conn.execute(_insert("quote_draft_lines", line), line)
    return load(conn, quote_id, version)


def role_of(conn: Connection, user_id: str) -> tuple[str, str] | None:
    """(role code, name) of a person in our own user list."""
    return conn.execute("SELECT role_code, name FROM crm_users WHERE user_id = %s", (user_id,)).fetchone()


def say(conn: Connection, saved: Saved, what: str, user_id: str, role: str, why: str, at: datetime, detail: str | None = None) -> None:
    row = {"quote_id": saved.row["quote_id"], "version": saved.row["version"], "what": what, "user_id": user_id, "role": role,
           "why": why.strip(), "detail": detail, "decided_at": at}
    conn.execute(_insert("quote_decisions", row), row)
