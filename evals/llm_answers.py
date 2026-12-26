"""Saved LLM answers, so no message is paid for twice and a report can be rebuilt without a key (step 4.5).

New answers go to logs/llm_results/ (not in Git). Finished ones are copied to evals/results/
and committed. An answer counts only for the exact prompt, model and message it was made with.
"""
import hashlib
import json
from datetime import datetime
from pathlib import Path

from core.leads.requirement import Extraction, Extractor, ExtractorError, ProviderTrouble

COMMITTED, LOCAL = Path("evals/results"), Path("logs/llm_results")


class NotRead(RuntimeError):
    """No saved answer, and no LLM is switched on to get one."""


def fingerprint(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


class SavedAnswers:
    """An Extractor that asks the LLM only for messages it has no saved answer for."""
    name = "llm"

    def __init__(self, setup: str, file_name: str, llm: Extractor | None = None, *, run: int = 1,
                 committed: Path = COMMITTED, local: Path = LOCAL):
        self._setup, self._llm, self._run, self._local = setup, llm, run, local / file_name
        self.new_calls = 0
        self._rows: dict[str, dict] = {}
        for f in (committed / file_name, self._local):
            if f.exists():
                self._rows |= {r["key"]: r for r in map(json.loads, f.read_text(encoding="utf-8").splitlines())}

    def _key(self, message: str, received_at: datetime) -> str:
        return fingerprint(self._setup, message, received_at.date().isoformat(), str(self._run))

    def has(self, message: str, received_at: datetime) -> bool:
        return self._key(message, received_at) in self._rows

    def extract(self, message: str, received_at: datetime) -> Extraction:
        key = self._key(message, received_at)
        if key not in self._rows:
            if self._llm is None:
                raise NotRead("this message has no saved answer")
            row = {"key": key, "message": message, "run": self._run}
            try:
                row |= self._llm.extract(message, received_at).model_dump(mode="json")
            except ProviderTrouble:
                raise                                   # nobody read it, so nothing is saved: try again later
            except ExtractorError as exc:
                row["error"] = str(exc)                 # it was read and the answer was refused: that is a result
            self.new_calls += 1
            self._local.parent.mkdir(parents=True, exist_ok=True)
            with self._local.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            self._rows[key] = row
        row = self._rows[key]
        if "error" in row:
            raise ExtractorError(row["error"])
        return Extraction.model_validate({k: row[k] for k in ("requirement", "usage")})
