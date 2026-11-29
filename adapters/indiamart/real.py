"""Real IndiaMART Pull API adapter (CRM API v2). Switched OFF unless explicitly enabled.

From IndiaMART's v2 help page (checked 29 Nov 2026):
- URL: https://mapi.indiamart.com/wservce/crm/crmListing/v2/
  ?glusr_crm_key=<key>&start_time=<time>&end_time=<time>   (GET, times in IST)
- time format: the page shows DD-Mon-YYYYHH:MM:SS in its URL example
  (01-Jan-202209:00:00) and DD-MM-YYYYHH:MM:SS in its text; we send the first
  (assumption A-24).
- answers use the same envelope as the fake: CODE, STATUS, MESSAGE, TOTAL_RECORDS, RESPONSE.
It stays off until there is a real seller account (Q-04) and legal sign-off (Q-07):
enable only with INDIAMART_LIVE=1 and INDIAMART_CRM_KEY in .env (ADR-015).
"""
import json
import os
import urllib.parse
import urllib.request
from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from adapters.indiamart.models import IST
from adapters.indiamart.source import PullResponse

BASE_URL = "https://mapi.indiamart.com/wservce/crm/crmListing/v2/"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class AdapterDisabled(RuntimeError):
    """Raised when the real adapter is asked to pull while switched off."""


class IndiaMartError(RuntimeError):
    """Network or format problem. Messages never contain the API key."""


def format_ist(moment: datetime) -> str:
    """01-Jan-202209:00:00 in IST. Month names are fixed, so the Windows locale cannot change them."""
    if moment.tzinfo is None:
        raise ValueError("timezone-aware datetime required")
    t = moment.astimezone(IST)
    return f"{t.day:02d}-{MONTHS[t.month - 1]}-{t.year}{t.hour:02d}:{t.minute:02d}:{t.second:02d}"


class Transport(Protocol):
    def get(self, url: str, params: Mapping[str, str], timeout: float) -> str: ...


class UrllibTransport:
    """Plain HTTPS GET with the standard library (no extra dependency)."""

    def get(self, url: str, params: Mapping[str, str], timeout: float) -> str:
        full = url + "?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(full, timeout=timeout) as resp:
            return resp.read().decode("utf-8")


class RealIndiaMart:
    def __init__(self, crm_key: str, transport: Transport | None = None,
                 enabled: bool = False, timeout: float = 30.0) -> None:
        self._key = crm_key
        self.transport = transport or UrllibTransport()
        self.enabled = enabled
        self.timeout = timeout

    def __repr__(self) -> str:
        return f"RealIndiaMart(enabled={self.enabled}, key=***)"

    def pull(self, start: datetime, end: datetime) -> PullResponse:
        if not self.enabled:
            raise AdapterDisabled("real IndiaMART adapter is switched off (needs Q-04 seller account, "
                                  "Q-07 legal sign-off, INDIAMART_LIVE=1)")
        params = {"glusr_crm_key": self._key, "start_time": format_ist(start), "end_time": format_ist(end)}
        try:
            body = self.transport.get(BASE_URL, params, self.timeout)
        except OSError as exc:
            raise IndiaMartError(f"network error talking to IndiaMART: {type(exc).__name__}") from None
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            raise IndiaMartError("IndiaMART answered with something that is not JSON") from None
        return PullResponse.from_json(payload)


def from_env(env: Mapping[str, str] | None = None) -> RealIndiaMart:
    """Build the adapter from environment settings. Off unless INDIAMART_LIVE=1 and a key is set."""
    env = os.environ if env is None else env
    key = (env.get("INDIAMART_CRM_KEY") or "").strip()
    live = (env.get("INDIAMART_LIVE") or "").strip() == "1"
    return RealIndiaMart(key, enabled=live and bool(key))
