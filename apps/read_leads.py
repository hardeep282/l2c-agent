"""make read-leads: read the best leads with the LLM, save every answer, and work out the next step.

Usage:  python -m apps.read_leads [--top 20]
Takes the leads at the top of the work queue (make ingest fills it). A lead that was read before with the same
model, prompt and form is not sent again, so a second run costs nothing. Each answer is saved the moment it
arrives: if the run stops halfway, nothing that was paid for is lost. Questions are saved as drafts. Nothing is sent.
"""
import argparse
import os
import sys
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

import psycopg
from dotenv import load_dotenv

from adapters.db import reading_store as store
from adapters.llm import budget, claude
from agents.requirement_extractor import RequirementExtractor
from core.leads.catalogue_check import check
from core.leads.clarify import ASK, PERSON, READY, NextStep, describe, next_step, reply_language
from core.leads.look_twice import look_twice
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.reader import READER, first_reader
from core.leads.requirement import Extractor, ExtractorError, ProviderTrouble, Requirement
from core.leads.spec_hints import read_line

RULES_VERSION = "phase4-v1"        # raise it when the check, the question or the hints change
TOP = 20


@dataclass
class Result:
    read: int = 0                                   # LLM calls made now
    saved: int = 0                                  # read in an earlier run, not sent again
    refused: int = 0                                # the answer could not be used: a person reads the message
    waiting: int = 0                                # still unread
    cost: Decimal = Decimal(0)
    stopped: str | None = None
    rows: Counter = field(default_factory=Counter)  # next steps written: new, changed, same
    leads: list[tuple] = field(default_factory=list)


def read_leads(conn: psycopg.Connection, llm: Extractor, setup: str, top: int, *, llm_on: bool = True) -> Result:
    """Read what is unread among the top leads and save the next step of each. A small transaction for each answer."""
    out, reader, plain = Result(), first_reader(llm), PlainCodeExtractor()
    for lead in store.top_leads(conn, setup, top):
        read, problem = lead.requirement, lead.problem
        if lead.saved:
            out.saved += 1
        elif out.stopped or not llm_on:
            out.waiting += 1
            continue
        else:
            got = None
            try:
                got = reader.extract(lead.message, lead.received_at)
                read, out.read, out.cost = got.requirement, out.read + 1, out.cost + got.usage.cost_usd
            except (ProviderTrouble, budget.OverBudget) as exc:      # not this lead's fault: stop asking, try again another day
                out.stopped, out.waiting = str(exc), out.waiting + 1
                continue
            except ExtractorError as exc:
                problem, out.refused = str(exc), out.refused + 1
            with conn.transaction():
                store.save_reading(conn, lead, setup, got, problem)
        language = reply_language(lead.message)
        checked, step, hints = work_out(lead, read, problem, language, plain)
        with conn.transaction():
            out.rows[store.save_step(conn, lead, setup, checked, step, language, hints, RULES_VERSION)] += 1
        out.leads.append((lead, checked, step, hints))
    return out


def work_out(lead: store.Lead, read: Requirement | None, problem: str | None, language: str, plain: Extractor):
    """(checked requirement, next step, hints) for one lead. Plain code only, so it can be repeated for free."""
    if read is None:
        return Requirement(), NextStep(PERSON, (f"the LLM gave no usable answer: {problem}",)), ()
    free = plain.extract(lead.message, lead.received_at).requirement
    checked = check(lead.message, read, free)
    page = read_line(lead.product) if lead.product else None
    return checked, next_step(checked, language, page), look_twice(checked, free)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--top", type=int, default=TOP, help="how many leads from the top of the queue (default %(default)s)")
    top = parser.parse_args(argv).top
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    client, ledger = claude.from_env(), budget.from_env()
    llm, before = RequirementExtractor(client, ledger), ledger.spent
    with psycopg.connect(url, autocommit=True) as conn:
        if not store.only_one_run(conn):
            print("Another run is reading leads right now. Try again when it has finished.")
            return 1
        r = read_leads(conn, llm, f"{READER}/{llm.setup}", top, llm_on=client.enabled)
    r.cost = ledger.spent - before           # the ledger also knows what an unusable answer cost
    print_result(r, ledger)
    return 1 if r.stopped else 0


def print_result(r: Result, ledger: budget.Ledger) -> None:
    if not r.leads and not r.waiting:
        print("The work queue is empty. Run `make ingest` first.")
        return
    for lead, read, step, hints in r.leads:
        items = "; ".join(describe(x) or "not our product" for x in read.lines) or "no item named"
        print(f"{lead.priority} {step.action:<6} {lead.company or 'no company':<30.30} {items}")
        for hint in hints:
            print(f"          look twice: {hint}")
    steps = Counter(step.action for _, _, step, _ in r.leads)
    print(f"read now {r.read}, already saved {r.saved}, refused {r.refused}, waiting for the LLM {r.waiting}")
    print(f"next steps: {', '.join(f'{a} {steps[a]}' for a in (READY, ASK, PERSON))} "
          f"({', '.join(f'{k} {r.rows[k]}' for k in ('new', 'changed', 'same'))})")
    print(f"this run cost {r.cost:.4f} US dollars; spent so far {ledger.spent:.4f} of the {ledger.cap} US dollar cap")
    if r.stopped:
        print(f"Stopped early: {r.stopped}. Everything read so far is saved.")
    elif r.waiting:
        print("The LLM is switched off (LLM_LIVE=0), so unread leads wait. Nothing was sent.")
    print("Saved in the database, see the view lead_worklist. No buyer was contacted.")


if __name__ == "__main__":
    sys.exit(main())
