"""make ingest: pull leads, store them, decide on each one, save the decisions.

Usage:  python -m apps.ingest [--until YYYY-MM-DD]
IndiaMART leads come through the fake API replay (step 3.4). Website-form and
referral enquiries come from the seeded leads_enquiries table, standing in for a
form export (A-30). It all happens in one transaction: it either finishes or
leaves the database as it was. --until pretends today is an earlier day.
"""
import argparse
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from adapters.db import lead_store as store
from adapters.indiamart.fake import FakeIndiaMart
from adapters.indiamart.models import IST
from adapters.indiamart.replay import END, FEED, START, replay
from core.clock import FakeClock
from core.leads.normalise import RawEnquiry, from_indiamart, normalise
from core.leads.pipeline import decide

INDIAMART = "indiamart"
OTHER_CHANNELS = """
SELECT source, source_query_id, received_at, sender_name, sender_mobile_raw, sender_email, sender_company, sender_city_raw,
       sender_state, sender_pincode, product_name, mcat_name, message, raw_json
FROM leads_enquiries WHERE source <> 'indiamart' AND received_at < %s
"""


def indiamart_leads(until: datetime, feed: Path = FEED):
    """(cleaned lead, raw record) pairs and refused records from the replayed API."""
    clock = FakeClock(START)
    report = replay(FakeIndiaMart.from_jsonl(feed, clock), clock, START, until)
    if report.errors:
        raise RuntimeError(f"{len(report.errors)} pulls failed, first: {report.errors[0]}")
    leads = [(normalise(from_indiamart(a.lead)), a.raw) for a in report.accepted if a.lead.query_time < until]
    return leads, [(INDIAMART, qid or "missing", reason) for qid, reason in report.rejected]


def other_leads(conn: psycopg.Connection, until: datetime):
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(OTHER_CHANNELS, (until,)).fetchall()
    return [(normalise(RawEnquiry(
        source=r["source"], source_id=r["source_query_id"], received_at=r["received_at"].astimezone(IST),
        name=r["sender_name"], mobile=r["sender_mobile_raw"], email=r["sender_email"], company=r["sender_company"],
        city=r["sender_city_raw"], state=r["sender_state"], pincode=r["sender_pincode"], product=r["product_name"],
        message=r["message"], category=r["mcat_name"])), r["raw_json"]) for r in rows]


def ingest(conn: psycopg.Connection, leads, refused=()) -> dict:
    """Store leads and decide on every stored lead, inside the caller's transaction."""
    run_id = store.start_run(conn)
    new = store.save_leads(conn, run_id, leads)
    store.save_refused(conn, run_id, refused)
    decisions = decide(store.load_leads(conn), *store.load_reference(conn))
    decided, changed = store.save_decisions(conn, run_id, decisions)
    counts = {"read": len(leads), "new": new, "refused": len(refused), "decided": decided, "changed": changed}
    store.finish_run(conn, run_id, **counts)
    return {**counts, "run_id": run_id, "decisions": decisions}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--until", type=lambda s: datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=IST), default=END)
    until = parser.parse_args(argv).until
    load_dotenv()
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    began = time.perf_counter()
    with psycopg.connect(url) as conn:
        if not conn.execute("SELECT count(*) FROM crm_accounts").fetchone()[0]:
            print("The CRM tables are empty. Run `make seed` first.")
            return 1
        leads, refused = indiamart_leads(until)
        r = ingest(conn, leads + other_leads(conn, until), refused)
    actions = Counter(d.action for d in r["decisions"])
    queue = Counter(d.score.priority for d in r["decisions"] if d.action in ("shortlist", "ask_details"))
    print(f"run {r['run_id']} finished in {time.perf_counter() - began:.1f} s")
    print(f"  leads read {r['read']}, new {r['new']}, already stored {r['read'] - r['new']}, refused {r['refused']}")
    print(f"  decisions new {r['decided']}, changed {r['changed']}, "
          f"unchanged {len(r['decisions']) - r['decided'] - r['changed']}")
    print("  actions: " + ", ".join(f"{a} {n}" for a, n in actions.most_common()))
    print("  to work on: " + ", ".join(f"{p} {queue[p]}" for p in ("P1", "P2", "P3")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
