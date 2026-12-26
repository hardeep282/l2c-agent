"""Step 4.7: the review command. It sends nothing, calls no LLM and leaves the locked messages alone."""
import pytest

from agents.fake_extractor import FakeExtractor
from core.leads.clarify import ASK, PERSON, READY, NextStep
from core.leads.requirement import ExtractorError
from evals import draft_questions as dq
from evals import llm_answers
from evals.challenge import LOCKED, load
from evals.eval_llm import file_name, setup_name


def test_the_practice_messages_get_the_step_their_label_deserves():
    steps = {e.id: s for e, s in dq.from_labels()}
    assert len(steps) == 64 and not set(steps) & {e.id for e in load(LOCKED)}
    assert steps["C21"].asks == ((1, "grade"),) and "304L" in steps["C21"].draft          # rule 7: ask, do not copy the grade
    assert steps["C09"].action == PERSON and steps["X01"].action == PERSON and steps["C01"].action == READY


def test_without_saved_answers_the_second_part_is_skipped(tmp_path, monkeypatch):
    use(tmp_path, monkeypatch)
    assert dq.from_readings(dq.from_labels()) is None


def test_a_reading_that_lost_a_detail_asks_for_it_again(tmp_path, monkeypatch):
    use(tmp_path, monkeypatch)
    answers = {e.message: e.gold for h in dq.HALVES for e in load(h)}
    c06 = next(e for e in load("practice") if e.id == "C06")                               # "do inch elbow": the size is there
    line = c06.gold.lines[0].model_copy(update={"size_nb_mm": None})
    answers[c06.message] = c06.gold.model_copy(update={"lines": (line,)})
    refused = next(e for e in load("practice") if e.id == "C31")
    answers[refused.message] = ExtractorError("cut off")
    version, setup = setup_name()
    for h in dq.HALVES:
        saved = llm_answers.SavedAnswers(setup, file_name(h, version, setup), FakeExtractor(answers))
        for e in load(h):
            try:
                saved.extract(e.message, e.received_at)
            except ExtractorError:
                pass
    got = dq.from_readings(dq.from_labels())
    assert got["n"] == 64 and got["same"] == 62 and [x[0] for x in got["asks_again"]] == ["C06"]
    assert [x[0] for x in got["other"]] == ["C31"] and got["silent"] == []


def test_going_on_although_something_is_missing_is_counted_apart():
    out = {"n": 0, "same": 0, "asks_again": [], "silent": [], "other": []}
    dq.compare("a", NextStep(ASK, asks=((0, "grade"),), draft="x"), NextStep(READY), out)
    assert [x[0] for x in out["silent"]] == ["a"]


@pytest.mark.skipif(not dq.DATA.exists(), reason="needs the synthetic dataset")
def test_every_lead_worth_working_on_gets_one_next_step():
    work = dq.leads()
    assert len(work) == 5083 and sum(s.action == ASK for _, s in work) == 2189
    assert all((s.draft is None) == (s.action != ASK) for _, s in work)
    text = dq.report(dq.from_labels(), work)
    assert "nothing is sent" in text and not any(e.message in text for e in load(LOCKED))


def use(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_answers.SavedAnswers.__init__, "__kwdefaults__",
                        {"run": 1, "committed": tmp_path / "git", "local": tmp_path / "logs"})
