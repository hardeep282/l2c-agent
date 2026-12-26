"""Steps 5.3 to 5.6 with a database: saving, deciding, every refusal, and the whole path.

Everything runs in a throwaway schema that is always rolled back (see test_ingest.py). No LLM, no internet.
"""
import argparse
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from adapters.db import quote_store as store
from adapters.indiamart.models import IST
from agents.fake_extractor import FakeExtractor
from apps import quotes as app
from apps import whole_path
from apps.ingest import ingest
from apps.quotes import Refused, change, decide, document, listing, make, show
from apps.read_leads import read_leads
from core.clock import FakeClock
from core.quotes.card import card
from core.quotes.document import render
from core.quotes.money import inr
from tests.quote_data import BUTT, item, policy, req
from tests.test_ingest import SQL, _create, conn as ingest_conn, lead, pairs  # noqa: F401  (the fixture is used by name)

NOW = datetime(2026, 12, 26, 11, 0, tzinfo=IST)
SMALL, LARGE, HUGE, GAP = (f"SS 304 tee 2 inch sch 40 {n}" for n in ("100 nos", "1500 nos", "9000 nos", "please"))
ANSWERS = {SMALL: req(item()), LARGE: req(item(qty=1500)), HUGE: req(item(qty=9000)), GAP: req(item(qty=None))}
USERS = (("U-MGR-01", "Asha", "manager"), ("U-DIR-01", "Dev", "director"), ("U-FIN-01", "Farah", "finance"), ("U-REP-01", "Ravi", "rep"))


@pytest.fixture
def conn(ingest_conn):  # noqa: F811
    c = ingest_conn
    for statement in (SQL / "0003_readings.sql").read_text(encoding="utf-8").split(";"):
        if statement.strip():
            c.execute(statement)
    c.execute((SQL / "0004_quotes.sql").read_text(encoding="utf-8"))
    for table in ("crm_users", "deals_deals", "reference_price_policies"):
        c.execute(_create(table))
    for user in USERS:
        c.execute("INSERT INTO crm_users (user_id, name, role_code) VALUES (%s, %s, %s)", user)
    p = policy(BUTT)
    c.execute(f"INSERT INTO reference_price_policies ({', '.join(p)}) VALUES ({', '.join(['%s'] * len(p))})", list(p.values()))
    c.execute("UPDATE reference_products SET family = %s, hsn = 730723, gst_rate_pct = 18, indiamart_listing_name = 'SS 304 Tee 2 Inch SCH 40'", (BUTT,))
    c.execute("UPDATE o2c_sales_orders SET order_value_taxable_inr = 1000")
    ingest(c, pairs(lead(1, message=SMALL), lead(2, hours=100, message=LARGE), lead(3, hours=200, message=HUGE), lead(4, hours=300, message=GAP)))
    read_leads(c, FakeExtractor(ANSWERS), "llm/v3/abc", 20)
    return c


@pytest.fixture
def made(conn):
    """Three drafts and their quote numbers by size: small (Sales Manager), large (Director), huge (Director and Finance)."""
    clock = FakeClock(NOW)
    rows = sorted(make(conn, clock).saved, key=lambda x: x[1].row["offer_value"])
    return conn, clock, *(s.row["quote_id"] for _, s in rows)


def later(clock, days):
    clock.sleep(days * 86_400)
    return clock


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def refused(why, *args, **kw):
    with pytest.raises(Refused, match=why):
        (change if kw.pop("change", False) else decide)(*args, **kw)


# ---------------------------------------------------------------- 5.3: saving
def test_a_draft_for_every_ready_lead_and_none_for_the_others(conn):
    r = make(conn, FakeClock(NOW))
    assert r.rows == {"new": 3} and r.persons == [] and count(conn, "quote_draft_lines") == 3
    assert [s.approver.value for _, s in sorted(r.saved, key=lambda x: x[1].row["offer_value"])] == ["SALES_MANAGER", "DIRECTOR", "DIRECTOR_AND_FINANCE"]
    assert {str(s.row["valid_until"]) for _, s in r.saved} == {"2027-01-02"}


def test_a_second_run_changes_nothing(conn):
    make(conn, FakeClock(NOW))
    before = conn.execute("SELECT * FROM quote_drafts ORDER BY quote_id").fetchall()
    assert make(conn, later(FakeClock(NOW), 3)).rows == {"same": 3}
    assert conn.execute("SELECT * FROM quote_drafts ORDER BY quote_id").fetchall() == before


def test_a_new_cost_makes_a_new_version_and_keeps_the_old_one(made):
    conn, clock, small, *_ = made
    conn.execute("UPDATE reference_cost_components_monthly SET material_inr = material_inr + 10")
    assert make(conn, clock).rows == {"changed": 3} and count(conn, "quote_drafts") == 6
    old, new = (store.load(conn, small, v).row["offer_value"] for v in (1, 2))
    assert new > old and "REPLACED" in show(conn, f"{small}/1", clock) and "old version. The newest is" in show(conn, f"{small}/1", clock)


