"""Step 4.8: every answer is saved the moment it arrives, and no lead is paid for twice.

The database tests run in a throwaway schema that is always rolled back (see test_ingest.py). No key, no internet.
"""
from decimal import Decimal
from types import SimpleNamespace

import psycopg
import pytest

from adapters.db import reading_store as store
from adapters.llm import budget
from agents.fake_extractor import FakeExtractor
from agents.requirement_extractor import RequirementExtractor
from apps import read_leads as app
from apps.ingest import ingest
from apps.read_leads import read_leads
from core.leads.look_twice import look_twice
from core.leads.requirement import ExtractorError, ProviderTrouble, Requirement, RequirementLine
from evals.eval_llm import setup_name
from tests.test_ingest import SQL, conn as ingest_conn, lead, pairs  # noqa: F401  (the fixture is used by name)

SETUP = "llm/v3/abc"
FULL, GAP, MANY = "SS 304 tee 2 inch sch 40 100 nos", "304 tee 2 inch", "tee rate?"


def item(product="TEE", grade="304", size=50, quantity=100, **more):
    return RequirementLine(product_type=product, grade=grade, size_nb_mm=size, quantity=quantity, unit="pcs" if quantity else None, **more)


def req(*lines, **more):
    return Requirement(lines=lines, **more)


ANSWERS = {FULL: req(item(schedule="S40"), delivery_city="Cuttack", certifications=("MTC",)), GAP: req(item(quantity=None))}


@pytest.fixture
def conn(ingest_conn):  # noqa: F811
    for statement in (SQL / "0003_readings.sql").read_text(encoding="utf-8").split(";"):
        if statement.strip():
            ingest_conn.execute(statement)
    ingest(ingest_conn, pairs(lead(1, message=FULL), lead(2, hours=100, message=GAP), lead(3, hours=101, message=GAP),
                              lead(4, hours=300, message="We provide SEO services")))
    return ingest_conn


def rows(conn, sql):
    return conn.execute(sql).fetchall()


def test_each_answer_is_saved_with_its_cost_and_its_next_step(conn):
    r = read_leads(conn, FakeExtractor(ANSWERS), SETUP, 20)
    assert (r.read, r.saved, r.waiting, r.cost) == (2, 0, 0, Decimal("0.0002"))      # lead 3 repeats lead 2, lead 4 is an advert
    assert rows(conn, "SELECT source_id, model, tokens_in, cost_usd, problem FROM lead_readings ORDER BY source_id") == [
        ("1", "fake", 100, Decimal("0.0001"), None), ("2", "fake", 100, Decimal("0.0001"), None)]
    got = dict((i, (step, draft)) for i, step, draft in rows(conn, "SELECT source_id, next_step, draft_question FROM lead_worklist"))
    assert got["1"] == ("ready", None)
    assert got["2"][0] == "ask" and "How many pieces of equal tee 2 inch 304 do you need?" in got["2"][1]
    assert rows(conn, "SELECT requirement ->> 'delivery_city' FROM lead_worklist WHERE source_id = '1'") == [("Cuttack",)]


def test_a_second_run_makes_no_call_and_changes_nothing(conn):
    read_leads(conn, FakeExtractor(ANSWERS), SETUP, 20)
    before = rows(conn, "SELECT * FROM lead_next_steps ORDER BY source_id"), rows(conn, "SELECT * FROM lead_readings ORDER BY source_id")
    llm = FakeExtractor({})                                                          # would fail if it were asked anything
    r = read_leads(conn, llm, SETUP, 20)
    assert llm.calls == [] and (r.read, r.saved, r.cost) == (0, 2, 0) and r.rows == {"same": 2}
    assert before == (rows(conn, "SELECT * FROM lead_next_steps ORDER BY source_id"), rows(conn, "SELECT * FROM lead_readings ORDER BY source_id"))


def test_saved_answers_work_with_the_llm_off_and_unread_leads_wait(conn):
    first = read_leads(conn, FakeExtractor(ANSWERS), SETUP, 1)
    llm = FakeExtractor({})
    r = read_leads(conn, llm, SETUP, 20, llm_on=False)
    assert first.read == 1 and llm.calls == [] and (r.saved, r.waiting) == (1, 1)


def test_a_new_prompt_reads_again_and_keeps_the_old_answer(conn):
    read_leads(conn, FakeExtractor(ANSWERS), SETUP, 20)
    r = read_leads(conn, FakeExtractor({**ANSWERS, GAP: req(item())}), "llm/v4/def", 20)
    assert r.read == 2 and rows(conn, "SELECT count(*) FROM lead_readings") == [(4,)]
    assert rows(conn, "SELECT setup, next_step FROM lead_next_steps WHERE source_id = '2'") == [("llm/v4/def", "ready")]
    assert r.rows == {"changed": 2}


def test_a_changed_rule_needs_no_new_call(conn, monkeypatch):
    read_leads(conn, FakeExtractor(ANSWERS), SETUP, 20)
    monkeypatch.setattr(app, "RULES_VERSION", "phase4-v2")
    llm = FakeExtractor({})
    assert read_leads(conn, llm, SETUP, 20).rows == {"changed": 2} and llm.calls == []


