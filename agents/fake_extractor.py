"""A stand-in for the LLM extractor, so tests need no key, no internet and no money (step 4.3).

Same idea as FakeIndiaMart. NOT an AI: it plays back answers it was given, can be told
to fail, and counts its calls so a test can prove that a second run makes none.
"""
from datetime import datetime
from decimal import Decimal
from typing import Mapping

from core.leads.requirement import Extraction, ExtractorError, Requirement, Usage


class FakeExtractor:
    name = "fake-llm"

    def __init__(self, answers: Mapping[str, Requirement | Exception] | None = None):
        self._answers = dict(answers or {})
        self.calls: list[str] = []

    def extract(self, message: str, received_at: datetime) -> Extraction:
        self.calls.append(message)
        answer = self._answers.get(message)
        if answer is None:
            raise ExtractorError("the fake was not given an answer for this message")
        if isinstance(answer, Exception):
            raise answer
        return Extraction(requirement=answer, usage=Usage(
            model="fake", prompt_version="none", tokens_in=100, tokens_out=50, cost_usd=Decimal("0.0001"), seconds=0.0))