def test_a_waiting_draft_that_ran_out_is_made_again_but_an_answered_one_is_not(made):
    conn, clock, small, large, _ = made
    decide(conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)
    decide(conn, "reject", f"{large}/1", "U-DIR-01", "too risky", clock)
    assert make(conn, later(clock, 8)).rows == {"same": 2, "renewed": 1}


def test_a_lead_code_cannot_price_goes_to_a_person(conn, capsys):
    conn.execute("DELETE FROM reference_price_policies")
    r = make(conn, FakeClock(NOW))
    assert not r.saved and len(r.persons) == 3 and "0 Director's price policies" in r.persons[0][1]
    app.print_made(r)
    assert "a person takes over: 3" in capsys.readouterr().out


@pytest.mark.parametrize("sql", ["UPDATE quote_drafts SET offer_value = 1", "DELETE FROM quote_decisions", "UPDATE quote_draft_lines SET qty = 1",
                                 "TRUNCATE quote_decisions", "UPDATE quote_decisions SET what = 'approve'"])
def test_the_database_refuses_to_change_or_delete_anything(made, sql):
    conn, *_ = made
    with pytest.raises(psycopg.errors.RaiseException, match="only added, never changed"):
        conn.execute(sql)


def test_the_database_itself_refuses_a_low_price_for_the_sales_manager(made):
    conn, _, small, *_ = made
    columns = [c for c in store.load(conn, small, 1).row]
    picked = ", ".join({"version": "9", "offer_value": "floor_value - 1"}.get(c, c) for c in columns)
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(f"INSERT INTO quote_drafts ({', '.join(columns)}) SELECT {picked} FROM quote_drafts WHERE quote_id = %s", (small,))


# ---------------------------------------------------------------- 5.4: deciding
def test_a_yes_is_saved_with_who_why_and_when(made):
    conn, clock, small, *_ = made
    s = decide(conn, "approve", f"{small}/1", "U-MGR-01", " good price ", clock)
    assert s.status(NOW.date()) == "approved" and (s.said[0].user_id, s.said[0].why, s.said[0].at) == ("U-MGR-01", "good price", NOW)
    assert "U-MGR-01 (manager): approve. good price" in show(conn, small, clock)


def test_the_largest_orders_need_two_different_people(made):
    conn, clock, *_, huge = made
    assert decide(conn, "approve", f"{huge}/1", "U-DIR-01", "fine", clock).status(NOW.date()) == "waiting"
    refused("director has already answered", conn, "approve", f"{huge}/1", "U-DIR-01", "again", clock)
    assert decide(conn, "approve", f"{huge}/1", "U-FIN-01", "fine", clock).status(NOW.date()) == "approved"


def test_every_reason_to_refuse_a_decision(made):
    conn, clock, small, large, _ = made
    refused("may not decide this one. It needs: Director", conn, "approve", f"{large}/1", "U-MGR-01", "fine", clock)
    refused("may not decide", conn, "approve", f"{small}/1", "U-REP-01", "fine", clock)
    refused("may not decide", conn, "approve", f"{small}/1", "U-DIR-01", "fine", clock)
    refused("nobody has the user number U-X", conn, "approve", f"{small}/1", "U-X", "fine", clock)
    refused("say why", conn, "approve", f"{small}/1", "U-MGR-01", "  ", clock)
    refused("name the version", conn, "approve", small, "U-MGR-01", "fine", clock)
    refused("no quote QD-99999", conn, "approve", "QD-99999/1", "U-MGR-01", "fine", clock)
    refused("has no version 7", conn, "approve", f"{small}/7", "U-MGR-01", "fine", clock)
    refused("not a quote number", conn, "approve", "abc", "U-MGR-01", "fine", clock)
    assert count(conn, "quote_decisions") == 0
    decide(conn, "reject", f"{small}/1", "U-MGR-01", "no stock", clock)
    refused("already rejected", conn, "approve", f"{small}/1", "U-MGR-01", "changed my mind", clock)
    refused("already rejected", conn, f"{small}/1", "U-MGR-01", "cheaper", clock, {1: Decimal(400)}, change=True)
    refused("ran out on 2027-01-02", conn, "approve", f"{large}/1", "U-DIR-01", "fine", later(clock, 8))


def test_nobody_can_approve_a_draft_when_the_facts_behind_it_have_changed(made):
    conn, clock, small, *_ = made
    conn.execute("UPDATE reference_cost_components_monthly SET material_inr = material_inr + 1")
    refused("something behind", conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)
    conn.execute("DELETE FROM reference_price_policies")                    # no price at all any more
    refused("something behind", conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)


