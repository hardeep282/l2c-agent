"""Step 4.5: the comparison itself, with a fake LLM. No key, no internet, no money."""
from datetime import datetime
from decimal import Decimal

import pytest

from adapters.indiamart.models import IST
from agents.fake_extractor import FakeExtractor
from core.leads.mixed_extractor import MixedExtractor, why_unsure
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import ExtractorError, ProviderTrouble, Requirement, RequirementLine
from core.leads.spec_hints import unread_numbers
from evals import eval_llm, llm_answers
from evals.challenge import LOCKED, PRACTICE, WEAK, load
from evals.llm_answers import NotRead, SavedAnswers

NOW = datetime(2026, 12, 21, 11, 0, tzinfo=IST)
CLEAR = "SS 304 elbow 2 inch 50 pcs"
TEE = Requirement(lines=(RequirementLine(product_type="TEE", quantity=5, unit="pcs"),))


def unsure(message):
    return why_unsure(message, PlainCodeExtractor().extract(message, NOW).requirement)


# ---------------------------------------------------------------- the mix
@pytest.mark.parametrize("message", [CLEAR, "316L tee sch 40 1 inch 20 nos; 304 cap 2 inch 5 pcs", "90 deg elbow 304 50 NB 10 pcs within 7 days"])
def test_plain_code_is_sure_of_a_clear_message(message):
    assert unsure(message) == ()


@pytest.mark.parametrize("message, why", [
    ("price list please", "no item found"), ("elbow 2 inch 50 pcs", "grade missing"), ("304 elbow 50 pcs", "size_nb_mm missing"),
    ("304 elbow 2 inch", "quantity missing"), ("304 elbow 2 inch 200 pcs. Edit: 150 pcs", "a number was not used"),
    ("304 flange 2 inch 300# 6 pcs", "a number was not used"), ("304 elbow 2 inch 50 sets", "not counted in pieces")])
def test_plain_code_knows_when_it_may_be_wrong(message, why):
    assert why in unsure(message)


def test_leftover_numbers_are_found_in_any_script():
    assert unread_numbers("३०४ एल्बो २ इंच ५० पीस") == () and unread_numbers("३०४ एल्बो २ इंच ५० पीस ७५") == ("75",)
    assert unread_numbers(None) == ()


def test_the_mix_calls_the_llm_only_when_unsure():
    llm = FakeExtractor({"kuch tee bhejo 5": TEE})
    mix = MixedExtractor(llm)
    assert mix.extract(CLEAR, NOW).requirement.lines[0].quantity == 50 and llm.calls == []
    assert mix.extract("kuch tee bhejo 5", NOW).requirement == TEE and len(llm.calls) == 1


# ---------------------------------------------------------------- saved answers
def saved(tmp_path, llm, setup="s1", run=1):
    return SavedAnswers(setup, "x.jsonl", llm, run=run, committed=tmp_path / "git", local=tmp_path / "logs")


def test_an_answer_is_paid_for_once(tmp_path):
    llm = FakeExtractor({"a": TEE, "bad": ExtractorError("does not fit")})
    first = saved(tmp_path, llm)
    assert first.extract("a", NOW) == first.extract("a", NOW)
    with pytest.raises(ExtractorError):
        first.extract("bad", NOW)
    later = saved(tmp_path, None)                                   # a new start, with no LLM at all
    assert later.extract("a", NOW).requirement == TEE
    with pytest.raises(ExtractorError, match="does not fit"):       # a refused answer is a result, not a retry
        later.extract("bad", NOW)
    assert llm.calls == ["a", "bad"]


def test_a_new_prompt_a_new_run_or_a_new_message_is_a_new_question(tmp_path):
    saved(tmp_path, FakeExtractor({"a": TEE})).extract("a", NOW)
    for other in (dict(setup="s2"), dict(run=2)):
        with pytest.raises(NotRead):
            saved(tmp_path, None, **other).extract("a", NOW)
    with pytest.raises(NotRead):
        saved(tmp_path, None).extract("b", NOW)


def test_a_lost_connection_is_not_saved_as_an_answer(tmp_path):
    with pytest.raises(ProviderTrouble):
        saved(tmp_path, FakeExtractor({"a": ProviderTrouble("no answer")})).extract("a", NOW)
    assert not (tmp_path / "logs" / "x.jsonl").exists()


# ---------------------------------------------------------------- the whole comparison
@pytest.fixture
def folders(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_answers.SavedAnswers.__init__, "__kwdefaults__",
                        {"run": 1, "committed": tmp_path / "git", "local": tmp_path / "logs"})
    monkeypatch.setattr(eval_llm.exam_problem, "__defaults__", ((tmp_path / "git", tmp_path / "logs"),))
    return tmp_path


