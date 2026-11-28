"""IndiaMART Pull API limits, enforced in our code before any request is sent.

From IndiaMART's help pages (checked 30 Sep 2026):
- Start_Time to End_Time may be at most 7 days; a longer window silently returns
  only the last 7 days, so we refuse it instead of losing leads;
- data is served at most once every 5 minutes;
- more than 5 requests in a minute blocks the key for 15 minutes;
- advised: next Start_Time = previous End_Time minus 5 minutes, dedupe on
  UNIQUE_QUERY_ID (overlapping windows, prompt Section 8; ADR-012).
"""
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from core.clock import Clock


class PullRuleViolation(Exception):
    """Raised before a request that IndiaMART would refuse, block or truncate."""


@dataclass(frozen=True)
class PullRules:
    max_window: timedelta = timedelta(days=7)
    min_interval: timedelta = timedelta(minutes=5)
    max_hits_per_minute: int = 5
    block_for: timedelta = timedelta(minutes=15)
    overlap: timedelta = timedelta(minutes=5)

    def __post_init__(self) -> None:
        if not timedelta(0) <= self.overlap < self.max_window:
            raise ValueError("overlap must be >= 0 and shorter than the window")


def _aware(*moments: datetime) -> None:
    if any(m.tzinfo is None for m in moments):
        raise ValueError("timezone-aware datetimes required")


def plan_windows(start: datetime, end: datetime,
                 rules: PullRules = PullRules()) -> list[tuple[datetime, datetime]]:
    """Split [start, end] into windows of at most 7 days, each overlapping the last by 5 minutes."""
    _aware(start, end)
    if end <= start:
        raise ValueError("end must be after start")
    windows = []
    s = start
    while True:
        e = min(s + rules.max_window, end)
        windows.append((s, e))
        if e >= end:
            return windows
        s = e - rules.overlap


class PullGuard:
    """Refuses a pull that would break IndiaMART's limits; tells the caller how long to wait."""

    def __init__(self, clock: Clock, rules: PullRules = PullRules()) -> None:
        self.clock = clock
        self.rules = rules
        self._last_hit: datetime | None = None
        self._recent: deque[datetime] = deque()
        self._blocked_until: datetime | None = None

    def seconds_until_allowed(self) -> float:
        now = self.clock.now()
        waits = [0.0]
        if self._last_hit is not None:
            waits.append((self._last_hit + self.rules.min_interval - now).total_seconds())
        if self._blocked_until is not None:
            waits.append((self._blocked_until - now).total_seconds())
        return max(waits)

    def check_and_record(self, start: datetime, end: datetime) -> None:
        """Call immediately before each request. Raises instead of sending a bad request."""
        _aware(start, end)
        if end <= start:
            raise PullRuleViolation("End_Time must be after Start_Time")
        if end - start > self.rules.max_window:
            raise PullRuleViolation("window over 7 days: IndiaMART would return only the last 7 days")
        wait = self.seconds_until_allowed()
        if wait > 0:
            raise PullRuleViolation(f"too soon: wait {wait:.0f} more seconds")
        now = self.clock.now()
        while self._recent and now - self._recent[0] >= timedelta(minutes=1):
            self._recent.popleft()
        if len(self._recent) >= self.rules.max_hits_per_minute:
            raise PullRuleViolation("would exceed 5 hits in a minute (key would be blocked 15 minutes)")
        self._recent.append(now)
        self._last_hit = now

    def mark_blocked(self) -> None:
        """Call when IndiaMART reports the key is blocked; no pulls for 15 minutes."""
        self._blocked_until = self.clock.now() + self.rules.block_for
