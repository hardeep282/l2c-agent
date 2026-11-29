"""What every IndiaMART lead source looks like: the fake one now, the real one in step 3.5.

Response envelope from IndiaMART's CRM API v2 help page (checked 29 Nov 2026):
{"CODE": 400, "STATUS": "FAILURE", "MESSAGE": "...", "TOTAL_RECORDS": 0, "RESPONSE": []}
The page shows the success response only as an image, so the success envelope is
assumed to use the same keys with CODE 200 (assumption A-23; confirm with a real key).
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

OK = 200
NO_LEADS = 204
BAD_REQUEST = 400
TOO_MANY = 429


@dataclass(frozen=True)
class PullResponse:
    code: int
    status: str
    message: str
    records: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> "PullResponse":
        """Parse IndiaMART's envelope. Raw lead records are kept exactly as received."""
        records = list(payload.get("RESPONSE") or [])
        total = payload.get("TOTAL_RECORDS")
        if total is not None and int(total) != len(records):
            raise ValueError(f"TOTAL_RECORDS is {total} but RESPONSE has {len(records)} leads")
        return cls(code=int(payload["CODE"]), status=str(payload.get("STATUS") or ""),
                   message=str(payload.get("MESSAGE") or ""), records=records)


class LeadSource(Protocol):
    def pull(self, start: datetime, end: datetime) -> PullResponse: ...
