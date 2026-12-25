"""Load the labelled requirement messages (step 4.1). Only evals and tests use this."""
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from adapters.indiamart.models import IST
from core.leads.requirement import Requirement

FILE = Path("evals/data/requirement_challenge.jsonl")
RECEIVED = datetime(2026, 12, 21, 11, 0, tzinfo=IST)  # every message counts as received then, so dates are fixed
PRACTICE, WEAK, EXTRA, LOCKED = "practice", "weak", "extra", "locked"
# weak and extra are practice too: messages on the rules that prompt v1 (ADR-034) and prompt v2 (ADR-036) broke


@dataclass(frozen=True)
class Example:
    id: str
    author: str
    half: str
    language: str
    tags: tuple[str, ...]
    message: str
    gold: Requirement
    received_at: datetime = RECEIVED


def load(half: str, file: Path = FILE) -> list[Example]:
    """One half only, on purpose: there is no way to load the locked half by accident."""
    return [e for e in _all(file) if e.half == half]


def _all(file: Path) -> Iterator[Example]:
    for text in file.read_text(encoding="utf-8").splitlines():
        r = json.loads(text)
        yield Example(r["id"], r["author"], r["half"], r["language"], tuple(r["tags"]), r["message"],
                      Requirement.model_validate(r["gold"]))
