"""What we know about the buyer, from before the lead arrived. Plain code, no AI (step 5.2).

Two things: the facts the guardrail wants (key account, orders in the last 12 months), and whether his last
deal was "advance only". Nothing after the lead's own time is looked at, so an old lead is judged as it was then.
"""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime
from decimal import Decimal

from core.leads.value import dec
from core.pricing.guardrail import AccountContext

ADVANCE_ONLY = "D"                 # the credit grade of the old deals that means: pay first (A-06)


def _time(value: object) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _year_before(at: datetime) -> datetime:
    try:
        return at.replace(year=at.year - 1)
    except ValueError:             # 29 February
        return at.replace(year=at.year - 1, day=28)


class History:
    def __init__(self, orders: Iterable[Mapping], deals: Iterable[Mapping]):
        self._orders, self._grades = defaultdict(list), defaultdict(list)
        for o in orders:
            self._orders[o["account_id"]].append((_time(o["order_date"]), dec(o["order_value_taxable_inr"])))
        for d in deals:
            if d["credit_grade"]:
                self._grades[d["account_id"]].append((_time(d["created_at"]), d["credit_grade"]))

    def context(self, account_id: str | None, key_account: bool, repeat: bool, at: datetime) -> AccountContext:
        recent = [value for when, value in self._orders.get(account_id, ()) if _year_before(at) <= when < at]
        return AccountContext(is_repeat=repeat, is_key_account=key_account, orders_last_12m=len(recent),
                              value_last_12m=sum(recent, Decimal(0)))

    def paid_in_advance(self, account_id: str | None, at: datetime) -> bool:
        """Was his latest graded deal before this lead 'advance only'?"""
        before = [x for x in self._grades.get(account_id, ()) if x[0] < at]
        return bool(before) and max(before)[1] == ADVANCE_ONLY
