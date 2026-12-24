"""The spending cap: every LLM call is written down, and no call starts that could pass the cap (ADR-032).

One line per call in logs/llm_calls.jsonl (never committed): when, model, prompt version,
tokens, cost, seconds and how it ended. Never the buyer's message, only a short fingerprint.
"""
import json
import os
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path

LOG = Path("logs/llm_calls.jsonl")
DEFAULT_CAP = Decimal("1.00")       # US dollars, over everything in the log


class OverBudget(RuntimeError):
    """The next call could pass the spending cap, so it was not made."""


class Ledger:
    def __init__(self, path: Path = LOG, cap: Decimal = DEFAULT_CAP):
        self.path, self.cap = path, cap

    def calls(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]

    @property
    def spent(self) -> Decimal:
        return sum((Decimal(c["cost_usd"]) for c in self.calls()), Decimal(0))

    def check(self, worst_case: Decimal) -> None:
        """Called before a call, with the most it could cost."""
        spent = self.spent
        if spent + worst_case > self.cap:
            raise OverBudget(f"spent {spent:.4f} of the {self.cap} US dollar cap; the next call could cost up to {worst_case:.4f}")

    def record(self, **call) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(call, default=str, ensure_ascii=False) + "\n")


def from_env(env: Mapping[str, str] | None = None) -> Ledger:
    env = os.environ if env is None else env
    text = (env.get("LLM_CAP_USD") or "").strip()
    try:
        cap = Decimal(text) if text else DEFAULT_CAP
    except InvalidOperation:
        raise ValueError(f"LLM_CAP_USD must be a number, got {text!r}") from None
    if not cap.is_finite() or cap < 0:
        raise ValueError(f"LLM_CAP_USD must be zero or more, got {text!r}")
    return Ledger(cap=cap)
