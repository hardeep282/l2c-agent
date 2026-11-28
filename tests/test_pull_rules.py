"""Tests for the clock and IndiaMART pull rules (Phase 3, step 3.3)."""
from datetime import datetime, timedelta

import pytest

from adapters.indiamart.pull_rules import PullGuard, PullRuleViolation, PullRules, plan_windows
from core.clock import IST, FakeClock, SystemClock

T0 = datetime(2024, 10, 1, 0, 0, tzinfo=IST)
FIVE_MIN = timedelta(minutes=5)


def test_two_year_backfill_is_split_into_overlapping_7_day_windows():
    end = datetime(2026, 9, 26, 0, 0, tzinfo=IST)
    wins = plan_windows(T0, end)
    assert len(wins) == 104
    assert wins[0][0] == T0 and wins[-1][1] == end
    assert all(e - s <= timedelta(days=7) for s, e in wins)
    assert all(nxt[0] == prev[1] - FIVE_MIN for prev, nxt in zip(wins, wins[1:]))


def test_short_range_is_one_window():
    assert plan_windows(T0, T0 + timedelta(hours=1)) == [(T0, T0 + timedelta(hours=1))]


@pytest.mark.parametrize("start,end", [
    (T0, T0),                                                     # empty range
    (T0 + timedelta(days=1), T0),                                 # backwards
    (T0.replace(tzinfo=None), T0.replace(tzinfo=None) + FIVE_MIN),  # no timezone
])
def test_plan_windows_rejects_bad_ranges(start, end):
    with pytest.raises(ValueError):
        plan_windows(start, end)


def test_overlap_must_be_shorter_than_window():
    with pytest.raises(ValueError):
        PullRules(overlap=timedelta(days=7))


def test_second_pull_within_5_minutes_is_refused_then_allowed():
    clock = FakeClock(T0)
    guard = PullGuard(clock)
    assert guard.seconds_until_allowed() == 0
    guard.check_and_record(T0 - FIVE_MIN, T0)
    assert guard.seconds_until_allowed() == 300
    with pytest.raises(PullRuleViolation, match="too soon"):
        guard.check_and_record(T0 - FIVE_MIN, T0)
    clock.sleep(guard.seconds_until_allowed())
    guard.check_and_record(T0, T0 + FIVE_MIN)


def test_window_longer_than_7_days_is_refused():
    guard = PullGuard(FakeClock(T0))
    with pytest.raises(PullRuleViolation, match="over 7 days"):
        guard.check_and_record(T0, T0 + timedelta(days=7, seconds=1))
    with pytest.raises(PullRuleViolation, match="after"):
        guard.check_and_record(T0, T0)
    with pytest.raises(ValueError):
        guard.check_and_record(T0.replace(tzinfo=None), T0.replace(tzinfo=None) + FIVE_MIN)
    guard.check_and_record(T0, T0 + timedelta(days=7))   # exactly 7 days is fine


def test_sixth_hit_in_a_minute_is_refused():
    clock = FakeClock(T0)
    guard = PullGuard(clock, PullRules(min_interval=timedelta(0)))
    for _ in range(5):
        guard.check_and_record(T0, T0 + FIVE_MIN)
        clock.sleep(1)
    with pytest.raises(PullRuleViolation, match="5 hits"):
        guard.check_and_record(T0, T0 + FIVE_MIN)
    clock.sleep(60)
    guard.check_and_record(T0, T0 + FIVE_MIN)


def test_blocked_key_waits_15_minutes():
    clock = FakeClock(T0)
    guard = PullGuard(clock)
    guard.mark_blocked()
    assert guard.seconds_until_allowed() == 900
    with pytest.raises(PullRuleViolation):
        guard.check_and_record(T0, T0 + FIVE_MIN)
    clock.sleep(900)
    guard.check_and_record(T0, T0 + FIVE_MIN)


def test_clocks():
    with pytest.raises(ValueError):
        FakeClock(T0.replace(tzinfo=None))
    with pytest.raises(ValueError):
        FakeClock(T0).sleep(-1)
    real = SystemClock()
    assert real.now().utcoffset() == timedelta(hours=5, minutes=30)
    real.sleep(0)
    real.sleep(0.001)
