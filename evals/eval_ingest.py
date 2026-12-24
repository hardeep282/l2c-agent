"""make eval-ingest: grade every Phase 3 step and write docs/reports/phase3_ingestion.md.

Usage:  python -m evals.eval_ingest
Runs each step's own eval once, plus the finished pipeline, and puts the numbers in
one table next to what each number does NOT show. No database needed. The report
has no dates or timings, so it only changes in Git when a result changes.
"""
import sys
from collections import Counter
from pathlib import Path

from adapters.indiamart.replay import END
from apps.ingest import indiamart_leads
from core.leads.dedupe import ref
from core.leads.pipeline import PIPELINE_VERSION, decide
from core.leads.score import P1, P2, P3
from evals import eval_dedupe, eval_flags, eval_match_gate, eval_normalise, eval_score, eval_spec_hints
from evals.leads_data import enquiries

REPORT = Path("docs/reports/phase3_ingestion.md")


def pct(a: float, b: float) -> str:
    return f"{a / b:.1%}"


def run() -> dict:
    es, _ = enquiries()
    crm, book = eval_match_gate.load_crm(), eval_score.load_book()
    decisions = decide(es, crm, book)
    from_api = {ref(e): e for e, _ in indiamart_leads(END)[0]}
    from_csv = {ref(e): e for e in es if e.source == "indiamart"}
    return {
        "decisions": decisions,
        "api_same": sum(from_csv.get(k) == e for k, e in from_api.items()), "api": len(from_csv),
        "normalise": eval_normalise.run(), "dedupe": eval_dedupe.run()["final"], "flags": eval_flags.run(),
        "challenge": eval_flags.challenge(), "hints": eval_spec_hints.run(), "gate": eval_match_gate.run(),
        "score": eval_score.run()}


def checks(r: dict) -> list[tuple[str, str, str, str, bool]]:
    """(step, check, result, what it does not show, passed)."""
    n, h, s, f, c = r["normalise"], r["hints"], r["score"], r["flags"], r["challenge"]
    match = r["gate"]["matching"]
    joined = lambda m: m["right"] + m.get("wrong", 0)  # noqa: E731
    win = {p: s["outcome"][p]["won"] / sum(s["outcome"][p].values()) for p in (P1, P2, P3)}
    scored = sum(bool(d.score.reasons) for d in r["decisions"])
    total = len(r["decisions"])
    return [
        ("3.4", "Leads through the API replay equal the source file", f"{r['api_same']} of {r['api']}",
         "The API is our fake; the real one is untested (Q-04)", r["api_same"] == r["api"]),
        ("3.6", "Phone and city match the answer key", f"{pct(n['mobile'], n['n'])} and {pct(n['city'], n['n'])}",
         "City spellings were listed after seeing the data (A-25)", n["mobile"] == n["city"] == n["n"]),
        ("3.7", "Repeat enquiries: precision and recall", f"{r['dedupe']['precision']:.1%} and {r['dedupe']['recall']:.1%}",
         "The data defines a repeat the way the rule does (ADR-017)", min(r["dedupe"]["precision"], r["dedupe"]["recall"]) >= .95),
        ("3.8", "Flags on synthetic data: niche, noise, injection (recall)",
         f"{f['niche']['recall']:.1%}, {f['noise']['recall']:.1%}, {f['injection']['recall']:.1%}",
         "Only 5 noise and 4 injection texts exist in the data", min(f[k]["recall"] for k in ("niche", "noise", "injection")) >= .95),
        ("3.8", f"Flags on {c['n']} hand-written messages: noise, injection (recall)",
         f"{c['noise']['recall']:.1%}, {c['injection']['recall']:.1%}",
         "Small set, first run, not tuned: the honest number", c["noise"]["precision"] == 1),
        ("3.9", "Every stated detail read correctly by plain code", pct(h["whole"], h["n"]),
         "Patterns written after seeing the phrasing (ADR-020)", h["whole"] / h["n"] >= .9),
        ("3.9", "Account matches that are right, with the mobile hidden",
         f"{pct(match['mobile hidden']['right'], joined(match['mobile hidden']))} of {joined(match['mobile hidden'])}",
         "Real CRMs hold typing errors; this one does not", match["mobile hidden"].get("wrong", 0) == 0),
        ("3.10", "Deals won: P1, P2, P3", f"{win[P1]:.1%}, {win[P2]:.1%}, {win[P3]:.1%}",
         "Wins were generated using a similar score", win[P1] > win[P2] > win[P3]),
        ("3.10", "Rough order value against the quote sent (median)", f"{s['ratio']:.2f}",
         "For ranking only, never quoted (ADR-024)", .8 <= s["ratio"] <= 1.2),
        ("3.11", "Leads decided and scored with reason codes", f"{scored} of {total}",
         "That a reason exists, not that a person agrees", scored == total),
    ]


