"""Replay runner: pull every window through a LeadSource, validate, drop repeats.

The clock walks forward as if the system had been live since the start date:
each window is pulled just after it closes, so every pull obeys IndiaMART's
365-day limit and no lead is requested before it exists (ADR-013).
Run from the project root:  python -m adapters.indiamart.replay
"""
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from adapters.indiamart.fake import FakeIndiaMart
from adapters.indiamart.models import IST, IndiaMartLead
from adapters.indiamart.pull_rules import PullGuard, PullRules, plan_windows
from adapters.indiamart.source import NO_LEADS, OK, TOO_MANY, LeadSource
from core.clock import Clock, FakeClock

FEED = Path("data/l2c_dataset/raw/indiamart_pull_replay.jsonl")
START = datetime(2024, 10, 1, 0, 0, tzinfo=IST)
END = datetime(2026, 9, 26, 0, 0, tzinfo=IST)


@dataclass
class Accepted:
    lead: IndiaMartLead
    raw: dict[str, Any]


@dataclass
class ReplayReport:
    windows: int = 0
    calls: int = 0
    returned: int = 0
    duplicates: int = 0
    empty_windows: int = 0
    accepted: list[Accepted] = field(default_factory=list)
    rejected: list[tuple[str | None, str]] = field(default_factory=list)
    errors: list[tuple[datetime, int, str]] = field(default_factory=list)


def replay(source: LeadSource, clock: Clock, start: datetime, end: datetime,
           rules: PullRules = PullRules(), max_attempts: int = 3) -> ReplayReport:
    guard = PullGuard(clock, rules)
    report = ReplayReport()
    seen: set[str] = set()
    for s, e in plan_windows(start, end, rules):
        report.windows += 1
        if clock.now() < e:
            clock.sleep((e - clock.now()).total_seconds())      # wait until the window has closed
        for _ in range(max_attempts):
            clock.sleep(guard.seconds_until_allowed())
            guard.check_and_record(s, e)
            resp = source.pull(s, e)
            report.calls += 1
            if resp.code != TOO_MANY:
                break
            guard.mark_blocked()                                 # back off 15 minutes, then retry
        if resp.code == NO_LEADS:
            report.empty_windows += 1
            continue
        if resp.code != OK:
            report.errors.append((s, resp.code, resp.message))
            continue
        report.returned += len(resp.records)
        for raw in resp.records:
            qid = str(raw.get("UNIQUE_QUERY_ID") or "").strip()
            if qid and qid in seen:
                report.duplicates += 1
                continue
            try:
                lead = IndiaMartLead.model_validate(raw)
            except ValidationError as exc:
                report.rejected.append((qid or None, exc.errors()[0]["msg"]))
                if qid:
                    seen.add(qid)
                continue
            seen.add(qid)
            report.accepted.append(Accepted(lead, raw))
    return report


def main() -> None:
    clock = FakeClock(START)
    t0 = time.perf_counter()
    r = replay(FakeIndiaMart.from_jsonl(FEED, clock), clock, START, END)
    print(f"windows pulled       : {r.windows}")
    print(f"API calls            : {r.calls}")
    print(f"leads returned       : {r.returned}")
    print(f"overlap duplicates   : {r.duplicates}")
    print(f"unique leads accepted: {len(r.accepted)}")
    print(f"rejected             : {len(r.rejected)}")
    print(f"empty windows (204)  : {r.empty_windows}")
    print(f"errors               : {len(r.errors)}")
    print(f"simulated time       : {(clock.now() - START).days} days")
    print(f"real time            : {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":  # pragma: no cover
    main()
