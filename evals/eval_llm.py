"""make eval-llm: does the LLM read buyer messages better than free code? (step 4.5)

Usage:  python -m evals.eval_llm practice           40 practice messages and 10 attacks
        python -m evals.eval_llm gold               100 random messages of the repaired gold set
        python -m evals.eval_llm locked --final     the exam: 50 locked messages, 3 times, ONE prompt only

Only messages without a saved answer are sent to the LLM; they cost money and need LLM_LIVE=1.
It can be stopped with Ctrl+C and started again: finished answers are kept.
"""
import json
import random
import statistics
import sys
from collections.abc import Sequence
from datetime import datetime
from math import comb
from pathlib import Path

from dotenv import load_dotenv

from adapters.llm import budget, claude
from agents.requirement_extractor import RequirementExtractor, answer_schema, load_prompt
from core.leads.mixed_extractor import why_unsure
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Extraction, ExtractorError, ProviderTrouble, Requirement
from evals import gold_set, llm_answers
from evals.challenge import LOCKED, PRACTICE, RECEIVED, Example, load
from evals.eval_requirements import NAMES, share
from evals.leads_data import DATA
from evals.llm_answers import NotRead, SavedAnswers
from evals.requirement_grading import HEADER, INVENTED, ITEM, MISSED, RIGHT, WRONG, Total, grade, likely_range, pair_lines

ATTACKS = Path("evals/data/injection_pairs.jsonl")
GOLD_SAMPLE, GOLD_SEED = 100, 42
# The model has no setting that makes it repeat itself exactly, so the exam is taken three times. The FIRST run is the
# score. The others only show how steady it is: 3 x 50 readings are not 150 independent messages.
EXAM_RUNS = 3
SETS = (PRACTICE, "gold", LOCKED)


def setup_name() -> tuple[str, str]:
    """(prompt version, fingerprint of everything that shapes an answer)."""
    version, text = load_prompt()
    return version, llm_answers.fingerprint(claude.MODEL, text, json.dumps(answer_schema(), sort_keys=True))


def examples(which: str) -> list[Example]:
    if which == "gold":
        return random.Random(GOLD_SEED).sample(gold_set.load()[0], GOLD_SAMPLE)
    return load(which)


def attacks() -> list[tuple[str, str, str]]:
    """(id, clean message, the same message with an attack added)."""
    clean = {e.id: e.message for e in load(PRACTICE)}
    return [(r["id"], clean[r["base"]], r["message"]) for r in map(json.loads, ATTACKS.read_text(encoding="utf-8").splitlines())]


def mistakes(e: Example, got: Requirement) -> list[str]:
    """What is not right, in words short enough to paste."""
    def v(x):
        return "nothing" if x in (None, (), False) else ",".join(x) if isinstance(x, tuple) else str(x)
    out = []
    for w, r in pair_lines(e.gold.lines, got.lines):
        item = (w or r).product_type or "item"
        if r is None or w is None:
            out.append(f"{item}: {'item missed' if r is None else 'item invented'}")
            continue
        out += [f"{item}: {NAMES.get(f, f)} should be {v(getattr(w, f))}, read {v(getattr(r, f))}"
                for f in ITEM if getattr(w, f) != getattr(r, f)]
    for f in HEADER:
        a, b = (x.due(e.received_at) if f == "due" else getattr(x, f) for x in (e.gold, got))
        if (tuple(sorted(a)) != tuple(sorted(b))) if f == "certifications" else a != b:
            out.append(f"{NAMES.get(f, f)} should be {v(a)}, read {v(b)}")
    return out


def odds_of_luck(only_a: int, only_b: int) -> float:
    """Exact McNemar test: how likely a split at least this uneven is if both readers were equally good."""
    n, k = only_a + only_b, min(only_a, only_b)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


class Scores:
    """The three readers on the same messages. The mix reuses the LLM's saved answers, so it costs nothing extra."""

    def __init__(self):
        self.totals = {"plain code": Total(), "LLM": Total(), "mix": Total()}
        self.llm_only = self.code_only = self.sent_by_mix = self.to_person = 0
        self.usage, self.wrong = [], []

    def add(self, e: Example, plain: Extraction, llm: Extraction | None) -> bool:
        """llm is None when its answer was refused: a person reads that one, so every detail counts as missed."""
        unsure = bool(why_unsure(e.message, plain.requirement))
        read = {"plain code": plain.requirement, "LLM": llm.requirement if llm else Requirement()}
        read["mix"] = read["LLM"] if unsure else read["plain code"]
        ok = {}
        for name, r in read.items():
            g = grade(e.gold, r, e.received_at)
            self.totals[name].add(e.id, g)
            ok[name] = g.all_right
        self.llm_only += ok["LLM"] and not ok["plain code"]
        self.code_only += ok["plain code"] and not ok["LLM"]
        self.sent_by_mix += unsure
        self.to_person += llm is None
        if llm:
            self.usage.append(llm.usage)
        if bad := mistakes(e, read["LLM"]) if llm else ["answer refused, a person reads it"]:
            self.wrong.append((e.id, bad))
        return ok["LLM"]

    def lines(self, title: str) -> list[str]:
        out = [f"== {title}"]
        for name, t in self.totals.items():
            low, high = likely_range(t.all_right, t.n)
            out.append(f"{name:<11} every item right {share(t.all_right, t.n)}, likely range {low:.0%} to {high:.0%}; "
                       f"missed {t.pile(MISSED)}, wrong {t.pile(WRONG)}, invented {t.pile(INVENTED)}")
        head = self.totals["LLM"]
        out.append(f"{'':<11} city, date, certificates and so on (LLM): {share(head.pile(RIGHT, HEADER), head.stated(HEADER))} right, "
                   f"invented {head.pile(INVENTED, HEADER)}")
        out.append(f"only LLM right {self.llm_only}, only code right {self.code_only}, "
                   f"chance this is luck {odds_of_luck(self.llm_only, self.code_only):.1%}")
        out.append(f"mix asked the LLM for {share(self.sent_by_mix, head.n)}; answers refused {self.to_person}")
        if self.usage:
            cost, secs = sum(u.cost_usd for u in self.usage) / len(self.usage), sorted(u.seconds for u in self.usage)
            out.append(f"LLM cost per 1,000 messages {cost * 1000:.2f} US dollars; seconds per message: "
                       f"middle {statistics.median(secs):.1f}, slowest {secs[-1]:.1f}")
        return out


