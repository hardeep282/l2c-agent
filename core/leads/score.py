"""How well an enquiry fits our ideal customer, 0 to 100, with reasons (step 3.10).

A transparent weighted sum, no AI and nothing learned: anyone can check a score by
hand. Priority decides who is served first; the interest gate (step 3.9) decides
whether we spend time at all. Neither can override the other.
"""
from dataclasses import dataclass, replace
from decimal import Decimal

from core.leads.flags import ADJACENT, CORE, UNKNOWN, Flags
from core.leads.match import Account
from core.leads.normalise import NormalisedEnquiry
from core.leads.spec_hints import SpecHints

RULES_VERSION = "icp_rules_v3"
WEIGHTS = {"niche": 25, "value": 20, "geo": 15, "buyer": 15, "spec": 10, "repeat": 10, "urgency": 5}  # = 100
P1, P2, P3 = "P1", "P2", "P3"
P1_FROM, P2_FROM = 70, 50
FULL_VALUE = Decimal(100000)   # twice the Rs 50,000 minimum order (A-03) earns full marks
MIN_ORDER = Decimal(50000)     # A-03. A new buyer known to be below it waits at the back of the queue (ADR-029)
SMALL_NEW_BUYER = "small_new_buyer"
UNKNOWN_VALUE = 0.3            # no quantity stated: neither rewarded nor treated as zero
URGENT_DAYS = 15
_NICHE = {CORE: 1.0, ADJACENT: 0.5, UNKNOWN: 0.5}
_ZONE = {"A": 1.0, "B": 0.6, "C": 0.25}   # freight zones: Odisha, then East India, then the rest
_GOOD = {"niche": "core_product", "value": "large_order", "geo": "home_state", "buyer": "verified_company",
         "spec": "complete_spec", "repeat": "repeat_buyer", "urgency": "needed_soon"}
_LOW = {"niche": "not_our_product", "value": "small_or_unknown_value", "geo": "far_away", "buyer": "company_not_verified",
        "spec": "details_missing", "repeat": "new_buyer", "urgency": "no_deadline"}


@dataclass(frozen=True)
class Score:
    total: float                     # 0 to 100, one decimal
    priority: str                    # P1, P2 or P3
    parts: dict[str, float]          # each part from 0 to 1
    reasons: tuple[str, ...]

    def points(self) -> dict[str, float]:
        """What each part added to the total."""
        return {k: round(WEIGHTS[k] * v, 2) for k, v in self.parts.items()}


def score_parts(parts: dict[str, float]) -> Score:
    """Weighted total, priority and reason codes from parts between 0 and 1."""
    if set(parts) != set(WEIGHTS) or any(not 0 <= v <= 1 for v in parts.values()):
        raise ValueError(f"need every part between 0 and 1, got {parts}")
    total = round(sum(WEIGHTS[k] * parts[k] for k in WEIGHTS) + 1e-9, 1)
    priority = P1 if total >= P1_FROM else P2 if total >= P2_FROM else P3
    reasons = tuple(_GOOD[k] for k in WEIGHTS if parts[k] >= 0.99) + tuple(_LOW[k] for k in WEIGHTS if parts[k] < 0.35)
    return Score(total, priority, {k: parts[k] for k in WEIGHTS}, reasons)


def score(e: NormalisedEnquiry, flags: Flags, hints: SpecHints, account: Account | None, repeat: bool,
          value: Decimal | None, zone: str | None) -> Score:
    """Score one enquiry. `zone` is the freight zone of the buyer's state."""
    soon = hints.urgent or (hints.days_to_need is not None and hints.days_to_need <= URGENT_DAYS)
    business_email = bool(e.email) and not e.free_mail
    s = score_parts({
        "niche": _NICHE.get(flags.niche, 0.0) if flags.genuine else 0.0,
        "value": UNKNOWN_VALUE if value is None else round(float(min(Decimal(1), value / FULL_VALUE)), 3),
        "geo": _ZONE.get(zone, _ZONE["C"]),
        "buyer": round(0.4 * bool(e.company) + 0.4 * bool(account and account.has_gstin) + 0.2 * business_email, 2),
        "spec": round(hints.completeness, 3),
        "repeat": float(repeat),
        "urgency": float(soon),
    })
    # Only the place in the queue changes: the points stay as they are, and nobody is rejected.
    if not repeat and value is not None and value < MIN_ORDER:
        return replace(s, priority=P3, reasons=s.reasons + (SMALL_NEW_BUYER,))
    return s
