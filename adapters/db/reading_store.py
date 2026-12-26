"""Save what the LLM answered and what plain code makes of it, so that no lead is paid for twice (step 4.8).

lead_readings     one row per lead and setup, written once and never changed
lead_next_steps   one current row per lead, rewritten only when something in it is different
Table names are never qualified, so tests can run the same code inside a throwaway schema.
"""
import json
from dataclasses import dataclass
from datetime import datetime

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from adapters.indiamart.models import IST
from core.leads.clarify import NextStep
from core.leads.requirement import Extraction, Requirement, Usage

LOCK = 7_301_200          # any fixed number; not the one of the ingest
_STEP = ("setup", "requirement", "next_step", "why", "draft_question", "draft_language", "look_twice", "rules_version")

TOP = """
SELECT l.source, l.source_id, l.received_at, l.message, l.product, l.company, d.priority, d.score,
       r.setup IS NOT NULL AS saved, r.requirement, r.problem
FROM ingest_decisions d
JOIN ingest_leads l USING (source, source_id)
LEFT JOIN lead_readings r ON (r.source, r.source_id, r.setup) = (l.source, l.source_id, %s)
WHERE d.action IN ('shortlist', 'ask_details')
ORDER BY d.priority, d.score DESC, l.received_at DESC, l.source, l.source_id
LIMIT %s
"""
SAVE_READING = """
INSERT INTO lead_readings (source, source_id, setup, requirement, problem, model, prompt_version, tokens_in, tokens_out, cost_usd, seconds)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING
"""
SAVE_STEP = (
    f"INSERT INTO lead_next_steps AS old (source, source_id, {', '.join(_STEP)}) "
    f"VALUES (%(source)s, %(source_id)s, {', '.join(f'%({c})s' for c in _STEP)}) ON CONFLICT (source, source_id) DO UPDATE SET "
    + ", ".join(f"{c} = EXCLUDED.{c}" for c in _STEP) + ", decided_at = clock_timestamp() "
    + f"WHERE ({', '.join('old.' + c for c in _STEP)}) IS DISTINCT FROM ({', '.join('EXCLUDED.' + c for c in _STEP)}) "
    + "RETURNING (xmax = 0) AS new")


@dataclass(frozen=True)
class Lead:
    source: str
    source_id: str
    received_at: datetime
    message: str
    product: str | None
    company: str | None
    priority: str
    saved: bool                          # read before with this setup
    requirement: Requirement | None      # the saved answer
    problem: str | None                  # why there is no usable answer


def only_one_run(conn: Connection) -> bool:
    """False when another run is already reading: two at once would pay for the same leads twice."""
    return conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()[0]


def top_leads(conn: Connection, setup: str, top: int) -> list[Lead]:
    """The leads most worth working on, best first, with the answer saved for this setup if there is one."""
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(TOP, (setup, top)).fetchall()
    return [Lead(r["source"], r["source_id"], r["received_at"].astimezone(IST), r["message"] or "", r["product"], r["company"],
                 r["priority"], r["saved"], _back(r["requirement"]), r["problem"]) for r in rows]


def _back(stored: dict | None) -> Requirement | None:
    """Saved JSON goes through the same strict form as a fresh answer."""
    return None if stored is None else Requirement.model_validate_json(json.dumps(stored))


def save_reading(conn: Connection, lead: Lead, setup: str, got: Extraction | None, problem: str | None = None) -> None:
    u = got.usage if got else Usage(model="none")
    conn.execute(SAVE_READING, (lead.source, lead.source_id, setup, Jsonb(got.requirement.model_dump(mode="json")) if got else None,
                                problem, u.model, u.prompt_version, u.tokens_in, u.tokens_out, u.cost_usd, u.seconds))


def save_step(conn: Connection, lead: Lead, setup: str, read: Requirement, step: NextStep, language: str,
              hints: tuple[str, ...], rules_version: str) -> str:
    """'new', 'changed' or 'same'."""
    row = conn.execute(SAVE_STEP, {
        "source": lead.source, "source_id": lead.source_id, "setup": setup, "requirement": Jsonb(read.model_dump(mode="json")),
        "next_step": step.action, "why": list(step.why), "draft_question": step.draft,
        "draft_language": language if step.draft else None, "look_twice": list(hints), "rules_version": rules_version}).fetchone()
    return "same" if row is None else "new" if row[0] else "changed"
