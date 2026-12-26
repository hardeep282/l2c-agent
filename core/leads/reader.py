"""Which reader L2C uses for buyer messages (step 4.6, ADR-040). Plain code; the LLM is handed in from outside.

  llm   the LLM reads every message, and plain code checks "not our product" against the catalogue
  mix   free code first, the LLM only when free code is unsure, with the same check. Free code never reads the city,
        the certificates or the budget, so whenever it answers alone those are lost
  code  free code alone, no LLM

To change it, change the one word in READER.
"""
from core.leads.catalogue_check import CatalogueChecked
from core.leads.mixed_extractor import MixedExtractor
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Extractor

READER = "llm"
CHOICES = ("llm", "mix", "code")


def chosen_reader(llm: Extractor, kind: str = READER) -> Extractor:
    if kind not in CHOICES:
        raise ValueError(f"unknown reader {kind!r}, use one of {', '.join(CHOICES)}")
    plain = PlainCodeExtractor()
    if kind == "code":
        return plain
    return CatalogueChecked(MixedExtractor(llm, plain) if kind == "mix" else llm, plain)
