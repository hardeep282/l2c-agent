"""make draft-questions: what would L2C do next with each message, and what would it ask? (step 4.7)

Usage:  python -m evals.draft_questions
Three parts, all free and without a new LLM call:
  1. the 64 practice messages, from their labels: is the wording good? Hardeep reviews these
  2. the same messages, as the reader of step 4.6 really read them (from the saved LLM answers, if they are here)
  3. every synthetic lead worth working on, read by free code: how often would we have to ask?
Parts 1 and 3 are also written to docs/reports/phase4_questions.md. Nothing is ever sent, and the locked messages are not used.
"""
import random
import sys
from collections import Counter
from pathlib import Path

from core.leads.clarify import ASK, NEEDED, PERSON, READY, NextStep, next_step, reply_language
from core.leads.pipeline import decide
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.reader import READER, chosen_reader
from core.leads.requirement import ExtractorError
from core.leads.spec_hints import read_line
from evals.challenge import EXTRA, PRACTICE, WEAK, load
from evals.eval_llm import file_name, setup_name
from evals.eval_match_gate import load_crm
from evals.eval_score import load_book
from evals.leads_data import DATA, enquiries
from evals.llm_answers import NotRead, SavedAnswers
from evals.report_file import save

REPORT = Path("docs/reports/phase4_questions.md")
HALVES = (PRACTICE, WEAK, EXTRA)
SAMPLES, SEED = 12, 42
NAMES = {"product_type": "product", "size_nb_mm": "size", "grade": "grade", "quantity": "quantity"}


def from_labels() -> list[tuple]:
    return [(e, next_step(e.gold, reply_language(e.message))) for h in HALVES for e in load(h)]


def from_readings(labels: list[tuple]) -> dict | None:
    """The real reader against the labels. None when the saved answers are not on this computer."""
    version, setup = setup_name()
    out = {"n": 0, "same": 0, "asks_again": [], "silent": [], "other": []}
    want = {e.id: step for e, step in labels}
    for half in HALVES:
        reader = chosen_reader(SavedAnswers(setup, file_name(half, version, setup)))
        for e in load(half):
            try:
                got = next_step(reader.extract(e.message, e.received_at).requirement, reply_language(e.message))
            except NotRead:
                return None
            except ExtractorError:
                got = NextStep(PERSON, ("the answer was refused",))
            compare(e.id, want[e.id], got, out)
    return out


def compare(name: str, want: NextStep, got: NextStep, out: dict) -> None:
    out["n"] += 1
    if (got.action, got.draft) == (want.action, want.draft):
        out["same"] += 1
        return
    asked, missing = (Counter(f for _, f in s.asks) for s in (got, want))
    kind = "asks_again" if asked - missing else "silent" if want.action != READY and got.action == READY else "other"
    out[kind].append((name, want, got))


def leads() -> list[tuple]:
    """(lead, next step) for every synthetic lead the gate says is worth working on."""
    es, _ = enquiries()
    plain, out = PlainCodeExtractor(), []
    for d in decide(es, load_crm(), load_book()):
        if d.action in ("shortlist", "ask_details"):
            e = d.lead
            page = read_line(e.product) if e.product else None
            out.append((e, next_step(plain.extract(e.message, e.received_at).requirement, reply_language(e.message), page)))
    return out


def missing_in(step: NextStep) -> str:
    kinds = {f for _, f in step.asks}
    return " + ".join(NAMES[f] for f in NEEDED if f in kinds) or "no item named"


def cell(text: str | None) -> str:
    return (text or "").replace("|", "\\|").replace("\n", "<br>")


def report(labels: list[tuple], work: list[tuple]) -> str:
    n = Counter(s.action for _, s in labels)
    out = ["# Phase 4: what happens after a message is read", "",
           "Written by `make draft-questions`. Plain code, no LLM call. **Every question is a draft: nothing is sent, and L2C has no way to send one.**", "",
           "## Practice messages, from their labels", "",
           f"{len(labels)} messages written by Claude, with the right answers taken from the labels: "
           f"{n[READY]} can be quoted, {n[ASK]} need one question, {n[PERSON]} go to a person. This table is for checking the wording.", "",
           "| ID | Buyer wrote | Next step | Draft question |", "|---|---|---|---|"]
    out += [f"| {e.id} | {cell(e.message)} | {s.action}{': ' + '; '.join(s.why) if s.why else ''} | {cell(s.draft)} |"
            for e, s in labels if s.action != READY]
    if work:
        n, asked = Counter(s.action for _, s in work), [s for _, s in work if s.action == ASK]
        out += ["", "## Synthetic leads worth working on", "",
                f"{len(work):,} leads (seed 42), read by free code, which reads this set without a mistake. Real buyers may leave out more or less.", "",
                "| Next step | Leads | Share |", "|---|---|---|"]
        out += [f"| {a} | {n[a]:,} | {n[a] / len(work):.0%} |" for a in (READY, ASK, PERSON)]
        out += ["", "| What is missing | Questions |", "|---|---|"]
        out += [f"| {k} | {v:,} |" for k, v in Counter(map(missing_in, asked)).most_common()]
        out += ["", f"### {SAMPLES} of them, picked at random", "", "| Buyer wrote | Draft question |", "|---|---|"]
        out += [f"| {cell(e.message)} | {cell(s.draft)} |" for e, s in samples(work)]
    return "\n".join(out) + "\n"


def samples(work: list[tuple]) -> list[tuple]:
    return random.Random(SEED).sample([x for x in work if x[1].action == ASK], SAMPLES)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    labels = from_labels()
    print(f"== 1. drafts for the {len(labels)} practice messages, from their labels")
    for e, s in labels:
        if s.action == ASK:
            print(f"{e.id}  buyer: {e.message}\n     draft: " + s.draft.replace("\n", "\n            "))
    n = Counter(s.action for _, s in labels)
    print(f"quote {n[READY]}, ask {n[ASK]}, person {n[PERSON]}")
    print(f"\n== 2. the same messages as the reader '{READER}' really read them")
    got = from_readings(labels)
    if got is None:
        print("skipped: the saved LLM answers are not on this computer")
    else:
        print(f"same next step and same draft as from the label: {got['same']} of {got['n']}")
        print(f"asks for something the buyer already wrote: {len(got['asks_again'])}; "
              f"goes on although something is missing: {len(got['silent'])}; other differences: {len(got['other'])}")
        for name, want, have in got["asks_again"] + got["silent"] + got["other"]:
            print(f"{name}  should be: {want.draft or want.action}\n     was: {have.draft or have.action}")
    if not DATA.exists():
        print("\n== 3. skipped: the synthetic dataset is missing. Generate it first (see README).")
        return 1
    print("\n== 3. synthetic leads worth working on")
    work = leads()
    n = Counter(s.action for _, s in work)
    print(f"{len(work)} leads: quote {n[READY]}, ask {n[ASK]}, person {n[PERSON]}")
    print("Nothing was sent. " + (f"Report written: {REPORT}" if save(REPORT, report(labels, work)) else f"Report unchanged: {REPORT}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