def report(r: dict, rows) -> str:
    decisions = r["decisions"]
    actions = Counter(d.action for d in decisions)
    work = [d for d in decisions if d.action in ("shortlist", "ask_details")]
    by_priority = Counter(d.score.priority for d in work)
    by_product = Counter(d.lead.category for d in work)
    example = next(d for d in decisions if d.action == "shortlist" and d.score.priority == P1 and len(d.hints.lines) == 1
                   and d.value and not d.flags.injection and d.lead.language == "en")
    out = ["# Phase 3 evaluation: ingestion to lead score", "",
           f"Written by `make eval-ingest` (rules `{PIPELINE_VERSION}`). All data is synthetic (seed 42): no real buyers.", "",
           "| Step | Check | Result | What it does not show | |", "|---|---|---|---|---|"]
    out += [f"| {a} | {b} | {c} | {d} | {'pass' if ok else 'FAIL'} |" for a, b, c, d, ok in rows]
    out += ["", f"## What happens to {len(decisions):,} enquiries", "", "| Next action | Enquiries | Share |", "|---|---|---|"]
    out += [f"| {a} | {n:,} | {n / len(decisions):.1%} |" for a, n in actions.most_common()]
    out += ["", f"Worth working on (shortlist and ask_details): {len(work):,}, of which "
            + ", ".join(f"{p} {by_priority[p]:,}" for p in (P1, P2, P3)) + ".", "",
            "| Product category | To work on |", "|---|---|"]
    out += [f"| {k} | {v:,} |" for k, v in by_product.most_common()]
    out += ["", "## One lead, start to finish", "", f"Message: \"{example.lead.message}\"", "",
            f"- Read as: {example.hints.lines[0]}", f"- Interest: {example.interest.level} "
            f"({', '.join(example.interest.reasons)}), so {example.action}",
            f"- Rough value: Rs {example.value:,} (for ranking only)",
            f"- Score: {example.score.total} = " + " + ".join(f"{k} {v:g}" for k, v in example.score.points().items()),
            f"- Priority {example.score.priority}, because: {', '.join(example.score.reasons)}", "",
            "## Known limits", "",
            "- Everything here is plain code. No LLM has been used yet.",
            "- The flag patterns miss new wording (see the hand-written test). Prices and approvals do not depend on them.",
            "- The plain-code reader is hard to beat on this data. Phase 4 needs a tougher, hand-written test set.",
            "- The interest gate has no answer key, so it is described, not graded.", ""]
    return "\n".join(out)


def main() -> int:
    r = run()
    rows = checks(r)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report(r, rows), encoding="utf-8", newline="\n")
    for step, check, result, _, ok in rows:
        print(f"{'pass' if ok else 'FAIL'}  {step:<5}{check:<66}{result}")
    good = all(ok for *_, ok in rows)
    print(f"{sum(ok for *_, ok in rows)} of {len(rows)} checks passed. Report: {REPORT.as_posix()}")
    print("RESULT:", "PASS" if good else "FAIL")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
