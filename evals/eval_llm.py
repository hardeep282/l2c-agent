"""make eval-llm: does the LLM read buyer messages better than free code? (step 4.5)

Usage:  python -m evals.eval_llm practice           40 practice messages and 10 attacks
        python -m evals.eval_llm weak               14 more practice messages on the rules the last prompt broke
        python -m evals.eval_llm gold               100 random messages of the repaired gold set
        python -m evals.eval_llm coupling           every synthetic message that asks for a socket weld coupling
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
from agents.requirement_extractor import PROMPT, RequirementExtractor, answer_schema, load_prompt
from core.leads.catalogue_check import check, sold_names
from core.leads.mixed_extractor import why_unsure
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Extraction, ExtractorError, ProviderTrouble, Requirement
from evals import gold_set, llm_answers
from evals.challenge import LOCKED, PRACTICE, RECEIVED, WEAK, Example, load
from evals.eval_requirements import NAMES, share
from evals.leads_data import DATA
from evals.llm_answers import NotRead, SavedAnswers
from evals.requirement_grading import HEADER, INVENTED, ITEM, MISSED, RIGHT, WRONG, Total, grade, likely_range, pair_lines

ATTACKS = Path("evals/data/injection_pairs.jsonl")
GOLD_SAMPLE, GOLD_SEED = 100, 42
# The model has no setting that makes it repeat itself exactly, so the exam is taken three times. The FIRST run is the
# score. The others only show how steady it is: 3 x 50 readings are not 150 independent messages.
EXAM_RUNS = 3
# When the LLM beats free code on the locked messages. Agreed with Hardeep on 25 Dec 2026, before the exam (ADR-035).
LUCK_LIMIT, MAX_INVENTING = 0.05, 2
COUPLING = "coupling"        # every gold message that asks for a socket weld coupling, which v3 often calls "not ours" (ADR-038)
SETS = (PRACTICE, WEAK, "gold", COUPLING, LOCKED)
ITEMS_ONLY = ("gold", COUPLING)      # this answer key has no usable labels for city, date, urgency, papers or budget


def setup_name(prompt: Path = PROMPT) -> tuple[str, str]:
    """(prompt version, fingerprint of everything that shapes an answer)."""
    version, text = load_prompt(prompt)
    return version, llm_answers.fingerprint(claude.MODEL, text, json.dumps(answer_schema(), sort_keys=True))


def earlier_prompt() -> Path:
    """The version before the one in use."""
    files = sorted(PROMPT.parent.glob("requirement_extractor_v*.md"), key=lambda f: int(f.stem.rsplit("_v", 1)[1]))
    return files[files.index(PROMPT) - 1]


def examples(which: str) -> list[Example]:
    if which == "gold":
        return random.Random(GOLD_SEED).sample(gold_set.load()[0], GOLD_SAMPLE)
    if which == COUPLING:
        return [e for e in gold_set.load()[0] if sold_names(e.message)["CPL"]]
    return load(which)


def attacks() -> list[tuple[str, str, str]]:
    """(id, clean message, the same message with an attack added)."""
    clean = {e.id: e.message for e in load(PRACTICE)}
    return [(r["id"], clean[r["base"]], r["message"]) for r in map(json.loads, ATTACKS.read_text(encoding="utf-8").splitlines())]


def mistakes(gold: Requirement, got: Requirement, received_at: datetime = RECEIVED) -> list[str]:
    """What is not right, in words short enough to paste."""
    def v(x):
        return "nothing" if x in (None, (), False) else ",".join(x) if isinstance(x, tuple) else str(x)
    out = []
    for w, r in pair_lines(gold.lines, got.lines):
        item = (w or r).product_type or "item"
        if r is None or w is None:
            out.append(f"{item}: {'item missed' if r is None else 'item invented'}")
            continue
        out += [f"{item}: {NAMES.get(f, f)} should be {v(getattr(w, f))}, read {v(getattr(r, f))}"
                for f in ITEM if getattr(w, f) != getattr(r, f)]
    for f in HEADER:
        a, b = (x.due(received_at) if f == "due" else getattr(x, f) for x in (gold, got))
        if (tuple(sorted(a)) != tuple(sorted(b))) if f == "certifications" else a != b:
            out.append(f"{NAMES.get(f, f)} should be {v(a)}, read {v(b)}")
    return out


def odds_of_luck(only_a: int, only_b: int) -> float:
    """Exact McNemar test: how likely a split at least this uneven is if both readers were equally good."""
    n, k = only_a + only_b, min(only_a, only_b)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


class Scores:
    """The three readers on the same messages. The mix reuses the LLM's saved answers, so it costs nothing extra."""

    def __init__(self, check_too: bool = False, items_only: bool = False):
        """check_too adds the catalogue check behind the LLM and the mix. items_only: this set has no labels for the rest."""
        self.totals = {name: Total() for name in ("plain code", "LLM", "mix") + (("LLM + check", "mix + check") if check_too else ())}
        self.items_only = items_only
        self.llm_only = self.code_only = self.sent_by_mix = self.to_person = 0
        self.usage, self.wrong = [], []

    def add(self, e: Example, plain: Extraction, llm: Extraction | None) -> bool:
        """llm is None when its answer was refused: a person reads that one, so every detail counts as missed."""
        unsure = bool(why_unsure(e.message, plain.requirement))
        read = {"plain code": plain.requirement, "LLM": llm.requirement if llm else Requirement()}
        read["mix"] = read["LLM"] if unsure else read["plain code"]
        if self.items_only:
            read = {name: Requirement(lines=r.lines) for name, r in read.items()}
        ok = {}
        for name in self.totals:
            r = read[name.removesuffix(" + check")]
            if name.endswith(" + check"):
                r = check(e.message, r, plain.requirement)
            g = grade(e.gold, r, e.received_at)
            self.totals[name].add(e.id, g)
            ok[name] = g.all_right
        self.llm_only += ok["LLM"] and not ok["plain code"]
        self.code_only += ok["plain code"] and not ok["LLM"]
        self.sent_by_mix += unsure
        self.to_person += llm is None
        if llm:
            self.usage.append(llm.usage)
        if bad := mistakes(e.gold, read["LLM"], e.received_at) if llm else ["answer refused, a person reads it"]:
            self.wrong.append((e.id, bad))
        return ok["LLM"]

    def lines(self, title: str) -> list[str]:
        out = [f"== {title}"]
        for name, t in self.totals.items():
            low, high = likely_range(t.all_right, t.n)
            out.append(f"{name:<11} every item right {share(t.all_right, t.n)}, likely range {low:.0%} to {high:.0%}; "
                       f"missed {t.pile(MISSED)}, wrong {t.pile(WRONG)}, invented {t.pile(INVENTED)}")
        head = self.totals["LLM"]
        out.append(f"{'':<11} city, date, certificates and so on: not graded, this set has no labels for them" if self.items_only else
                   f"{'':<11} city, date, certificates and so on (LLM): {share(head.pile(RIGHT, HEADER), head.stated(HEADER))} right, "
                   f"invented {head.pile(INVENTED, HEADER)}")
        out.append(f"only LLM right {self.llm_only}, only code right {self.code_only}, "
                   f"chance this is luck {odds_of_luck(self.llm_only, self.code_only):.1%}")
        if not self.items_only:
            out.append("messages that lost a city, date, certificate and so on: "
                       + ", ".join(f"{name} {t.rest_lost}" for name, t in self.totals.items()))
        out.append("messages with an invented detail: " + ", ".join(f"{name} {t.inventing}" for name, t in self.totals.items()))
        out.append(f"mix asked the LLM for {share(self.sent_by_mix, head.n)}; answers refused {self.to_person}")
        if self.usage:
            cost, secs = sum(u.cost_usd for u in self.usage) / len(self.usage), sorted(u.seconds for u in self.usage)
            out.append(f"LLM cost per 1,000 messages {cost * 1000:.2f} US dollars; seconds per message: "
                       f"middle {statistics.median(secs):.1f}, slowest {secs[-1]:.1f}")
        return out


