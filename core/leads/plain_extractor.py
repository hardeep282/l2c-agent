"""The Phase 3 pattern reader behind the Extractor interface (step 4.3). Plain code, no AI.

It is the baseline the LLM has to beat (ADR-020). It never reads the city, certificates,
budget, unit in kg, small end or pressure class; those stay empty rather than guessed.
"""
from datetime import datetime

from core.leads.spec_hints import read_hints
from core.leads.requirement import Extraction, Requirement, RequirementLine


class PlainCodeExtractor:
    name = "plain-code"

    def extract(self, message: str, received_at: datetime) -> Extraction:
        hints = read_hints(message, received_at)
        days = hints.days_to_need
        return Extraction(requirement=Requirement(
            lines=tuple(RequirementLine(
                product_type=h.product_type, grade=h.grade, size_nb_mm=h.size_nb_mm, schedule=h.schedule,
                quantity=h.quantity or None, unit="pcs" if h.quantity else None) for h in hints.lines),
            needed_in_days=days if days is not None and 0 <= days <= 730 else None, urgent=hints.urgent))