def test_nobody_can_approve_an_order_the_llm_now_reads_differently(made):
    conn, clock, small, *_ = made
    source_id = store.load(conn, small, 1).row["source_id"]
    conn.execute("UPDATE lead_next_steps SET next_step = 'person', why = '{asks for something else}' WHERE source_id = %s", (source_id,))
    refused("something behind", conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)


def test_a_changed_price_is_a_new_version_that_needs_a_new_yes(made):
    conn, clock, small, *_ = made
    line = store.load(conn, small, 1).lines[0]
    decide(conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)
    new = change(conn, f"{small}/1", "U-MGR-01", "he pays half first", clock, {1: line["target_price"] - 1}, None, ("ADV_50", "FLEX_DISPATCH"))
    assert (new.ref, new.row["approver"], new.row["made_by"], new.status(NOW.date())) == (f"{small}/2", "DIRECTOR", "U-MGR-01", "waiting")
    refused("old version", conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)
    refused("needs: Director", conn, "approve", f"{small}/2", "U-MGR-01", "fine", clock)
    assert decide(conn, "approve", f"{small}/2", "U-DIR-01", "fine", clock).status(NOW.date()) == "approved"
    assert make(conn, clock).rows == {"same": 3}                            # the next automatic run leaves a person's version alone


def test_a_refused_price_is_written_down_and_nothing_else_happens(made):
    conn, clock, small, *_ = made
    line = store.load(conn, small, 1).lines[0]
    refused("price check says BLOCK: below floor", conn, f"{small}/1", "U-MGR-01", "he insists", clock, {1: line["floor_price"] - 1}, change=True)
    assert count(conn, "quote_drafts") == 3
    said = store.load(conn, small, 1).said
    assert [s.what for s in said] == ["change_refused"] and "BLOCK" in said[0].detail
    assert decide(conn, "approve", f"{small}/1", "U-MGR-01", "at our price", clock).status(NOW.date()) == "approved"


def test_a_strategic_buyer_below_the_floor_goes_to_the_director(made):
    conn, clock, _, large, _ = made                                         # 1,500 pieces is a bulk order
    line = store.load(conn, large, 1).lines[0]
    new = change(conn, f"{large}/1", "U-DIR-01", "keep the client", clock, {1: line["floor_price"] - 1})
    assert new.row["verdict"] == "ESCALATE" and "bulk_order" in new.row["flags"] and new.approver.value == "DIRECTOR"
    assert "BELOW FLOOR" in show(conn, new.ref, clock)


def test_changes_that_cannot_work(made):
    conn, clock, small, *_ = made
    refused("there is no line 2", conn, f"{small}/1", "U-MGR-01", "cheaper", clock, {2: Decimal(5)}, change=True)
    refused("nothing would change", conn, f"{small}/1", "U-MGR-01", "cheaper", clock, change=True)


def test_hints_and_an_advance_only_past_reach_the_card(conn):
    conn.execute("UPDATE lead_next_steps SET look_twice = '{item 1 grade: read as 304}'")
    conn.execute("INSERT INTO deals_deals (deal_id, account_id, created_at, credit_grade) VALUES ('D1', 'A1', '2025-01-01', 'D')")
    clock = FakeClock(NOW)
    ref = make(conn, clock).saved[0][1].ref
    text = show(conn, ref, clock)
    assert "LOOK TWICE:" in text and "read as 304" in text and "last deal with us was advance only" in text
    assert "look twice" in listing(conn, clock) and "advance only last time" in listing(conn, clock)


# ---------------------------------------------------------------- 5.5: the quote page
def test_the_page_exists_only_for_an_approved_draft_and_shows_no_internal_number(made, tmp_path):
    conn, clock, small, *_ = made
    with pytest.raises(Refused, match="is waiting"):
        document(conn, small, clock, tmp_path)
    decide(conn, "approve", f"{small}/1", "U-MGR-01", "fine-secret-reason", clock)
    page = re.sub(r"<style>.*?</style>", "", document(conn, small, clock, tmp_path).read_text(encoding="utf-8"), flags=re.S)
    saved = store.load(conn, small, 1)
    line, r = saved.lines[0], saved.row
    for secret in (line["floor_price"], line["target_price"], line["cost_to_serve"], r["floor_value"], r["target_value"], r["cost_value"]):
        assert inr(secret, True) not in page and inr(secret) not in page
    for word in ("floor", "target", "margin", "anchor", "minimum order", "risk", "U-MGR-01", "secret", "Asha", line["policy_id"], "bulk"):
        assert word.lower() not in page.lower(), word
    assert "DRAFT" in page and "Kalinga Engineering" in page and inr(line["offer_price"], True) in page
    change(conn, f"{small}/1", "U-MGR-01", "longer credit", clock, credit_days=45)
    for ref, why in ((small, "is waiting"), (f"{small}/1", "old version")):
        with pytest.raises(Refused, match=why):
            document(conn, ref, clock, tmp_path)