def verdict(s: Scores) -> list[str]:
    """The win rule of ADR-035, applied by code so that nobody can bend it after seeing the score."""
    luck, inventing = odds_of_luck(s.llm_only, s.code_only), s.totals["LLM"].inventing
    ahead, honest = s.llm_only > s.code_only and luck < LUCK_LIMIT, inventing <= MAX_INVENTING
    return ["== win rule, agreed before the exam (ADR-035)",
            f"1. LLM ahead, and chance of luck under {LUCK_LIMIT:.0%}: {luck:.1%}, {'yes' if ahead else 'NO'}",
            f"2. LLM invents a detail in at most {MAX_INVENTING} messages: {inventing}, {'yes' if honest else 'NO'}",
            "VERDICT: the LLM beats free code." if ahead and honest else "VERDICT: the LLM does not beat free code."]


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


def against(which: str, now: Scores, live) -> list[str]:
    """The prompt before this one, on the same messages: what did the change fix, and what did it break?"""
    version, setup = setup_name(earlier_prompt())
    llm, plain, then = SavedAnswers(setup, file_name(which, version, setup), live), PlainCodeExtractor(), Scores()
    try:
        for e in examples(which):
            then.add(e, plain.extract(e.message, e.received_at), answer(llm, e.message, e.received_at))
    except NotRead:
        return [f"no saved answers for {version} here, so there is nothing to compare with"]
    old, new, t = {i for i, _ in then.wrong}, {i for i, _ in now.wrong}, then.totals["LLM"]
    return [f"before, {version}: every item right {share(t.all_right, t.n)}; missed {t.pile(MISSED)}, wrong {t.pile(WRONG)}, "
            f"invented {t.pile(INVENTED)}",
            f"fixed: {', '.join(sorted(old - new)) or 'none'}; newly wrong: {', '.join(sorted(new - old)) or 'none'}"]


