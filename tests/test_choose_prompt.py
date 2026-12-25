"""Step 4.5: choosing between two prompts, with a fake LLM. No key, no internet, no money."""
import pytest

from adapters.llm.budget import OverBudget
from agents.fake_extractor import FakeExtractor
from agents.requirement_extractor import PROMPT
from core.leads.requirement import ExtractorError, Requirement, RequirementLine
from evals import choose_prompt, llm_answers
from evals.challenge import EXTRA, LOCKED, PRACTICE, WEAK, load
from evals.choose_prompt import Readings, choice, compare

ALL = load(PRACTICE) + load(WEAK) + load(EXTRA)
WRONG_GOODS = Requirement(lines=(RequirementLine(product_type="CAP", grade="316", size_nb_mm=300, quantity=1, unit="kg"),))


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setitem(llm_answers.SavedAnswers.__init__.__kwdefaults__, "committed", tmp_path / "git")
    monkeypatch.setitem(llm_answers.SavedAnswers.__init__.__kwdefaults__, "local", tmp_path / "logs")
    monkeypatch.setattr(choose_prompt, "PROMPT", PROMPT.with_name("requirement_extractor_v2.md"))


class Moody:
    """Right, except for the readings of a message that are listed: {message: {reading: answer}}."""

    def __init__(self, bad=None):
        self._gold, self._bad, self.calls = {e.message: e.gold for e in ALL}, bad or {}, {}

    def extract(self, message, received_at):
        n = self.calls[message] = self.calls.get(message, 0) + 1
        return FakeExtractor({message: self._bad.get(message, {}).get(n, self._gold[message])}).extract(message, received_at)


def text_of(name):
    return next(e.message for e in ALL if e.id == name)


def always(name, answer=None):
    return {text_of(name): {n: answer or Requirement() for n in (1, 2, 3)}}


def compared(old, new):
    said = []
    assert compare(old, new, said.append) == 0
    return "\n".join(said)


def test_a_steady_mistake_and_a_moody_one_look_different():
    old = Moody(always("C06") | {text_of("W07"): {2: Requirement()}})
    text = compared(old, Moody())
    assert "C06  3 then 0" in text and "W07  1 then 0" in text
    assert "fully right 63, 62, 63 of 64, together 188 of 192" in text and "fully right 64, 64, 64 of 64" in text
    assert "1. requirement_extractor_v3 reads at least 3 more fully right: +4, yes" in text
    assert "CHOICE: requirement_extractor_v3." in text


def test_a_small_lead_keeps_the_prompt_in_use():
    text = compared(Moody({text_of("C06"): {1: Requirement(), 2: Requirement()}}), Moody())
    assert "+2, NO" in text and "CHOICE: requirement_extractor_v2." in text


def test_more_right_but_more_dangerous_is_not_better():
    text = compared(Moody(always("C06") | always("C09")), Moody({text_of("C01"): {1: WRONG_GOODS}}))
    assert "+5, yes" in text and "2. requirement_extractor_v3 has no more dangerous details" in text and ", NO" in text
    assert "CHOICE: requirement_extractor_v2." in text


def test_the_limit_itself_is_enough():
    old, new = Readings("v2"), Readings("v3")
    old.right, new.right = [60, 60, 60], [61, 61, 61]
    assert choice(old, new)[0] and choose_prompt.MIN_LEAD == 3 and choose_prompt.READINGS == 3    # changing the rule must break a test
    new.right = [61, 61, 60]
    assert not choice(old, new)[0]


def test_answers_of_the_first_reading_are_reused_and_nothing_is_paid_twice():
    old, new = Moody(), Moody()
    compared(old, new)
    assert set(old.calls.values()) == {3} and len(old.calls) == 64
    compared(None, None)                                             # everything is saved now: no LLM needed


def test_a_refused_answer_counts_as_missed_not_as_dangerous():
    old = Moody(always("X01", ExtractorError("cut off")))
    text = compared(old, Moody())
    assert "X01  3 then 0  answer refused, a person reads it" in text and "wrong 0, invented 0" in text


def test_it_stops_politely_when_the_llm_is_off_or_the_cap_is_reached():
    said = []
    assert compare(None, None, said.append) == 1 and "LLM is switched off" in said[-1]
    full = Moody({text_of("C03"): {1: OverBudget("the cap is reached")}})
    assert compare(full, Moody(), said.append) == 1 and "Finished answers are saved" in said[-1]


def test_the_locked_messages_are_never_read_here():
    old, new = Moody(), Moody()
    text = compared(old, new)
    locked = {e.message for e in load(LOCKED)}
    assert not locked & (set(old.calls) | set(new.calls)) and not any(e.id in text for e in load(LOCKED))


def test_without_a_candidate_the_last_comparison_can_be_repeated(monkeypatch):
    monkeypatch.setattr(choose_prompt, "PROMPT", PROMPT)
    assert [p.stem for p in choose_prompt.pair()] == ["requirement_extractor_v2", "requirement_extractor_v3"]