def test_a_warning_for_us_is_not_a_remark_for_the_buyer(made):
    conn, _, small, *_ = made
    saved = store.load(conn, small, 1)
    assert any("minimum order" in n["card"] for n in saved.row["notes"])
    assert "minimum" not in render(app.buyer_quote(saved, "x", "y"))


def test_the_card_explains_a_certificate_the_buyer_asked_for(made):
    conn, _, small, *_ = made
    saved = store.load(conn, small, 1)
    row = {**saved.row, "requirement": {**saved.row["requirement"], "certifications": ["TPI", "OTHER"]}}
    text = card(row, saved.lines, "waiting", "TPI required", "x", NOW)
    assert "Also asked for: TPI, third-party inspection: an independent company" in text and "Also asked for: another certificate" in text
    assert "Also asked for" not in card(saved.row, saved.lines, "waiting", "", "x", NOW)


# ---------------------------------------------------------------- the commands
def run(conn, clock, *args):
    app.run(conn, app.parser().parse_args(args), clock)


def test_the_commands_say_what_happened(made, capsys, tmp_path, monkeypatch):
    conn, clock, small, large, huge = made
    monkeypatch.setattr(app, "OUT", tmp_path)
    monkeypatch.setattr(app.document, "__defaults__", (tmp_path,))
    run(conn, clock, "make")
    run(conn, clock, "list")
    run(conn, clock, "show", small)
    run(conn, clock, "change", f"{small}/1", "--as", "U-MGR-01", "--why", "longer", "--credit-days", "45")
    run(conn, clock, "approve", f"{small}/2", "--as", "U-MGR-01", "--why", "fine")
    run(conn, clock, "document", small)
    run(conn, clock, "list")
    text = capsys.readouterr().out
    for words in ("new 0, changed 0, renewed 0, same 3", "waiting 3, approved 0", "[below minimum]", "The buyer wrote:", "  | SS 304 tee",
                  f"New version {small}/2", "is approved", "Open it in your browser", "waiting 2, approved 1"):
        assert words in text, words


def test_prices_on_the_command_line():
    assert app._price("2=950") == (2, Decimal(950)) and app._price("950") == (1, Decimal(950))
    with pytest.raises(argparse.ArgumentTypeError, match="line=price"):
        app._price("cheap")


def test_empty_tables_give_a_hint_and_not_an_error(conn, capsys):
    assert "No drafts yet" in listing(conn, FakeClock(NOW))
    with pytest.raises(Refused, match="no drafts yet"):
        whole_path.pick(conn, FakeClock(NOW))
    conn.execute("DELETE FROM lead_next_steps")
    app.print_made(make(conn, FakeClock(NOW)))
    assert "No lead is ready" in capsys.readouterr().out


class SameConnection:
    """Lets main() run inside the test's own transaction."""

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, *_):
        return False


def test_main_ends_with_an_error_code_when_something_is_not_possible(made, capsys, monkeypatch):
    conn, clock, small, *_ = made
    for module in (app, whole_path):
        monkeypatch.setattr(module.psycopg, "connect", lambda *a, **k: SameConnection(conn))
    assert app.main(["show", small], clock) == 0 and app.main(["show", "nonsense"], clock) == 1
    assert whole_path.main([], clock) == 0 and whole_path.main(["nonsense"], clock) == 1
    assert "Not possible: 'nonsense' is not a quote number" in capsys.readouterr().out


# ---------------------------------------------------------------- 5.6: the whole path
def test_the_whole_path_names_who_does_the_work(made):
    conn, clock, small, *_ = made
    before = whole_path.path(conn, store.load(conn, small, 1), clock)
    assert before.count("[LLM AGENT]") == 1 and before.count("[PERSON]") == 1 and "not yet: the draft is waiting" in before
    decide(conn, "approve", f"{small}/1", "U-MGR-01", "fine", clock)
    assert whole_path.pick(conn, clock).row["quote_id"] == small            # an approved one is taken first
    after = whole_path.path(conn, store.load(conn, small, 1), clock)
    assert "U-MGR-01 (manager): approve. fine" in after and "CGST" in after and "nothing was sent" in after


def test_nothing_in_the_quote_code_can_contact_anybody():
    for path in (*Path("core/quotes").glob("*.py"), Path("apps/quotes.py"), Path("apps/whole_path.py"), Path("adapters/db/quote_store.py")):
        text = path.read_text(encoding="utf-8")
        assert not any(w in text for w in ("import smtplib", "import requests", "import httpx", "urllib", "import socket", "anthropic", "adapters.llm")), path
