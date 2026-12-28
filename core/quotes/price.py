"""From what the buyer asked for to a price per line, with every assumption written down (step 5.1).

Plain code, no AI. The formula itself is the Phase 2 engine; this file only finds the right numbers for it:
which product, which month's cost, which version of the Director's policy, which freight, which terms.
What had to be assumed comes back next to the price, never hidden. If a number is missing there is no price:
NoPrice says why, and a person takes over.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from core.leads.places import CITY_STATE
from core.leads.normalise import normalise_city
from core.leads.requirement import Requirement, RequirementLine
from core.leads.spec_hints import NO_SCHEDULE, LineHint
from core.leads.value import TIERS, dec
from core.pricing.engine import Band, CostInputs, PriceCard, Terms, build_price_card, q2

HOME_STATE = "Odisha"
DEFAULT_SCHEDULE = "S40"                             # A-38
CREDIT_DAYS = (0, 15, 30, 45)                        # what the Director's policies allow
DEFAULT_DAYS, RISK = 30, Decimal("0.01")             # grade B for everybody: there is no credit check yet (A-41)


class NoPrice(ValueError):
    """This request cannot be priced by code. The text says why; a person takes over."""


@dataclass(frozen=True)
class Note:
    """Something assumed or not checked. `card` is for the approver. `buyer` goes on the quote, if he must know it."""
    card: str
    buyer: str | None = None


@dataclass(frozen=True)
class PricedLine:
    sku: str
    name: str
    hsn: str
    gst_rate: Decimal                  # percent
    qty: int
    cost: CostInputs
    tier_discount: Decimal
    card: PriceCard
    policy_id: str
    policy_version: int
    max_concession: Decimal
    cross_subsidy: bool


@dataclass(frozen=True)
class PricedRequest:
    lines: tuple[PricedLine, ...]
    credit_days: int
    priced_for: date                   # the day whose policy counts
    cost_month: str
    deliver_to: str                    # state: decides the freight and the kind of GST
    notes: tuple[Note, ...]


def terms_for(credit_days: int) -> Terms:
    """Full advance costs us no interest and carries no risk (prompt Section 9, value of gets)."""
    if credit_days not in CREDIT_DAYS:
        raise NoPrice(f"{credit_days} credit days are not in the policy: choose {', '.join(map(str, CREDIT_DAYS))}")
    return Terms(credit_days, RISK if credit_days else Decimal(0))


def _day(value: object) -> date | None:
    """A date from the database or from a CSV file. Empty means: no end date."""
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10]) if str(value).strip() else None


class PriceTables:
    """The reference tables a price needs, from the database or from the CSV files."""

    def __init__(self, products: Iterable[Mapping], costs: Iterable[Mapping], freight: Iterable[Mapping], policies: Iterable[Mapping]):
        self.products = {p["sku"]: p for p in products}
        self._sku = {(p["product_type"], str(p["grade"]), int(p["size_nb_mm"]),
                      None if p["product_type"] in NO_SCHEDULE else p["schedule_or_class"]): p["sku"] for p in self.products.values()}
        self._cost = {(c["sku"], c["month"]): c for c in costs}
        self._months = sorted({month for _, month in self._cost})
        self._freight = {f["state"]: dec(f["freight_inr_per_kg"]) for f in freight}
        self._policies: dict[tuple, list] = {}
        for p in policies:
            self._policies.setdefault((p["product_family"], str(p["grade"])), []).append(p)

    def sku(self, line: RequirementLine, schedule: str | None) -> str:
        found = self._sku.get((line.product_type, line.grade, line.size_nb_mm, schedule))
        if found is None:
            raise NoPrice("an item that is not in our price list")
        return found

    def month(self, at: datetime) -> str:
        """The newest cost month known on that day, never a later one."""
        known = [m for m in self._months if m <= f"{at:%Y-%m}"]
        if not known:
            raise NoPrice(f"no costs are known for {at:%B %Y}")
        return known[-1]

    def policy(self, family: str, grade: str, day: date) -> Mapping:
        valid = [p for p in self._policies.get((family, grade), ())
                 if _day(p["valid_from"]) <= day and (_day(p["valid_until"]) is None or day <= _day(p["valid_until"]))]
        if len(valid) != 1:
            raise NoPrice(f"{len(valid)} Director's price policies for {family} {grade} on {day}, exactly one is needed")
        return valid[0]

    def line(self, sku: str, qty: int, at: datetime, state: str, terms: Terms) -> PricedLine:
        """The price card of one line: costs of the month, policy of the day, freight to the state."""
        if state not in self._freight:
            raise NoPrice(f"no freight rate for {state}")
        product, cost = self.products[sku], self._cost.get((sku, self.month(at)))
        if cost is None:
            raise NoPrice(f"no costs for {sku} in {self.month(at)}")
        policy, kg = self.policy(product["family"], str(product["grade"]), at.date()), dec(product["weight_kg"])
        tier = next(discount for at_least, discount in TIERS if qty >= at_least)
        inputs = CostInputs(dec(cost["material_inr"]), dec(cost["conversion_inr"]), dec(cost["packaging_inr"]),
                            q2(kg * self._freight[state]), dec(cost["overhead_rate"]))
        band = Band(dec(policy["m_floor"]), dec(policy["m_target"]), dec(policy["m_anchor"]),
                    kg * dec(policy["floor_inr_per_kg"]), kg * dec(policy["ceiling_inr_per_kg"]), tier)
        return PricedLine(sku, _name(product), str(product["hsn"]), dec(product["gst_rate_pct"]), qty, inputs, tier,
                          build_price_card(inputs, terms, band), policy["policy_id"], int(policy["version"]),
                          dec(policy["max_total_concession_pct"]), str(policy["cross_subsidy_allowed"]).lower() in ("true", "t"))


def _name(product: Mapping) -> str:
    """The listing name buyers know, with the pressure class where the listing leaves it out."""
    name, rating = product["indiamart_listing_name"], str(product["schedule_or_class"])
    return name if rating in name or not rating.startswith("Class") else f"{name}, {rating}"


def price_request(read: Requirement, at: datetime, buyer_state: str | None, tables: PriceTables,
                  page: LineHint | None = None, credit_days: int = DEFAULT_DAYS) -> PricedRequest:
    """Price every item of a 'ready' requirement as of the moment the lead arrived. All items or none."""
    terms, notes = terms_for(credit_days), []
    if not read.lines:
        raise NoPrice("no item to price")
    state = _deliver_to(read, buyer_state, notes)
    lines = []
    for n, x in enumerate(read.lines, 1):
        if None in (x.product_type, x.grade, x.size_nb_mm, x.quantity):
            raise NoPrice(f"item {n} is not complete")
        lines.append(tables.line(tables.sku(x, _schedule(n, x, page, notes)), x.quantity, at, state, terms))
        if x.product_type in ("REDC", "REDE"):
            small = f"{x.small_end_nb_mm} NB" if x.small_end_nb_mm else "not stated"
            notes.append(Note(f"item {n}: reducer, small end {small}. Our price list only knows the large end",
                              f"Item {n}: small end of the reducer {small}" + ("" if x.small_end_nb_mm else ", please confirm") + "."))
    month = tables.month(at)
    if month != f"{at:%Y-%m}":
        notes.append(Note(f"the newest costs we have are from {month}, the lead is from {at:%Y-%m}"))
    _more_notes(read, credit_days, notes)
    return PricedRequest(tuple(lines), credit_days, at.date(), month, state, tuple(notes))


def _deliver_to(read: Requirement, buyer_state: str | None, notes: list[Note]) -> str:
    """The state the goods go to. The delivery city decides, if we know it; otherwise the buyer's own state."""
    if read.delivery_city:
        city, known = normalise_city(read.delivery_city)
        if known:
            state = CITY_STATE[city]
            if state != buyer_state:
                notes.append(Note(f"freight and GST for {state}, because the goods go to {city}; the buyer is in {buyer_state or 'an unknown state'}"))
            return state
        notes.append(Note(f"delivery city '{read.delivery_city}' is not in our list: freight is for the buyer's own state, please check"))
    if not buyer_state:
        raise NoPrice("the state is not known, so neither freight nor GST can be worked out")
    if not read.delivery_city:
        notes.append(Note(f"no delivery city stated: freight and GST for the buyer's state, {buyer_state}",
                          f"Delivery in {buyer_state} assumed."))
    return buyer_state


