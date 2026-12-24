"""Rough order value of an enquiry, for ranking only (step 3.10).

Plain code, no AI. It reuses the Phase 2 pricing engine at the target price, with
the cost month the enquiry arrived in. This number is never shown to a buyer: a
real quote needs the Director's band, the buyer's credit terms and stock.
"""
from datetime import datetime
from decimal import Decimal
from typing import Iterable, Mapping

from core.leads.spec_hints import NO_SCHEDULE, LineHint, SpecHints, read_line
from core.pricing.engine import Band, CostInputs, Terms, build_price_card

DEFAULT_GRADE, DEFAULT_SCHEDULE = "304", "S40"           # the usual choice when the buyer does not say
DEFAULT_TERMS = Terms(credit_days=30, risk_rate=Decimal("0.01"))  # credit grade B (A-06)
TIERS = ((2000, Decimal("0.06")), (500, Decimal("0.03")), (0, Decimal("0")))  # A-05


def dec(value: object) -> Decimal:
    return Decimal(str(value))


class PriceBook:
    """Target price per piece for any product, grade, size and schedule, by month."""

    def __init__(self, products: Iterable[Mapping], costs: Iterable[Mapping], freight: Iterable[Mapping]):
        self._sku = {}
        self._weight = {}
        for p in products:
            schedule = None if p["product_type"] in NO_SCHEDULE else p["schedule_or_class"]
            self._sku[(p["product_type"], str(p["grade"]), int(p["size_nb_mm"]), schedule)] = p["sku"]
            self._weight[p["sku"]] = dec(p["weight_kg"])
        self._cost = {(c["sku"], c["month"]): c for c in costs}
        self._months = sorted({month for _, month in self._cost})
        self._freight = {f["state"]: dec(f["freight_inr_per_kg"]) for f in freight}
        self.zones = {f["state"]: f["freight_zone"] for f in freight}

    def _month(self, at: datetime) -> str | None:
        """The latest cost month known at that time, never a later one."""
        known = [m for m in self._months if m <= at.strftime("%Y-%m")]
        return known[-1] if known else None

    def unit_price(self, line: LineHint, at: datetime, state: str | None) -> Decimal | None:
        schedule = None if line.product_type in NO_SCHEDULE else (line.schedule or DEFAULT_SCHEDULE)
        sku = self._sku.get((line.product_type, line.grade or DEFAULT_GRADE, line.size_nb_mm, schedule))
        month = self._month(at)
        if sku is None or month is None:
            return None
        c = self._cost[(sku, month)]
        freight = self._weight[sku] * self._freight.get(state, max(self._freight.values()))
        tier = next(d for at_least, d in TIERS if (line.quantity or 0) >= at_least)
        card = build_price_card(
            CostInputs(dec(c["material_inr"]), dec(c["conversion_inr"]), dec(c["packaging_inr"]), freight,
                       dec(c["overhead_rate"])), DEFAULT_TERMS, Band(tier_discount=tier))
        return card.target_price


def fill_from_listing(line: LineHint, listing: str | None) -> LineHint:
    """Use the product page the buyer clicked for details they left out, if it is the same product."""
    page = read_line(listing) if listing else None
    if page is None or page.product_type != line.product_type:
        return line
    return LineHint(line.product_type, line.grade or page.grade, line.size_nb_mm or page.size_nb_mm,
                    line.schedule or page.schedule, line.quantity)


def order_value(hints: SpecHints, listing: str | None, at: datetime, state: str | None,
                book: PriceBook) -> Decimal | None:
    """Estimated Rs value of the lines that state a quantity; None when none can be priced."""
    total = Decimal(0)
    for line in hints.lines:
        full = fill_from_listing(line, listing)
        price = book.unit_price(full, at, state) if full.quantity else None
        if price is not None:
            total += price * full.quantity
    return total or None
