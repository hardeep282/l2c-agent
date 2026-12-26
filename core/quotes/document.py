"""The quote draft as a page a buyer could read (step 5.5). Plain code, no AI, and nothing here can send it.

BuyerQuote is the lock: it has no field for a cost, a margin, a floor, a target or a name inside our company,
so none of them can be printed by mistake. The one name on the page is the sales contact below (ADR-050). Text from outside is escaped before it goes into the page.
"""
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from html import escape

from core.quotes.money import inr
from core.quotes.price import HOME_STATE

SELLER = "Demo Industries Pvt Ltd"
# Whom the buyer can call. Made up. A real number never goes into this public repository: read it from .env then (ADR-050).
CONTACT = "Subhash Patnaik, Sales Manager"
CONTACT_PHONE = "+91 00000 00000 (made-up number)"
PAISA = Decimal("0.01")


@dataclass(frozen=True)
class QuoteItem:
    name: str
    hsn: str
    qty: int
    price: Decimal
    gst_rate: Decimal

    @property
    def amount(self) -> Decimal:
        return self.price * self.qty


@dataclass(frozen=True)
class BuyerQuote:
    number: str
    version: int
    made: date
    valid_until: date
    company: str | None
    city: str | None
    deliver_to: str
    credit_days: int
    items: tuple[QuoteItem, ...]
    remarks: tuple[str, ...]


@dataclass(frozen=True)
class Tax:
    name: str
    rate: Decimal
    amount: Decimal


def taxes(items: Sequence[QuoteItem], deliver_to: str, home: str = HOME_STATE) -> tuple[Tax, ...]:
    """Same state: CGST and SGST, half each. Another state: IGST (IGST Act, sections 7, 8 and 10). To be checked by a CA."""
    out = []
    for rate in sorted({x.gst_rate for x in items}):
        base = sum((x.amount for x in items if x.gst_rate == rate), Decimal(0))
        parts = (("CGST", rate / 2), ("SGST", rate / 2)) if deliver_to == home else (("IGST", rate),)
        out += [Tax(name, r, (base * r / 100).quantize(PAISA, rounding=ROUND_HALF_UP)) for name, r in parts]
    return tuple(out)


def payment(credit_days: int) -> str:
    return f"{credit_days} days from the date of invoice" if credit_days else "100% advance"


CSS = """body{font:14px/1.5 system-ui,Arial,sans-serif;color:#1a1a1a;background:#fff;max-width:820px;margin:32px auto;padding:0 20px}
h1{font-size:24px;margin:0}.draft{border:2px solid #b00020;color:#b00020;padding:8px 12px;font-weight:700;margin:16px 0}
table{border-collapse:collapse;width:100%;margin:16px 0}th,td{border-bottom:1px solid #ccc;padding:7px 8px;text-align:left}
.n{text-align:right;white-space:nowrap}.sum td{border:0}.total td{font-weight:700;border-top:2px solid #1a1a1a}.small{color:#555;font-size:12px}"""


def render(q: BuyerQuote) -> str:
    """A self-contained HTML page. Open it in a browser; print it to get a PDF."""
    e = lambda text: escape(str(text))  # noqa: E731
    net = sum((x.amount for x in q.items), Decimal(0))
    tax = taxes(q.items, q.deliver_to)
    rows = "\n".join(f"<tr><td>{n}</td><td>{e(x.name)}</td><td>{e(x.hsn)}</td><td class=n>{x.qty} pcs</td><td class=n>{inr(x.price, True)}</td>"
                     f"<td class=n>{inr(x.amount, True)}</td></tr>" for n, x in enumerate(q.items, 1))
    sums = [("Taxable value", net), *((f"{t.name} {t.rate.normalize():f}%", t.amount) for t in tax)]
    total = "\n".join(f"<tr class=sum><td colspan=5 class=n>{e(k)}</td><td class=n>{inr(v, True)}</td></tr>" for k, v in sums)
    remarks = "\n".join(f"<li>{e(r)}</li>" for r in q.remarks)
    where = ", ".join(e(x) for x in (q.company, q.city) if x) or "the buyer"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>DRAFT quotation {e(q.number)}</title><style>{CSS}</style></head><body>
<h1>Quotation {e(q.number)}, version {q.version}</h1>
<p>{e(SELLER)}, {e(HOME_STATE)}<br>Your contact: <b>{e(CONTACT)}</b>, phone {e(CONTACT_PHONE)}</p>
<div class=draft>DRAFT. Approved inside the company, not sent to anybody. Not a tax invoice. All data is synthetic.</div>
<p>For: <b>{where}</b><br>Date: {q.made:%d %b %Y}<br>Valid until: {q.valid_until:%d %b %Y}</p>
<table><tr><th>#</th><th>Item</th><th>HSN</th><th class=n>Quantity</th><th class=n>Rate (Rs)</th><th class=n>Amount (Rs)</th></tr>
{rows}
{total}
<tr class=total><td colspan=5 class=n>Total</td><td class=n>{inr(net + sum((t.amount for t in tax), Decimal(0)), True)}</td></tr></table>
<p>Payment: {e(payment(q.credit_days))}<br>Delivery: freight to {e(q.deliver_to)} included<br>Place of supply: {e(q.deliver_to)}</p>
<h3>Please note</h3>
<ul>
{remarks}
</ul>
<p class=small>An order is binding only after our written confirmation.</p>
</body></html>
"""
