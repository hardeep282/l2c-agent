"""Tests for the real IndiaMART adapter skeleton (step 3.5). No network is ever used."""
import io
import json
from datetime import datetime, timedelta, timezone

import pytest

from adapters.indiamart import real
from adapters.indiamart.models import IST
from adapters.indiamart.real import (BASE_URL, AdapterDisabled, IndiaMartError, RealIndiaMart,
                                     UrllibTransport, format_ist, from_env)
from adapters.indiamart.replay import replay
from core.clock import FakeClock

KEY = "gIhfk7cDWoxdqBeFv+sb7kevHW7O1Axy"          # the sample key from IndiaMART's help page
T0 = datetime(2022, 1, 1, 9, 0, tzinfo=IST)


class Recorder:
    """A stand-in transport: records the request and returns a canned body."""

    def __init__(self, body="", error=None):
        self.body, self.error, self.calls = body, error, []

    def get(self, url, params, timeout):
        self.calls.append((url, dict(params), timeout))
        if self.error:
            raise self.error
        return self.body


def envelope(code, message="", rows=()):
    return json.dumps({"CODE": code, "STATUS": "SUCCESS" if code == 200 else "FAILURE",
                       "MESSAGE": message, "TOTAL_RECORDS": len(rows), "RESPONSE": list(rows)})


def test_time_format_matches_indiamart_example():
    assert format_ist(T0) == "01-Jan-202209:00:00"
    utc = datetime(2022, 1, 6, 7, 30, tzinfo=timezone.utc)
    assert format_ist(utc) == "06-Jan-202213:00:00"            # converted to IST
    with pytest.raises(ValueError):
        format_ist(datetime(2022, 1, 1))


def test_switched_off_by_default_and_never_calls_out():
    t = Recorder(envelope(200))
    api = RealIndiaMart(KEY, transport=t)
    with pytest.raises(AdapterDisabled):
        api.pull(T0, T0 + timedelta(days=1))
    assert t.calls == []


def test_enabled_pull_sends_documented_parameters():
    rows = [{"UNIQUE_QUERY_ID": "1", "QUERY_TIME": "2022-01-01 10:00:00"}]
    t = Recorder(envelope(200, rows=rows))
    r = RealIndiaMart(KEY, transport=t, enabled=True, timeout=12).pull(T0, T0 + timedelta(days=5))
    url, params, timeout = t.calls[0]
    assert url == BASE_URL and timeout == 12
    assert params == {"glusr_crm_key": KEY, "start_time": "01-Jan-202209:00:00", "end_time": "06-Jan-202209:00:00"}
    assert (r.code, r.status, r.records) == (200, "SUCCESS", rows)


def test_documented_error_envelope_is_returned_not_raised():
    msg = "Pull API Key that you are using is incorrect. Kindly use the correct Pull API Key as provided in the email."
    r = RealIndiaMart(KEY, transport=Recorder(envelope(401, msg)), enabled=True).pull(T0, T0 + timedelta(hours=1))
    assert (r.code, r.message) == (401, msg)


@pytest.mark.parametrize("transport,text", [
    (Recorder("<html>maintenance</html>"), "not JSON"),
    (Recorder(error=TimeoutError("timed out")), "TimeoutError"),
])
def test_failures_raise_without_leaking_the_key(transport, text):
    with pytest.raises(IndiaMartError, match=text) as info:
        RealIndiaMart(KEY, transport=transport, enabled=True).pull(T0, T0 + timedelta(hours=1))
    assert KEY not in str(info.value)


def test_repr_hides_the_key():
    assert KEY not in repr(RealIndiaMart(KEY)) and "key=***" in repr(RealIndiaMart(KEY))


@pytest.mark.parametrize("env,enabled", [
    ({}, False),
    ({"INDIAMART_CRM_KEY": KEY}, False),                        # key alone is not enough
    ({"INDIAMART_LIVE": "1"}, False),                           # switch alone is not enough
    ({"INDIAMART_CRM_KEY": KEY, "INDIAMART_LIVE": "1"}, True),
])
def test_from_env_needs_both_key_and_switch(env, enabled):
    assert from_env(env).enabled is enabled


def test_from_env_reads_os_environ(monkeypatch):
    monkeypatch.delenv("INDIAMART_LIVE", raising=False)
    monkeypatch.setenv("INDIAMART_CRM_KEY", KEY)
    assert from_env().enabled is False


def test_plugs_into_the_replay_runner():
    clock = FakeClock(T0 + timedelta(days=7))
    api = RealIndiaMart(KEY, transport=Recorder(envelope(204, "There are no leads in the given time duration.")),
                        enabled=True)
    r = replay(api, clock, T0, T0 + timedelta(days=7))
    assert (r.windows, r.empty_windows, r.errors) == (1, 1, [])


def test_urllib_transport_encodes_the_key(monkeypatch):
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_urlopen(url, timeout):
        seen["url"], seen["timeout"] = url, timeout
        return Resp(envelope(204).encode("utf-8"))

    monkeypatch.setattr(real.urllib.request, "urlopen", fake_urlopen)
    body = UrllibTransport().get(BASE_URL, {"glusr_crm_key": KEY, "start_time": "01-Jan-202209:00:00"}, 5)
    assert json.loads(body)["CODE"] == 204 and seen["timeout"] == 5
    assert seen["url"].startswith(BASE_URL + "?glusr_crm_key=gIhfk7cDWoxdqBeFv%2Bsb7kevHW7O1Axy&start_time=")
