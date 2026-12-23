"""Save leads and decisions in Postgres so that running twice changes nothing (step 3.11).

The keys do the work: a lead already stored is skipped, and a decision is only
rewritten when something in it is different. Table names are never qualified, so
tests can run the same code inside a throwaway schema.
"""
from dataclasses import asdict
from typing import Any, Iterable, Mapping

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from adapters.indiamart.models import IST
from core.leads.match import Crm
from core.leads.normalise import NormalisedEnquiry, email_domain, is_free_mail
from core.leads.pipeline import PIPELINE_VERSION, LeadDecision
from core.leads.value import PriceBook

LOCK = 7_301_100   # any fixed number: two ingests at once would both be right, but would waste work
_LEAD = ("source", "source_id", "received_at", "raw", "name", "mobile", "email", "company", "city", "city_known", "state",
         "pincode", "product", "category", "query_type", "message", "script", "language", "first_run_id")
_DECISION = ("source", "source_id", "duplicate_of", "niche", "niche_reason", "noise", "injection", "account_id", "contact_id",
             "match_method", "match_ambiguous", "repeat_buyer", "requirement", "order_value_inr", "interest", "action",
             "gate_reasons", "score", "priority", "score_points", "reason_codes", "rules_version", "run_id")


def _insert(table: str, columns: tuple[str, ...]) -> str:
    return f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(f'%({c})s' for c in columns)})"


SAVE_LEAD = _insert("ingest_leads", _LEAD) + " ON CONFLICT (source, source_id) DO NOTHING RETURNING 1 AS new"
_CONTENT = [c for c in _DECISION if c not in ("source", "source_id", "run_id")]
SAVE_DECISION = (
    _insert("ingest_decisions AS old", _DECISION)
    + " ON CONFLICT (source, source_id) DO UPDATE SET "
    + ", ".join(f"{c} = EXCLUDED.{c}" for c in (*_CONTENT, "run_id")) + ", decided_at = clock_timestamp()"
    + f" WHERE ({', '.join('old.' + c for c in _CONTENT)}) IS DISTINCT FROM ({', '.join('EXCLUDED.' + c for c in _CONTENT)})"
    + " RETURNING (xmax = 0) AS new")   # xmax is 0 only for a freshly inserted row


def _run_many(conn: Connection, sql: str, rows: list[dict]) -> list[bool]:
    """Run one statement per row; returns the `new` flag of every row that was written."""
    written = []
    with conn.cursor() as cur:
        if rows:
            cur.executemany(sql, rows, returning=True)
            while True:
                written += [r[0] for r in cur.fetchall()]
                if not cur.nextset():
                    break
    return written


def start_run(conn: Connection) -> int:
    """Open a run inside the caller's transaction; a second ingest waits here."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK,))
    return conn.execute("INSERT INTO ingest_runs (rules_version) VALUES (%s) RETURNING run_id", (PIPELINE_VERSION,)).fetchone()[0]


def save_leads(conn: Connection, run_id: int, leads: Iterable[tuple[NormalisedEnquiry, Mapping[str, Any]]]) -> int:
    """Store new leads with their raw record; returns how many were new."""
    rows = [{**{c: getattr(e, c) for c in _LEAD if c not in ("raw", "first_run_id")}, "raw": Jsonb(raw), "first_run_id": run_id}
            for e, raw in leads]
    return sum(bool(x) for x in _run_many(conn, SAVE_LEAD, rows))


def save_refused(conn: Connection, run_id: int, refused: Iterable[tuple[str, str, str]]) -> None:
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO ingest_refused (source, source_id, reason, first_run_id) VALUES (%s, %s, %s, %s) "
                        "ON CONFLICT DO NOTHING", [(*r, run_id) for r in refused])


def load_leads(conn: Connection) -> list[NormalisedEnquiry]:
    """Every stored lead, cleaned form. Times come back in IST, because 'which day' and
    'which cost month' depend on the time zone and the database session may be in UTC."""
    columns = [c for c in _LEAD if c not in ("raw", "first_run_id")]
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(f"SELECT {', '.join(columns)} FROM ingest_leads").fetchall()
    return [NormalisedEnquiry(**{**r, "received_at": r["received_at"].astimezone(IST)},
                              email_domain=email_domain(r["email"]), free_mail=is_free_mail(r["email"])) for r in rows]


def load_reference(conn: Connection) -> tuple[Crm, PriceBook]:
    """The CRM and price tables the decisions need. Never reads truth_* or eval_* tables."""
    with conn.cursor(row_factory=dict_row) as cur:
        table = lambda name: cur.execute(f"SELECT * FROM {name}").fetchall()  # noqa: E731
        crm = Crm(table("crm_accounts"), table("crm_contacts"), table("o2c_sales_orders"))
        return crm, PriceBook(table("reference_products"), table("reference_cost_components_monthly"),
                              table("reference_freight_zones"))


def _decision_row(d: LeadDecision, run_id: int) -> dict:
    account = d.match.account
    return {
        "source": d.lead.source, "source_id": d.lead.source_id, "duplicate_of": d.duplicate_of,
        "niche": d.flags.niche, "niche_reason": d.flags.niche_reason, "noise": d.flags.noise,
        "injection": list(d.flags.injection), "account_id": account.account_id if account else None,
        "contact_id": d.match.contact_id, "match_method": d.match.method, "match_ambiguous": d.match.ambiguous,
        "repeat_buyer": d.repeat_buyer, "requirement": Jsonb(asdict(d.hints)), "order_value_inr": d.value,
        "interest": d.interest.level, "action": d.action, "gate_reasons": list(d.interest.reasons),
        "score": d.score.total, "priority": d.score.priority, "score_points": Jsonb(d.score.points()),
        "reason_codes": list(d.score.reasons), "rules_version": PIPELINE_VERSION, "run_id": run_id}


def save_decisions(conn: Connection, run_id: int, decisions: Iterable[LeadDecision]) -> tuple[int, int]:
    """(new, changed). Decisions that came out the same are not touched at all."""
    written = _run_many(conn, SAVE_DECISION, [_decision_row(d, run_id) for d in decisions])
    return sum(written), len(written) - sum(written)


def finish_run(conn: Connection, run_id: int, **counts: int) -> None:
    conn.execute("UPDATE ingest_runs SET finished_at = clock_timestamp(), leads_read = %(read)s, leads_new = %(new)s, "
                 "leads_refused = %(refused)s, decisions_new = %(decided)s, decisions_changed = %(changed)s "
                 "WHERE run_id = %(run_id)s", {**counts, "run_id": run_id})
