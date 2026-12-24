"""Plain code first, the LLM only where plain code is unsure (step 4.5). The decision itself is plain code.

Plain code counts as sure when every item has a product, grade, size and quantity in pieces, and
every number in the message was used. Anything else is passed on.
"""
import re
from datetime import datetime

from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Extraction, Extractor, Requirement
from core.leads.spec_hints import unread_numbers

# Plain code knows only pieces, so a word for another unit is a warning.
_OTHER_UNIT = re.compile(r"\b(kgs?|kilos?|tons?|mtrs?|met(er|re)s?|sets?)\b", re.I)


def why_unsure(message: str, read: Requirement) -> tuple[str, ...]:
    """Reasons not to trust plain code on this message. Empty means it can be trusted."""
    why = []
    if not read.lines:
        why.append("no item found")
    for name in ("grade", "size_nb_mm", "quantity"):
        if any(getattr(x, name) is None for x in read.lines):
            why.append(f"{name} missing")
    if unread_numbers(message):
        why.append("a number was not used")
    if _OTHER_UNIT.search(message):
        why.append("not counted in pieces")
    return tuple(why)


class MixedExtractor:
    name = "mix"

    def __init__(self, llm: Extractor, plain: Extractor | None = None):
        self._llm, self._plain = llm, plain or PlainCodeExtractor()

    def extract(self, message: str, received_at: datetime) -> Extraction:
        first = self._plain.extract(message, received_at)
        return self._llm.extract(message, received_at) if why_unsure(message, first.requirement) else first
