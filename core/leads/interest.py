"""The interest gate (ADR-004): who gets time and money, and who gets one question.

Plain rules, no AI. Every genuine enquiry is answered; only buyers who show
interest are shortlisted for pricing, research, calls and human time.
"""
from dataclasses import dataclass

from core.leads.flags import CORE, UNKNOWN, Flags
from core.leads.spec_hints import SpecHints

STRONG, MEDIUM, WEAK, NOBODY = "strong", "medium", "weak", "none"
SHORTLIST, ASK_DETAILS, NURTURE, REJECT, PERSON = "shortlist", "ask_details", "nurture", "reject", "person"
# IndiaMART query types. Website forms and referrals have none: they came to us directly.
DIRECT = frozenset({"W", "P", None})      # wrote to us, phoned us, or our own channels
SHARED = frozenset({"B", "BL", "WA"})     # buy-leads go to several sellers; WhatsApp taps are cheap
VIEWED = frozenset({"V", "BIZ"})          # only looked at the catalogue


@dataclass(frozen=True)
class Interest:
    level: str     # strong, medium, weak or none
    action: str    # shortlist, ask_details, nurture, reject or person
    reasons: tuple[str, ...]


def gate(query_type: str | None, flags: Flags, hints: SpecHints, *, repeat: bool = False,
         replied: bool = False, blacklisted: bool = False) -> Interest:
    """Interest level and next action. `replied` means the buyer answered our first question."""
    if not flags.genuine:
        return Interest(NOBODY, REJECT, (f"noise:{flags.noise}",))
    if flags.niche not in (CORE, UNKNOWN):
        # a loyal customer asking for something else deserves a human answer, not a rejection
        action = PERSON if repeat else REJECT
        return Interest(NOBODY, action, (f"niche:{flags.niche}",) + (("repeat_buyer",) if repeat else ()))

    level, reasons = _level(query_type, hints, repeat, replied)
    if flags.niche == UNKNOWN and level == STRONG and not repeat:
        level, reasons = MEDIUM, reasons + ("niche_unclear",)
    if blacklisted:
        return Interest(level, PERSON, reasons + ("blacklisted",))
    if flags.injection:
        return Interest(level, PERSON, reasons + ("injection_text",))
    if level == WEAK:
        return Interest(level, NURTURE, reasons)
    ready = hints.quotable and flags.niche == CORE
    return Interest(level, SHORTLIST if level == STRONG or ready else ASK_DETAILS, reasons)


def _level(query_type: str | None, hints: SpecHints, repeat: bool, replied: bool) -> tuple[str, tuple[str, ...]]:
    if repeat:
        return STRONG, ("repeat_buyer",)
    if query_type in DIRECT and hints.quotable:
        return STRONG, ("direct_enquiry", "product_size_qty")
    if replied:
        return MEDIUM, ("replied",)
    if query_type in VIEWED:
        return WEAK, ("catalogue_view",)
    if query_type == "P":
        return MEDIUM, ("phoned", "details_missing")
    if hints.lines:
        if query_type in SHARED:
            return MEDIUM, ("shared_lead", "product_size_qty" if hints.quotable else "details_missing")
        return MEDIUM, ("product_named", "details_missing")
    return WEAK, ("vague",)
