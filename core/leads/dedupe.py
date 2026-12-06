

"""Spot repeat enquiries from the same buyer, so one need is worked once.

Plain rules, no AI. Three checks, in order:
  1. Exact: the same source and query ID seen again (a re-import or replay overlap).
  2. Rule: the same buyer (mobile, or email when there is no mobile) asking about
     the same product within 48 hours of their first enquiry.
  3. Conflict check: if both messages state quantities and none of them match,
     it is a new requirement, not a repeat, so they stay separate.
A duplicate is linked to the first enquiry, never deleted, so a wrong link can be undone.
"""
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterable

from core.leads.normalise import NormalisedEnquiry

WINDOW = timedelta(hours=48)
NEW, SAME_ID, SAME_NEED = "new", "same_query_id", "same_buyer_product"
# A number followed by a unit word: "60 nos", "110 numbers", "45 पीस", "୩୦ ପିସ୍".
# \d also matches Hindi and Odia digits, and int() reads them.
_QTY = re.compile(
    r"(\d+)\s*(pcs|pc|pieces|piece|nos|no's|no|numbers|number|mtr|meters|metres|kg|sets|set|lengths|पीस|ପିସ୍)(?!\w)",
    re.IGNORECASE)


@dataclass(frozen=True)
class Decision:
    ref: str                  # "source:source_id" of the enquiry
    duplicate_of: str | None  # ref of the first enquiry it repeats, or None
    reason: str               # new, same_query_id or same_buyer_product


def ref(e: NormalisedEnquiry) -> str:
    return f"{e.source}:{e.source_id}"


def quantities(message: str | None) -> frozenset[int]:
    """Every quantity stated with a unit, e.g. {60, 50, 110}."""
    return frozenset(int(n) for n, _ in _QTY.findall(message or ""))


def conflicting_quantities(a: str | None, b: str | None) -> bool:
    """True when both messages give quantities and they share none."""
    qa, qb = quantities(a), quantities(b)
    return bool(qa and qb and not qa & qb)


def buyer_key(e: NormalisedEnquiry) -> str | None:
    """Who is asking: the mobile, else the email, else unknown (never matched)."""
    return e.mobile or e.email


def find_duplicates(enquiries: Iterable[NormalisedEnquiry], window: timedelta = WINDOW,
                    check_quantities: bool = True) -> list[Decision]:
    """One Decision per enquiry, oldest first. The order of the input does not matter."""
    # time first; the rest only breaks exact ties, so input order never changes the result
    ordered = sorted(enquiries, key=lambda e: (e.received_at, ref(e), repr(e)))
    seen_ids: set[str] = set()
    open_needs: dict[tuple[str, str], list[NormalisedEnquiry]] = {}
    out: list[Decision] = []
    for e in ordered:
        r = ref(e)
        if r in seen_ids:
            out.append(Decision(r, r, SAME_ID))
            continue
        seen_ids.add(r)
        buyer, product = buyer_key(e), (e.product or "").strip().lower()
        if not (buyer and product):
            out.append(Decision(r, None, NEW))
            continue
        # this buyer's earlier first-enquiries for this product, still inside the window
        needs = [f for f in open_needs.get((buyer, product), []) if e.received_at - f.received_at <= window]
        match = next((f for f in needs if not (
            check_quantities and conflicting_quantities(f.message, e.message))), None)
        if match is not None:
            out.append(Decision(r, ref(match), SAME_NEED))
        else:
            open_needs[(buyer, product)] = needs + [e]
            out.append(Decision(r, None, NEW))
    return out