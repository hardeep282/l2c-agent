"""A second look by plain code when the LLM says "we do not sell this" (ADR-038). No LLM here.

The prompt tells the LLM that a socket weld or threaded ELBOW is not ours. It stretches that to socket weld COUPLINGS,
which we do sell. So when it answers OTHER, the buyer's words are compared with the names in our own catalogue.

It corrects only the product, and only when plain code read the same grade, size and quantity for that item and the
message names nothing that we do not sell. Any doubt leaves OTHER as it is, and a person decides.
"""
import re
from collections import Counter
from datetime import datetime

from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Extraction, Extractor, Requirement

# reference/products.csv: Socket Weld Full Coupling, Threaded Union, Hex Nipple Threaded. A half coupling is not in it.
_SOLD = re.compile(r"\b(?:(?P<CPL>(?:socket[\s-]*weld(?:ed)?|s\.?w\.?)\s+(?:full\s+)?couplings?)"
                   r"|(?P<UNI>(?:threaded|screwed)\s+unions?)"
                   r"|(?P<NIP>(?:threaded|screwed|hex)\s+nipples?))\b", re.I)
# With one of these in the message, OTHER may well be right. The list is short on purpose: it can only stop a correction.
_NOT_SOLD = re.compile(r"\b(?:valves?|pipes?|tubes?|gaskets?|bolts?|studs?|plugs?|bush(?:es|ings?)?|blind|half\s+couplings?"
                       r"|(?:socket[\s-]*weld(?:ed)?|s\.?w\.?|threaded|screwed)\s+(?:\w+\s+){0,2}(?:elbows?|bends?|tees?|caps?|flanges?))\b", re.I)


def sold_names(message: str) -> Counter:
    """Our socket weld and threaded products that the message names, by product code."""
    return Counter(m.lastgroup for m in _SOLD.finditer(message))


def check(message: str, read: Requirement, plain: Requirement) -> Requirement:
    named = sold_names(message)
    named -= Counter(x.product_type for x in read.lines)                 # already read under its right name
    others = sum(x.product_type == "OTHER" for x in read.lines)
    if not 0 < others <= named.total() or _NOT_SOLD.search(message):     # more OTHER items than names: one is really not ours
        return read
    free = [x for x in plain.lines if named[x.product_type]]
    lines = []
    for x in read.lines:
        same = next((p for p in free if x.product_type == "OTHER" and named[p.product_type]
                     and (p.grade, p.size_nb_mm, p.quantity) == (x.grade, x.size_nb_mm, x.quantity)), None)
        if same:
            free.remove(same)
            named[same.product_type] -= 1
            x = x.model_copy(update={"product_type": same.product_type})
        lines.append(x)
    return read.model_copy(update={"lines": tuple(lines)})


class CatalogueChecked:
    """Any reader, with the check behind it. Fits the same socket."""

    def __init__(self, reader: Extractor, plain: Extractor | None = None):
        self._reader, self._plain = reader, plain or PlainCodeExtractor()
        self.name = f"{reader.name} + check"

    def extract(self, message: str, received_at: datetime) -> Extraction:
        got = self._reader.extract(message, received_at)
        plain = self._plain.extract(message, received_at).requirement
        return got.model_copy(update={"requirement": check(message, got.requirement, plain)})