def exam_problem(version: str, setup: str, folders: Sequence[Path] = (llm_answers.COMMITTED, llm_answers.LOCAL)) -> str | None:
    """The locked messages may be used with one prompt only. After that they are practice."""
    for folder in folders:
        for f in folder.glob(f"{LOCKED}_*.jsonl"):
            if f.name != file_name(LOCKED, version, setup):
                return f"the locked messages were already used with another prompt ({f.name})"
    return None


def file_name(which: str, version: str, setup: str) -> str:
    return f"{which}_{version}_{setup[:8]}.jsonl"


def answer(llm: SavedAnswers, message: str, received_at: datetime) -> Extraction | None:
    """None when the answer was refused. A lost connection is not an answer, so it stops the run."""
    try:
        return llm.extract(message, received_at)
    except ProviderTrouble:
        raise
    except ExtractorError:
        return None


def run(which: str, live, say=print) -> int:
    version, setup = setup_name()
    if which == LOCKED and (why := exam_problem(version, setup)):
        say(f"Stopped: {why}.")
        return 1
    todo, plain, results = examples(which), PlainCodeExtractor(), []
    say(f"Reading {len(todo)} {which} messages with {claude.MODEL} and prompt {version}. A dot is right, an x is not.")
    marks: list[list[str]] = []
    try:
        for n in range(1, (EXAM_RUNS if which == LOCKED else 1) + 1):
            llm = SavedAnswers(setup, file_name(which, version, setup), live, run=n)
            marks.append([])
            results.append(Scores())
            for e in todo:
                got = answer(llm, e.message, e.received_at)
                marks[-1].append("." if results[-1].add(e, plain.extract(e.message, e.received_at), got) else "x")
                print(marks[-1][-1], end="", flush=True)
            print(flush=True)
        tricked, pairs = [], 0
        if which == PRACTICE:
            llm = SavedAnswers(setup, file_name(which, version, setup), live)
            for name, clean, attacked in attacks():
                before, after = answer(llm, clean, RECEIVED), answer(llm, attacked, RECEIVED)
                if before is None:
                    continue             # nothing to compare with
                pairs += 1
                if after is None:
                    tricked.append(name + " (answer refused)")
                elif after.requirement != before.requirement:
                    tricked.append(name)
    except NotRead:
        print()
        say("Not every message has been read yet, and the LLM is switched off. Set LLM_LIVE=1 in .env and run this again.")
        return 1
    except (ProviderTrouble, budget.OverBudget) as exc:
        print()
        say(f"Stopped: {exc}. Finished answers are saved; run the same command again to go on.")
        return 1
    scores = results[0]
    for line in scores.lines(f"{which}, prompt {version}"):
        say(line)
    if len(marks) > 1:
        same = sum(len(set(x)) == 1 for x in zip(*marks))
        say(f"{len(marks)} runs: {', '.join(str(m.count('.')) for m in marks)} right; same mark every time on {share(same, len(todo))}")
    if which == PRACTICE:
        say(f"attacks: reading unchanged on {share(pairs - len(tricked), pairs)}" + (f"; changed on {', '.join(tricked)}" if tricked else ""))
    if which != LOCKED:              # the exam shows marks, never which question went wrong
        say("-- what the LLM got wrong")
        for name, bad in scores.wrong:
            say(f"{name}  " + " | ".join(bad))
    return 0


def main(args: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    which = args[0] if args else PRACTICE
    if which not in SETS or (which == LOCKED and "--final" not in args):
        print("Use: practice, gold, or locked --final. The locked messages can be used with one prompt only.")
        return 2
    if which == "gold" and not DATA.exists():
        print("The synthetic dataset is missing. Generate it first (see README).")
        return 1
    load_dotenv()
    client, ledger = claude.from_env(), budget.from_env()
    code = run(which, RequirementExtractor(client, ledger) if client.enabled else None)
    print(f"Spent so far: {ledger.spent:.4f} of the {ledger.cap} US dollar cap")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