def test_an_answer_that_cannot_be_used_goes_to_a_person_and_is_not_bought_again(conn):
    llm = FakeExtractor({**ANSWERS, FULL: ExtractorError("the LLM stopped early: max_tokens")})
    assert read_leads(conn, llm, SETUP, 20).refused == 1
    step, why, requirement = rows(conn, "SELECT next_step, why, requirement -> 'lines' FROM lead_worklist WHERE source_id = '1'")[0]
    assert step == "person" and "max_tokens" in why[0] and requirement == []
    llm.calls.clear()
    assert read_leads(conn, llm, SETUP, 20).saved == 2 and llm.calls == []


@pytest.mark.parametrize("trouble", [ProviderTrouble("wrong key"), budget.OverBudget("cap reached")])
def test_a_run_that_breaks_keeps_what_was_paid_for_and_carries_on_later(conn, trouble):
    order = [x.message for x in store.top_leads(conn, SETUP, 20)]
    r = read_leads(conn, FakeExtractor({order[0]: ANSWERS[order[0]], order[1]: trouble}), SETUP, 20)
    assert (r.read, r.waiting, r.stopped) == (1, 1, str(trouble)) and rows(conn, "SELECT count(*) FROM lead_readings") == [(1,)]
    later = FakeExtractor(ANSWERS)
    assert read_leads(conn, later, SETUP, 20).read == 1 and later.calls == [order[1]]


def test_the_catalogue_check_and_the_hint_reach_the_work_list(conn):
    message = "316 socket weld coupling 1 inch 20 pcs"
    ingest(conn, pairs(lead(7, hours=900, message=message), lead(8, hours=1200, message="SS 304L tee 2 inch 60 pcs", product="x")))
    llm = FakeExtractor({**ANSWERS, message: req(item("OTHER", "316", 25, 20)), "SS 304L tee 2 inch 60 pcs": req(item(quantity=60))})
    read_leads(conn, llm, SETUP, 20)
    assert rows(conn, "SELECT requirement -> 'lines' -> 0 ->> 'product_type' FROM lead_worklist WHERE source_id = '7'") == [("CPL",)]
    assert rows(conn, "SELECT requirement -> 'lines' -> 0 ->> 'product_type' FROM lead_readings WHERE source_id = '7'") == [("OTHER",)]
    assert rows(conn, "SELECT next_step, look_twice FROM lead_worklist WHERE source_id = '8'") == [
        ("ready", ["item 1 grade: read as 304, free code says 304L"])]


def test_best_leads_come_first_and_only_as_many_as_asked(conn):
    order = store.top_leads(conn, SETUP, 20)
    assert [x.priority for x in order] == sorted(x.priority for x in order) and len(store.top_leads(conn, SETUP, 1)) == 1


@pytest.mark.parametrize("change", ["next_step = 'ready'", "draft_question = NULL", "why = '{}'", "next_step = 'sent'"])
def test_the_database_itself_refuses_a_step_that_makes_no_sense(conn, change):
    read_leads(conn, FakeExtractor(ANSWERS), SETUP, 20)
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(f"UPDATE lead_next_steps SET {change} WHERE source_id = '2'")


def test_two_runs_at_once_are_not_possible(conn):
    other = psycopg.connect(conn.info.dsn, password=conn.info.password)
    try:
        assert store.only_one_run(other) and not store.only_one_run(conn)
    finally:
        other.close()


def test_the_command_says_what_happened(conn, capsys):
    ledger = SimpleNamespace(spent=Decimal("0.4"), cap=Decimal(1))
    app.print_result(read_leads(conn, FakeExtractor(ANSWERS), SETUP, 20), ledger)
    text = capsys.readouterr().out
    assert "read now 2, already saved 0" in text and "ready 1, ask 1, person 0" in text and "No buyer was contacted." in text
    app.print_result(app.Result(), ledger)
    app.print_result(app.Result(waiting=3), ledger)
    app.print_result(app.Result(waiting=3, stopped="wrong key"), ledger)
    text = capsys.readouterr().out
    assert "queue is empty" in text and "LLM is switched off" in text and "Stopped early: wrong key" in text


# ---------------------------------------------------------------- no database needed
def test_what_runs_on_leads_is_exactly_what_sat_the_exam():
    llm = RequirementExtractor(SimpleNamespace(model="claude-haiku-5-5"), ledger=None)
    assert llm.setup == "/".join(setup_name())


def test_hints_only_when_both_readers_say_something_different():
    a, b = item(grade="304"), item(grade="304L")
    assert look_twice(req(a), req(b)) == ("item 1 grade: read as 304, free code says 304L",)
    assert look_twice(req(a), req(a)) == look_twice(req(a), req(item(grade=None))) == look_twice(req(a), req(b, b)) == ()
    assert look_twice(req(item("OTHER")), req(a)) == ()                              # that one goes to a person anyway
    assert "more than we ever quoted" in look_twice(req(item(quantity=50_000)), req())[0]