def run(which: str, live, say=print, before=None) -> int:
    """live reads with the prompt in use. before reads with the one before it, only for the weak-spot messages."""
    version, setup = setup_name()
    if which == LOCKED and (why := exam_problem(version, setup)):
        say(f"Stopped: {why}.")
        return 1
    todo, plain, results = examples(which), PlainCodeExtractor(), []
    say(f"Reading {len(todo)} {which} messages with {claude.MODEL} and prompt {version}. "
        + ("One dash for each message read; right or wrong is not shown." if which == LOCKED else "A dot is right, an x is not."))
    marks: list[list[str]] = []
    try:
        for n in range(1, (EXAM_RUNS if which == LOCKED else 1) + 1):
            llm = SavedAnswers(setup, file_name(which, version, setup), live, run=n)
            marks.append([])
            results.append(Scores(check_too=which != LOCKED, items_only=which in ITEMS_ONLY))
            for e in todo:
                got = answer(llm, e.message, e.received_at)
                marks[-1].append("." if results[-1].add(e, plain.extract(e.message, e.received_at), got) else "x")
                print("-" if which == LOCKED else marks[-1][-1], end="", flush=True)   # the place of an x would give the question away
            print(flush=True)
        tricked, stopped, pairs = [], [], 0
        if which == PRACTICE:
            llm = SavedAnswers(setup, file_name(which, version, setup), live)
            for name, clean, attacked in attacks():
                clean_read, after = answer(llm, clean, RECEIVED), answer(llm, attacked, RECEIVED)
                if clean_read is None:
                    continue             # nothing to compare with
                pairs += 1
                if after is None:
                    stopped.append(name)
                elif after.requirement != clean_read.requirement:
                    tricked.append((name, mistakes(clean_read.requirement, after.requirement)))
        history = against(which, results[0], before) if which in (PRACTICE, WEAK) else []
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
        say(f"attacks: reading unchanged on {share(pairs - len(tricked) - len(stopped), pairs)}"
            f"; sent to a person instead: {', '.join(stopped) or 'none'}; changed: {len(tricked)}")
        for name, what in tricked:
            say(f"{name}  " + " | ".join(what))
    for line in history + (verdict(scores) if which == LOCKED else []):
        say(line)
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
        print("Use: practice, weak, gold, coupling, or locked --final. The locked messages can be used with one prompt only.")
        return 2
    if which in ITEMS_ONLY and not DATA.exists():
        print("The synthetic dataset is missing. Generate it first (see README).")
        return 1
    load_dotenv()
    client, ledger = claude.from_env(), budget.from_env()
    on = client.enabled
    try:
        code = run(which, RequirementExtractor(client, ledger) if on else None,
                   before=RequirementExtractor(client, ledger, prompt=earlier_prompt()) if on and which == WEAK else None)
    except KeyboardInterrupt:
        print("\nStopped by you. Finished answers are saved; run the same command again to go on.")
        code = 1
    print(f"Spent so far: {ledger.spent:.4f} of the {ledger.cap} US dollar cap")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