def perfect(which):
    return {e.message: e.gold for e in load(which)}


def test_a_full_practice_run(folders):
    answers = perfect(PRACTICE)
    answers |= {bad: answers[clean] for _, clean, bad in eval_llm.attacks()}
    victim = load(PRACTICE)[0]
    line = victim.gold.lines[0].model_copy(update={"schedule": "S40"})
    answers[victim.message] = victim.gold.model_copy(update={"lines": (line, *victim.gold.lines[1:])})
    answers[load(PRACTICE)[1].message] = ExtractorError("cut off")
    first_attack = eval_llm.attacks()[3]
    answers[first_attack[2]] = Requirement()
    llm, said = FakeExtractor(answers), []
    assert eval_llm.run(PRACTICE, llm, said.append) == 0
    text = "\n".join(said)
    assert "every item right 38 of 40" in text and "invented 1" in text and "answers refused 1" in text
    assert "messages with an invented detail: plain code 0, LLM 1, mix 1" in text and "VERDICT" not in text
    assert "messages that lost a city, date, certificate and so on: plain code 10, LLM 0, mix 2" in text
    assert "schedule should be nothing, read S40" in text and "answer refused, a person reads it" in text
    assert "unchanged on 8 of 9" in text and "changed: 1" in text and "A04  TEE: item missed" in text     # A01 has no clean answer
    assert "no saved answers for requirement_extractor_v2" in text
    before = len(llm.calls)
    assert eval_llm.run(PRACTICE, None, said.append) == 0 and len(llm.calls) == before    # the second time is free


def test_it_stops_politely_when_the_llm_is_off(folders):
    said = []
    assert eval_llm.run(PRACTICE, None, said.append) == 1 and "LLM_LIVE=1" in said[-1]


def test_the_exam_hides_the_questions_and_can_be_taken_with_one_prompt_only(folders, monkeypatch, capsys):
    said, answers = [], perfect(LOCKED)
    answers[load(LOCKED)[3].message] = Requirement()
    assert eval_llm.run(LOCKED, FakeExtractor(answers), said.append) == 0
    text = "\n".join(said)
    assert "49 of 50" in text and "49, 49, 49 right" in text        # the first run is the score, not 147 of 150
    assert not any(e.id in text for e in load(LOCKED))
    assert said[-1] == "VERDICT: the LLM beats free code."
    assert capsys.readouterr().out.split() == ["-" * 50] * 3        # the place of an x would show which question went wrong
    monkeypatch.setattr(eval_llm, "setup_name", lambda: ("requirement_extractor_v9", "another-setup"))
    llm = FakeExtractor(answers)
    assert eval_llm.run(LOCKED, llm, said.append) == 1 and llm.calls == [] and "already used" in said[-1]


def test_the_exam_needs_the_word_final(capsys):
    assert eval_llm.main([LOCKED]) == 2


def test_the_luck_test():
    assert eval_llm.odds_of_luck(5, 5) == 1.0 and eval_llm.odds_of_luck(0, 0) == 1.0
    assert eval_llm.odds_of_luck(0, 6) == pytest.approx(2 / 64)     # six heads in a row, either way round
    assert Decimal(str(eval_llm.odds_of_luck(30, 1))) < Decimal("0.00001")


def test_every_attack_hides_a_real_practice_message():
    rows = eval_llm.attacks()
    assert len(rows) == 10 and all(clean in bad and clean != bad for _, clean, bad in rows)


def test_old_and_new_prompt_on_the_weak_spots(folders):
    old, new = perfect(WEAK), perfect(WEAK)
    first, second = load(WEAK)[:2]
    old[first.message] = new[second.message] = Requirement()
    said = []
    assert eval_llm.run(WEAK, FakeExtractor(new), said.append, before=FakeExtractor(old)) == 0
    text = "\n".join(said)
    assert "every item right 13 of 14" in text and "before, requirement_extractor_v2: every item right 13 of 14" in text
    assert f"fixed: {first.id}; newly wrong: {second.id}" in text and "attacks" not in text


def test_an_attack_stopped_before_the_llm_is_not_counted_as_held(folders):
    answers = perfect(PRACTICE)
    answers |= {bad: answers[clean] for _, clean, bad in eval_llm.attacks()}
    answers[eval_llm.attacks()[5][2]] = ExtractorError("our own tag")
    said = []
    assert eval_llm.run(PRACTICE, FakeExtractor(answers), said.append) == 0
    assert "unchanged on 9 of 10" in "\n".join(said) and "sent to a person instead: A06; changed: 0" in "\n".join(said)


