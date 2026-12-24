"""Everything Phase 3 decides about a set of leads, in one pure function (step 3.11).

clean lead -> repeat? -> flags -> spec hints -> account -> rough value -> gate -> score
No database, no clock and no AI in here: the same leads always give the same decisions.
"""
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from core.leads.dedupe import find_duplicates, ref
from core.leads.flags import Flags, flag
from core.leads.interest import Interest, gate
from core.leads.match import Crm, Match
from core.leads.normalise import NormalisedEnquiry
from core.leads.score import RULES_VERSION, Score, score
from core.leads.spec_hints import SpecHints, read_hints
from core.leads.value import PriceBook, order_value

PIPELINE_VERSION = f"phase3-v1/{RULES_VERSION}"
MERGED = "merged"


@dataclass(frozen=True)
class LeadDecision:
    lead: NormalisedEnquiry
    duplicate_of: str | None
    flags: Flags
    hints: SpecHints
    match: Match
    repeat_buyer: bool
    value: Decimal | None
    interest: Interest
    score: Score

    @property
    def action(self) -> str:
        """A repeat enquiry is worked under the first one, so it is never actioned on its own."""
        return MERGED if self.duplicate_of else self.interest.action


def decide(leads: Iterable[NormalisedEnquiry], crm: Crm, book: PriceBook) -> list[LeadDecision]:
    """One decision per lead, oldest first. Lead IDs must be unique (the database key makes sure)."""
    leads = {ref(e): e for e in leads}
    out = []
    for d in find_duplicates(leads.values()):
        e = leads[d.ref]
        flags, hints, match = flag(e), read_hints(e.message, e.received_at), crm.match(e)
        repeat = crm.is_repeat(match.account, e.received_at)
        value = order_value(hints, e.product, e.received_at, e.state, book)
        interest = gate(e.query_type, flags, hints, repeat=repeat,
                        blacklisted=bool(match.account and match.account.blacklisted))
        out.append(LeadDecision(e, d.duplicate_of, flags, hints, match, repeat, value, interest,
                                score(e, flags, hints, match.account, repeat, value, book.zones.get(e.state))))
    return out