def _schedule(n: int, x: RequirementLine, page: LineHint | None, notes: list[Note]) -> str | None:
    """SCH 10 or SCH 40: from the message, else from the page the buyer clicked, else SCH 40 (A-38). Never silently."""
    if x.product_type in NO_SCHEDULE:
        return None
    if x.schedule:
        return x.schedule
    if page is not None and page.product_type == x.product_type and page.schedule:
        notes.append(Note(f"item {n}: SCH {page.schedule[1:]} taken from the product page the buyer clicked",
                          f"Item {n}: SCH {page.schedule[1:]} assumed, please confirm."))
        return page.schedule
    notes.append(Note(f"item {n}: SCH {DEFAULT_SCHEDULE[1:]} assumed, the buyer did not say",
                      f"Item {n}: SCH {DEFAULT_SCHEDULE[1:]} assumed, please confirm."))
    return DEFAULT_SCHEDULE


def _more_notes(read: Requirement, credit_days: int, notes: list[Note]) -> None:
    """What was not checked. A quote that looks finished must not hide a guess."""
    notes.append(Note("stock not checked", "Subject to stock at the time of order."))
    if credit_days:
        notes.append(Note(f"{credit_days} days credit and 1% risk assumed: no credit check was made"))
    if read.certifications:
        names = ", ".join("another certificate" if c == "OTHER" else c for c in read.certifications)
        notes.append(Note(f"the buyer asks for {names}: no extra cost for it is in the price",
                          f"Certificates asked for: {names}. To be confirmed; any extra charge is not included."))
    if read.needed_by or read.needed_in_days is not None or read.urgent:
        when = str(read.needed_by) if read.needed_by else f"in {read.needed_in_days} days" if read.needed_in_days is not None else "urgently"
        notes.append(Note(f"needed {when}: lead time not checked", "Delivery date to be confirmed."))
    if read.budget_inr_per_pc:
        notes.append(Note(f"the buyer named a budget of Rs {read.budget_inr_per_pc} per piece"))
