"""make eval-extract: how well is a buyer's message read? (step 4.2, extended in 4.5)

Usage:  python -m evals.eval_requirements
Grades the plain-code reader on the repaired gold set and on the practice messages, and
writes docs/reports/phase4_baseline.md. No LLM, no database, no internet. The locked
messages are never opened here; this script only says how many there are.
"""
import sys
from collections.abc import Iterable
from pathlib import Path

from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Extractor
from evals import gold_set
from evals.challenge import LOCKED, PRACTICE, Example, load
from evals.leads_data import DATA
from evals.requirement_grading import HEADER, INVENTED, ITEM, MISSED, RIGHT, WRONG, Total, grade, likely_range

REPORT = Path("docs/reports/phase4_baseline.md")
NAMES = {"product_type": "product", "size_nb_mm": "size", "small_end_nb_mm": "reducer small end", "pressure_class": "pressure class",
         "delivery_city": "city", "due": "needed-by date", "certifications": "certificates", "budget_inr_per_pc": "budget",
         "same_as_before": "same as last time"}


def score(reader: Extractor, examples: Iterable[Example]) -> Total:
    t = Total()
    for e in examples:
        t.add(e.id, grade(e.gold, reader.extract(e.message, e.received_at).requirement, e.received_at))
    return t


def share(k: int, n: int) -> str:
    return f"{k} of {n} ({k / n:.0%})" if n else "none"


def summary(t: Total) -> list[str]:
    low, high = likely_range(t.all_right, t.n)
    return [share(t.all_right, t.n), f"{low:.0%} to {high:.0%}", share(t.pile(RIGHT), t.stated()),
            str(t.pile(MISSED)), str(t.pile(WRONG)), share(t.pile(INVENTED), t.not_stated())]


def shown(e: Example) -> str:
    def one(x) -> str:
        parts = [x.product_type or "(no product)", x.grade, x.size_nb_mm and f"{x.size_nb_mm} NB",
                 x.small_end_nb_mm and f"x {x.small_end_nb_mm} NB", x.schedule, x.pressure_class and f"{x.pressure_class}#",
                 x.quantity and f"{x.quantity} {x.unit}"]
        return " ".join(str(p) for p in parts if p)
    g = e.gold
    rest = [g.delivery_city, g.needed_by and f"by {g.needed_by}", g.needed_in_days and f"in {g.needed_in_days} days",
            g.urgent and "urgent", *g.certifications, g.budget_inr_per_pc and f"budget Rs {g.budget_inr_per_pc}/pc",
            g.same_as_before and "same as before"]
    return "<br>".join([one(x) for x in g.lines] or ["(no item)"]) + "".join(f"<br>+ {r}" for r in rest if r)


def report(gold: Total, problems, practice: Total, examples: list[Example], locked: int) -> str:
    out = ["# Phase 4 baseline: the plain-code reader, before any LLM", "",
           "Written by `make eval-extract`. **No LLM has been used.** This is the mark an LLM has to beat.", "",
           "| Messages | Every item exactly right | Likely range (95%) | Stated details right | Missed | Wrong | Invented |",
           "|---|---|---|---|---|---|---|",
           "| " + " | ".join([f"Gold set, repaired ({gold.n}, synthetic)", *summary(gold)]) + " |",
           "| " + " | ".join([f"Practice messages ({practice.n}, written by Claude)", *summary(practice)]) + " |", "",
           "**Missed** means stated but left empty. **Invented** means filled in though the buyer never said it.", "",
           "## What these numbers don't show", "",
           "- **The gold set can't show an LLM winning.** Plain code already reads every item, because its patterns were "
           "written after seeing how the generator phrases enquiries. It can only show an LLM losing.",
           "- **The gold score is partly circular.** Label errors were found by reading the rows where plain code disagreed. "
           "An error that plain code shares would still be hidden.",
           "- **The practice score is unfair to plain code.** Claude wrote these messages knowing what the patterns miss.",
           f"- **The locked messages decide.** {locked} of them, scored once at the end. Claude wrote them too, "
           "not real buyers, so even a win is limited evidence (ADR-031).",
           "- The practice set is small, so the likely range is wide.", "",
           "## Practice messages, detail by detail", "", "| Detail | Stated | Right | Missed | Wrong | Invented |", "|---|---|---|---|---|---|"]
    for f in (*ITEM, *HEADER):
        d = practice.details[f]
        never = "" if f in (*ITEM[:6], "due", "urgent") else " (plain code never tries)"
        out.append(f"| {NAMES.get(f, f)}{never} | {d[RIGHT] + d[MISSED] + d[WRONG]} | {d[RIGHT]} | {d[MISSED]} | {d[WRONG]} | {d[INVENTED]} |")
    out += ["", "## Label errors found in the gold set (A-27, A-31)", "", "| Problem | Count | What was done |", "|---|---|---|",
            f"| The message has no words | {problems['no words']} rows | Left out |",
            f"| Label names a product the message never mentions | {problems['product not in message']} rows | Product removed from the label |",
            f"| Hindi or Odia text states a detail, label is empty | {problems['detail in message, label empty']} details in 4 rows | Label corrected |",
            f"| Label gives a city the message never mentions | {problems['city not in message']} rows | City not graded on this set |",
            f"| Label gives a date the message never mentions | {problems['date not in message']} rows | Date not graded on this set |", "",
            "Every corrected label is in `evals/data/gold_fixes.csv` with its reason.", "",
            "## The practice messages and their labels", "", "Please check these. Rules: [LABELLING.md](../LABELLING.md).", "",
            "| ID | Message | Label | Plain code |", "|---|---|---|---|"]
    failed = set(practice.failed)
    for e in examples:
        text = e.message.replace("|", "\\|").replace("\n", "<br>")
        out.append(f"| {e.id} | {text} | {shown(e)} | {'not right' if e.id in failed else 'items right'} |")
    return "\n".join(out) + "\n"


def main() -> int:
    if not DATA.exists():
        print("The synthetic dataset is missing. Generate it first (see README).")
        return 1
    reader, (gold, problems), practice = PlainCodeExtractor(), gold_set.load(), load(PRACTICE)
    g, p = score(reader, gold), score(reader, practice)
    for name, t in (("gold set, repaired", g), ("practice messages", p)):
        low, high = likely_range(t.all_right, t.n)
        print(f"{name:<20} every item right {share(t.all_right, t.n)}, likely range {low:.0%} to {high:.0%}")
        print(f"{'':<20} details right {share(t.pile(RIGHT), t.stated())}, missed {t.pile(MISSED)}, wrong {t.pile(WRONG)}, "
              f"invented {share(t.pile(INVENTED), t.not_stated())}")
    print(f"locked messages      {len(load(LOCKED))} written, not opened")
    REPORT.write_text(report(g, problems, p, practice, len(load(LOCKED))), encoding="utf-8", newline="\n")
    print(f"Report: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