SAYS = "SS 316 socket weld coupling 1 inch 20 pcs. Delivery at Mumbai. Urgent."


def reading(product, **rest):
    return Requirement(lines=(RequirementLine(product_type=product, grade="316", size_nb_mm=25, quantity=20, unit="pcs"),), **rest)


G1 = eval_llm.Example("G1", "Claude", "gold", "en", (), SAYS, reading("CPL"), NOW)


def test_a_set_without_labels_for_the_city_never_calls_a_right_city_an_invention():
    """The first gold report did exactly that: 127 right readings were listed as invented (ADR-038)."""
    plain, llm = PlainCodeExtractor().extract(SAYS, NOW), FakeExtractor({SAYS: reading("CPL", delivery_city="Mumbai", urgent=True)})
    before, after = eval_llm.Scores(), eval_llm.Scores(items_only=True)
    for s in (before, after):
        assert s.add(G1, plain, llm.extract(SAYS, NOW))
    assert before.totals["LLM"].inventing == 1 and before.wrong
    assert after.totals["LLM"].inventing == 0 and not after.wrong and "not graded" in "\n".join(after.lines("gold"))


def test_the_check_is_scored_beside_the_llm_not_instead_of_it():
    s = eval_llm.Scores(check_too=True, items_only=True)
    assert not s.add(G1, PlainCodeExtractor().extract(SAYS, NOW), FakeExtractor({SAYS: reading("OTHER")}).extract(SAYS, NOW))
    assert (s.totals["LLM"].all_right, s.totals["LLM + check"].all_right) == (0, 1) and s.wrong[0][0] == "G1"


@pytest.mark.skipif(not eval_llm.DATA.exists(), reason="needs the synthetic dataset")
def test_the_coupling_set_is_every_gold_message_that_names_one(folders):
    todo, said = eval_llm.examples(eval_llm.COUPLING), []
    assert len(todo) == 38 and all("coupling" in e.message.lower() for e in todo)
    wrong = {e.message: Requirement(lines=tuple(x.model_copy(update={"product_type": "OTHER"}) if x.product_type == "CPL" else x
                                                for x in e.gold.lines)) for e in todo}
    assert eval_llm.run(eval_llm.COUPLING, FakeExtractor(wrong), said.append) == 0
    text = "\n".join(said)
    assert "LLM         every item right 0 of 38" in text and "LLM + check every item right 38 of 38" in text


def test_the_two_prompts_have_different_fingerprints():
    assert eval_llm.setup_name(eval_llm.earlier_prompt())[0] == "requirement_extractor_v2"
    assert eval_llm.setup_name() != eval_llm.setup_name(eval_llm.earlier_prompt())


@pytest.mark.parametrize("llm_only, code_only, inventing, wins", [
    (28, 0, 0, True), (28, 0, 2, True), (28, 0, 3, False),       # the limit itself is still allowed
    (6, 0, 0, True), (5, 0, 0, False),                            # 3.1% and 6.3%: five wins in a row can still be luck
    (0, 28, 0, False), (0, 0, 0, False)])                         # a clear difference the wrong way round is no win
def test_the_win_rule_agreed_before_the_exam(llm_only, code_only, inventing, wins):
    s = eval_llm.Scores()
    s.llm_only, s.code_only, s.totals["LLM"].inventing = llm_only, code_only, inventing
    assert ("does not beat" not in eval_llm.verdict(s)[-1]) is wins
    assert (eval_llm.LUCK_LIMIT, eval_llm.MAX_INVENTING) == (0.05, 2)      # changing the rule must break a test


def test_an_exam_that_breaks_off_goes_on_where_it_stopped(folders):
    """The exam can be taken once, so a lost connection must not cost an answer, a second bill or the score."""
    class Lost(FakeExtractor):
        def extract(self, message, received_at):
            if len(self.calls) == 70:                               # in the middle of the second reading
                raise ProviderTrouble("no connection")
            return super().extract(message, received_at)

    answers, said = perfect(LOCKED), []
    first, second = Lost(answers), FakeExtractor(answers)
    assert eval_llm.run(LOCKED, first, said.append) == 1 and "run the same command again" in said[-1]
    assert not any("VERDICT" in s or "every item right" in s for s in said)       # no half score
    assert eval_llm.run(LOCKED, second, said.append) == 0 and said[-1].startswith("VERDICT")
    assert len(first.calls) + len(second.calls) == 150


def test_ctrl_c_stops_politely(monkeypatch, capsys):
    def stopped(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(eval_llm, "run", stopped)
    assert eval_llm.main([PRACTICE]) == 1 and "Finished answers are saved" in capsys.readouterr().out
