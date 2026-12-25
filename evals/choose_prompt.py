"""make choose-prompt: the last two prompts, every practice message read three times by each (step 4.5, ADR-036).

One reading cannot tell a real mistake from bad luck, because the model may answer differently a second time.
A mistake made three times out of three is real; one made once may not be.
The LLM reads, plain code marks, and the rule below decides. It was written down before anyone saw a result.
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

from dotenv import load_dotenv

from adapters.llm import budget, claude
from agents.requirement_extractor import PROMPT, RequirementExtractor
from core.leads.requirement import ProviderTrouble, Requirement
from evals.challenge import EXTRA, PRACTICE, WEAK, Example, load
from evals.eval_llm import answer, earlier_prompt, file_name, mistakes, setup_name
from evals.llm_answers import NotRead, SavedAnswers
from evals.requirement_grading import HEADER, INVENTED, ITEM, MISSED, WRONG, Total, grade

READINGS = 3
# The newer prompt replaces the one in use only if it reads at least MIN_LEAD more of the readings fully right
# and has no more dangerous details. Dangerous = wrong or invented: both can put the wrong goods in a quote.
MIN_LEAD = 3
RULES = {"carry_trap": "detail not to be copied", "carry_said": "detail said for all", "not_sold": "product not sold",
         "number_words": "number words"}


def pair() -> tuple[Path, Path]:
    """(old, new): the prompt in use against a newer candidate. Without a candidate, the last comparison again, from saved answers."""
    files = sorted(PROMPT.parent.glob("requirement_extractor_v*.md"), key=lambda f: int(f.stem.rsplit("_v", 1)[1]))
    return (PROMPT, files[-1]) if files[-1] != PROMPT else (earlier_prompt(), PROMPT)


class Readings:
    """What one prompt made of all messages, three times each."""

    def __init__(self, version: str):
        self.version, self.total, self.per_rule = version, Total(), defaultdict(Counter)
        self.right: list[int] = []                       # fully right, one number for each round
        self.wrong: dict[str, Counter] = defaultdict(Counter)

    def add(self, e: Example, got: Requirement | None) -> bool:
        """got is None when the answer was refused: a person reads that one, so every detail counts as missed."""
        g = grade(e.gold, got or Requirement(), e.received_at)
        self.total.add(e.id, g)
        what = " | ".join(mistakes(e.gold, got, e.received_at)) if got else "answer refused, a person reads it"
        if what:
            self.wrong[e.id][what] += 1
        for rule in set(e.tags) & set(RULES):
            self.per_rule[rule]["n"] += 1
            self.per_rule[rule]["right"] += g.all_right
        return g.all_right

    def pile(self, name: str) -> int:
        return self.total.pile(name, ITEM + HEADER)

    @property
    def dangerous(self) -> int:
        return self.pile(WRONG) + self.pile(INVENTED)

    def times_wrong(self, name: str) -> int:
        return sum(self.wrong[name].values()) if name in self.wrong else 0


def read(prompt: Path, live, todo: dict[str, list[Example]], say) -> Readings:
    version, setup = setup_name(prompt)
    out = Readings(version)
    for n in range(1, READINGS + 1):
        marks = ""
        print(f"{version} reading {n}: ", end="", flush=True)
        for half, examples in todo.items():
            llm = SavedAnswers(setup, file_name(half, version, setup), live, run=n)
            for e in examples:
                got = answer(llm, e.message, e.received_at)
                marks += "." if out.add(e, got.requirement if got else None) else "x"
                print(marks[-1], end="", flush=True)
        print(flush=True)
        out.right.append(marks.count("."))
    return out


def choice(old: Readings, new: Readings) -> tuple[bool, list[str]]:
    lead = sum(new.right) - sum(old.right)
    ahead, safe = lead >= MIN_LEAD, new.dangerous <= old.dangerous
    return ahead and safe, [
        "== the rule, written before the run (ADR-036)",
        f"1. {new.version} reads at least {MIN_LEAD} more fully right: {lead:+d}, {'yes' if ahead else 'NO'}",
        f"2. {new.version} has no more dangerous details: {new.dangerous} against {old.dangerous}, {'yes' if safe else 'NO'}",
        f"CHOICE: {new.version if ahead and safe else old.version}. The prompt is now frozen for the exam."]


def compare(live_old, live_new, say=print) -> int:
    old_prompt, new_prompt = pair()
    todo = {half: load(half) for half in (PRACTICE, WEAK, EXTRA)}
    n = sum(map(len, todo.values()))
    say(f"Reading {n} practice messages {READINGS} times with each of two prompts. A dot is right, an x is not.")
    try:
        old, new = read(old_prompt, live_old, todo, say), read(new_prompt, live_new, todo, say)
    except NotRead:
        print()
        say("Not every message has been read yet, and the LLM is switched off. Set LLM_LIVE=1 in .env and run this again.")
        return 1
    except (ProviderTrouble, budget.OverBudget) as exc:
        print()
        say(f"Stopped: {exc}. Finished answers are saved; run the same command again to go on.")
        return 1
    for r in (old, new):
        say(f"{r.version}: fully right {', '.join(map(str, r.right))} of {n}, together {sum(r.right)} of {n * READINGS}; "
            f"missed {r.pile(MISSED)}, wrong {r.pile(WRONG)}, invented {r.pile(INVENTED)}")
    say("-- fully right by rule, old prompt then new")
    for rule, words in RULES.items():
        a, b = old.per_rule[rule], new.per_rule[rule]
        say(f"{words}: {a['right']} then {b['right']} of {a['n']}")
    say(f"-- how often each message went wrong, out of {READINGS}, old prompt then new")
    for name in sorted(set(old.wrong) | set(new.wrong)):
        seen = (new.wrong if name in new.wrong else old.wrong)[name].most_common(1)[0][0]
        say(f"{name}  {old.times_wrong(name)} then {new.times_wrong(name)}  {seen}")
    for line in choice(old, new)[1]:
        say(line)
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    load_dotenv()
    client, ledger = claude.from_env(), budget.from_env()
    try:
        code = compare(*(RequirementExtractor(client, ledger, prompt=p) if client.enabled else None for p in pair()))
    except KeyboardInterrupt:
        print("\nStopped by you. Finished answers are saved; run the same command again to go on.")
        code = 1
    print(f"Spent so far: {ledger.spent:.4f} of the {ledger.cap} US dollar cap")
    return code


if __name__ == "__main__":
    sys.exit(main())
