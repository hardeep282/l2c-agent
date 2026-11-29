"""Tests for the lead source, the fake IndiaMART server and the replay runner (step 3.4)."""
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from adapters.indiamart import fake as fake_mod
from adapters.indiamart.fake import FakeIndiaMart
from adapters.indiamart.models import IST
from adapters.indiamart.replay import FEED, main, replay
from adapters.indiamart.source import PullResponse
from core.clock import FakeClock

T0 = datetime(2026, 1, 1, 0, 0, tzinfo=IST)


def raw(qid, when, **extra):
    base = {"UNIQUE_QUERY_ID": qid, "QUERY_TYPE": "W", "QUERY_TIME": when.strftime("%Y-%m-%d %H:%M:%S"),
            "SENDER_NAME": "Buyer", "SENDER_MOBILE": "+91-9000000000", "SENDER_COUNTRY_ISO": "IN"}
    return {**base, **extra}


# ---------- PullResponse ----------

def test_envelope_is_parsed_and_raw_records_kept():
    r = PullResponse.from_json({"CODE": "200", "STATUS": "SUCCESS", "MESSAGE": None,
                                "TOTAL_RECORDS": 1, "RESPONSE": [{"X": 1}]})
    assert (r.code, r.status, r.message, r.records) == (200, "SUCCESS", "", [{"X": 1}])
    bare = PullResponse.from_json({"CODE": 204, "RESPONSE": None})
    assert (bare.status, bare.message, bare.records) == ("", "", [])


def test_total_records_must_match_response():
    with pytest.raises(ValueError, match="TOTAL_RECORDS"):
        PullResponse.from_json({"CODE": 200, "TOTAL_RECORDS": 2, "RESPONSE": [{}]})


# ---------- FakeIndiaMart ----------

def test_fake_returns_window_inclusive_and_hides_future_leads(tmp_path):
    feed = tmp_path / "feed.jsonl"
    rows = [raw("1", T0), raw("2", T0 + timedelta(hours=1)), raw("3", T0 + timedelta(days=2))]
    feed.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n", encoding="utf-8")
    clock = FakeClock(T0 + timedelta(hours=1))
    api = FakeIndiaMart.from_jsonl(feed, clock)
    r = api.pull(T0, T0 + timedelta(days=3))
    assert r.code == 200 and r.status == "SUCCESS"
    assert [x["UNIQUE_QUERY_ID"] for x in r.records] == ["1", "2"]   # lead 3 does not exist yet


def test_fake_silently_truncates_windows_over_7_days():
    clock = FakeClock(T0 + timedelta(days=30))
    api = FakeIndiaMart([raw("old", T0 + timedelta(days=1)), raw("new", T0 + timedelta(days=25))], clock)
    r = api.pull(T0, T0 + timedelta(days=30))
    assert [x["UNIQUE_QUERY_ID"] for x in r.records] == ["new"]      # day 1 lost, no error


def test_fake_refuses_data_older_than_365_days():
    clock = FakeClock(T0 + timedelta(days=400))
    r = FakeIndiaMart([raw("1", T0)], clock).pull(T0, T0 + timedelta(days=1))
    assert (r.code, r.message) == (400, fake_mod.MSG_TOO_OLD)


def test_fake_empty_window_is_204():
    r = FakeIndiaMart([], FakeClock(T0)).pull(T0 - timedelta(days=1), T0)
    assert (r.code, r.status, r.records) == (204, "FAILURE", [])


def test_fake_enforces_5_minutes_and_15_minute_block():
    clock = FakeClock(T0)
    api = FakeIndiaMart([raw("1", T0)], clock)
    assert api.pull(T0 - timedelta(hours=1), T0).code == 200
    soon = api.pull(T0 - timedelta(hours=1), T0)
    assert (soon.code, soon.message) == (429, fake_mod.MSG_TOO_SOON)
    for _ in range(4):
        api.pull(T0 - timedelta(hours=1), T0)
    blocked = api.pull(T0 - timedelta(hours=1), T0)                    # 6th hit in a minute
    assert (blocked.code, blocked.message) == (429, fake_mod.MSG_BLOCKED)
    clock.sleep(14 * 60)
    assert api.pull(T0 - timedelta(hours=1), T0).message == fake_mod.MSG_BLOCKED
    clock.sleep(61)
    assert api.pull(T0 - timedelta(hours=1), T0).code == 200
    assert api.calls == 9


# ---------- replay ----------

def test_replay_drops_overlap_duplicates_and_rejects_bad_leads():
    edge = T0 + timedelta(days=7) - timedelta(minutes=2)                 # inside the 5-minute overlap
    rows = [raw("1", T0 + timedelta(hours=1)), raw("2", edge),
            raw("3", T0 + timedelta(days=8), SENDER_MOBILE="", SENDER_EMAIL=None),   # no contact
            raw("", T0 + timedelta(days=9)),                                        # no ID
            raw("4", T0 + timedelta(days=10))]
    clock = FakeClock(T0)
    r = replay(FakeIndiaMart(rows, clock), clock, T0, T0 + timedelta(days=14))
    assert r.windows == 3 and r.calls == 3 and r.errors == []   # 14 days + overlaps = 3 windows
    assert r.empty_windows == 1                                   # the short last window is empty
    assert r.returned == 6 and r.duplicates == 1                         # lead 2 came back twice
    assert [a.lead.unique_query_id for a in r.accepted] == ["1", "2", "4"]
    assert r.accepted[0].raw["UNIQUE_QUERY_ID"] == "1"                   # raw JSON kept
    assert [q for q, _ in r.rejected] == ["3", None]
    assert clock.now() >= T0 + timedelta(days=14)                        # never asked for the future


def test_replay_counts_empty_windows():
    clock = FakeClock(T0)
    r = replay(FakeIndiaMart([], clock), clock, T0, T0 + timedelta(days=3))
    assert (r.windows, r.empty_windows, r.accepted) == (1, 1, [])


class Scripted:
    """A stand-in source that answers from a script: shows any object with pull() is a LeadSource."""

    def __init__(self, *answers):
        self.answers = list(answers)

    def pull(self, start, end):
        code, rows = self.answers.pop(0)
        return PullResponse(code, "", f"code {code}", rows)


def test_replay_backs_off_on_429_then_retries():
    clock = FakeClock(T0 + timedelta(days=7))
    src = Scripted((429, []), (200, [raw("9", T0)]))
    r = replay(src, clock, T0, T0 + timedelta(days=7))
    assert r.calls == 2 and [a.lead.unique_query_id for a in r.accepted] == ["9"]
    assert clock.now() - (T0 + timedelta(days=7)) >= timedelta(minutes=15)


def test_replay_records_errors_without_crashing():
    clock = FakeClock(T0 + timedelta(days=7))
    r = replay(Scripted((500, [])), clock, T0, T0 + timedelta(days=7))
    assert r.errors == [(T0, 500, "code 500")]
    gave_up = replay(Scripted((429, []), (429, []), (429, [])), FakeClock(T0 + timedelta(days=7)),
                     T0, T0 + timedelta(days=7))
    assert gave_up.calls == 3 and gave_up.errors[0][1] == 429


@pytest.mark.skipif(not FEED.exists(), reason="local dataset not generated")
def test_full_replay_of_the_feed(capsys):
    main()
    out = capsys.readouterr().out
    for line in ["windows pulled       : 104", "leads returned       : 5358", "overlap duplicates   : 3",
                 "unique leads accepted: 5355", "rejected             : 0", "errors               : 0"]:
        assert line in out
