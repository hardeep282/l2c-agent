"""A fake IndiaMART server that replays the synthetic JSONL feed.

It behaves the way IndiaMART's help pages describe (checked 29 Nov 2026), so the
client code is tested against the real rules, not friendly ones:
- a window longer than 7 days silently returns only the last 7 days before End_Time;
- data older than 365 days is refused (400);
- two hits less than 5 minutes apart are refused (429);
- more than 5 hits in a minute blocks the key for 15 minutes (429);
- an empty window returns 204;
- a lead only exists once its QUERY_TIME has passed on the clock.
Every answer is turned into JSON text and parsed back, like a real HTTP response.
"""
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from adapters.indiamart.models import IST
from adapters.indiamart.source import BAD_REQUEST, NO_LEADS, OK, TOO_MANY, PullResponse
from core.clock import Clock

MSG_TOO_SOON = "It is advised to hit this API once in every 5 minutes"
MSG_BLOCKED = "Too Many Requests"
MSG_NO_LEADS = "There are no leads in the given time duration. Please try for a different duration."
MSG_TOO_OLD = "You can fetch the data for the last 365 days only."


def _query_time(raw: dict[str, Any]) -> datetime:
    return datetime.strptime(raw["QUERY_TIME"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)


class FakeIndiaMart:
    def __init__(self, records: list[dict[str, Any]], clock: Clock) -> None:
        self.clock = clock
        self._rows = sorted(((_query_time(r), r) for r in records), key=lambda tr: tr[0])
        self._served_at: datetime | None = None
        self._hits: list[datetime] = []
        self._blocked_until: datetime | None = None
        self.calls = 0

    @classmethod
    def from_jsonl(cls, path: Path, clock: Clock) -> "FakeIndiaMart":
        with path.open(encoding="utf-8") as f:
            return cls([json.loads(line) for line in f if line.strip()], clock)

    def _answer(self, code: int, message: str = "", rows: list[dict[str, Any]] | None = None) -> PullResponse:
        rows = rows or []
        body = json.dumps({"CODE": code, "STATUS": "SUCCESS" if code == OK else "FAILURE",
                           "MESSAGE": message, "TOTAL_RECORDS": len(rows), "RESPONSE": rows})
        return PullResponse.from_json(json.loads(body))

    def pull(self, start: datetime, end: datetime) -> PullResponse:
        self.calls += 1
        now = self.clock.now()
        if self._blocked_until is not None and now < self._blocked_until:
            return self._answer(TOO_MANY, MSG_BLOCKED)
        self._hits = [t for t in self._hits if now - t < timedelta(minutes=1)] + [now]
        if len(self._hits) > 5:
            self._blocked_until = now + timedelta(minutes=15)
            return self._answer(TOO_MANY, MSG_BLOCKED)
        if self._served_at is not None and now - self._served_at < timedelta(minutes=5):
            return self._answer(TOO_MANY, MSG_TOO_SOON)
        self._served_at = now
        if end - start > timedelta(days=7):
            start = end - timedelta(days=7)          # silent truncation, as documented
        if start < now - timedelta(days=365):
            return self._answer(BAD_REQUEST, MSG_TOO_OLD)
        upto = min(end, now)
        rows = [r for t, r in self._rows if start <= t <= upto]
        if not rows:
            return self._answer(NO_LEADS, MSG_NO_LEADS)
        return self._answer(OK, "", rows)
