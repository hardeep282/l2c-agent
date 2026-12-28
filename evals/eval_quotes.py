"""make eval-quotes: are the quotes of Phase 5 worked out right? (step 5.6)

Usage:  python -m evals.eval_quotes
Free, no LLM, no database: it reads the CSV files. Three checks against things that already exist, and one count:
  1. first quotes of the old deals: does our lookup find the same costs and prices again?
  2. old invoices: does our GST split give the same amounts?
  3. every synthetic lead that is ready: does it get a price, who would have to approve it, what had to be assumed?
Written to docs/reports/phase5_quotes.md.
"""
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from statistics import median

from core.leads.clarify import READY, next_step, reply_language
from core.leads.pipeline import decide
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.spec_hints import read_line
from core.leads.value import dec
from core.pricing.approval import Approver
from core.pricing.engine import Terms, q2
from core.pricing.guardrail import Verdict
from core.quotes.account import History
from core.quotes.card import WHO
from core.quotes.document import PAISA, QuoteItem, taxes
from core.quotes.draft import ReadyLead, opening_draft
from core.quotes.money import inr
from core.quotes.price import NoPrice, PriceTables
from evals.eval_match_gate import load_crm
from evals.eval_score import load_book
from evals.leads_data import DATA, enquiries, rows
from evals.report_file import save

REPORT = Path("docs/reports/phase5_quotes.md")
RISK = {"A": "0.005", "B": "0.01", "C": "0.015", "D": "0"}         # A-06; D pays first


def tables() -> PriceTables:
    return PriceTables(rows("reference/products"), rows("reference/cost_components_monthly"), rows("reference/freight_zones"),
                       rows("reference/price_policies"))


def old_quotes(book: PriceTables) -> Counter:
    """Price every line of every first quote again, only from sku, pieces, date, state and terms of the deal."""
    deals = {d["deal_id"]: d for d in rows("deals/deals")}
    state = {a["account_id"]: a["state"] for a in rows("crm/accounts")}
    quotes = {q["quote_id"]: q for q in rows("deals/quotes") if q["version"] == "1"}
    out = Counter()
    for x in rows("deals/quote_lines"):
        if x["version"] != "1":
            continue
        q = quotes[x["quote_id"]]
        deal = deals[q["deal_id"]]
        got = book.line(x["sku"], int(x["qty"]), datetime.fromisoformat(q["created_at"]), state[deal["account_id"]],
                        Terms(int(q["credit_days"]), dec(RISK[deal["credit_grade"]])))
        out["lines"] += 1
        gaps = [abs(q2(have) - q2(dec(x[k]))) for have, k in ((got.cost.material, "material"), (got.cost.conversion, "conversion"),
                                                              (got.cost.packaging, "packaging"), (got.cost.freight, "freight"))]
        out["costs"] += not any(gaps)
        out["paisa"] += sum(gaps) == PAISA                  # freight of exactly half a paisa, see the report
        out["prices"] += (got.card.floor_price, got.card.target_price, got.card.anchor_price) == tuple(
            dec(x[k]) for k in ("floor_price", "target_price", "anchor_price"))
        out["opened"] += dec(x["offered_unit_price"]) == got.card.anchor_price
    return out


def old_invoices() -> Counter:
    out = Counter()
    for i in rows("o2c/invoices"):
        item = QuoteItem("x", "7307", 1, dec(i["taxable_value_inr"]), Decimal(18))
        got = {t.name: t.amount for t in taxes((item,), i["place_of_supply"])}
        want = {k.upper(): q2(dec(i[f"{k}_inr"])) for k in ("cgst", "sgst", "igst") if dec(i[f"{k}_inr"])}
        out["invoices"] += 1
        out["same"] += got == want
    return out


def ready_leads() -> list[ReadyLead]:
    """The leads next_step() calls ready, read by free code. The same facts the database would give."""
    es, _ = enquiries()
    history, plain, out = History(rows("o2c/sales_orders"), rows("deals/deals")), PlainCodeExtractor(), []
    for d in decide(es, load_crm(), load_book()):
        if d.action not in ("shortlist", "ask_details"):
            continue
        e, a = d.lead, d.match.account
        read = plain.extract(e.message, e.received_at).requirement
        if next_step(read, reply_language(e.message), read_line(e.product) if e.product else None).action != READY:
            continue
        number = a.account_id if a else None
        out.append(ReadyLead(e.source, e.source_id, e.received_at, e.message, e.product, e.company, e.city, e.state, d.score.priority, read, (),
                             history.context(number, bool(a and a.key_account), d.repeat_buyer, e.received_at),
                             history.paid_in_advance(number, e.received_at)))
    return out


def count(leads: list[ReadyLead], book: PriceTables) -> dict:
    n, who, why, values, reasons = Counter(), Counter(), Counter(), [], Counter()
    for lead in leads:
        n["ready"] += 1
        try:
            d = opening_draft(lead, book)
        except NoPrice as exc:
            reasons[str(exc)] += 1
            continue
        n["priced"] += 1
        who[d.offer.approver] += 1
        why[(d.offer.approver, d.offer.why_approver)] += 1
        values.append(d.offer.value)
        n["allowed"] += d.offer.verdict is Verdict.ALLOW
        n["minimum"] += d.offer.below_minimum
        n["minimum_target"] += d.offer.target < 50_000
        text = " / ".join(x.card for x in d.notes)
        n["sch40"] += "SCH 40 assumed" in text
        n["page"] += "taken from the product page" in text
        n["advance"] += lead.paid_in_advance
        n["reducer"] += "reducer" in text
        n["several"] += len(d.priced.lines) > 1
    return {"n": n, "who": who, "why": why, "values": values, "reasons": reasons}


def report(q: Counter, i: Counter, c: dict) -> str:
    n, share = c["n"], lambda k: f"{k / c['n']['priced']:.0%}" if k else "0%"
    out = ["# Phase 5: quote drafts", "",
           "Written by `make eval-quotes`. Plain code, no LLM call, nothing sent. **All data is synthetic (seed 42).**", "",
           "## Does the lookup find the right numbers?", "", "| Check | Result | What it does not show |", "|---|---|---|",
           f"| First quotes of old deals, same material, making, packing and freight cost | {q['costs']:,} of {q['lines']:,} lines | "
           "That the costs are realistic. One generator made the tables and the quotes |",
           f"| Of the others, off by one paisa of freight | {q['paisa']:,} of {q['lines'] - q['costs']:,} lines | See the note below |",
           f"| The same lines, same floor, target and anchor | {q['prices']:,} of {q['lines']:,} lines | Anything about winning the order |",
           f"| Old first quotes that opened at the anchor | {q['opened']:,} of {q['lines']:,} lines | That the anchor is the best opening price |",
           f"| GST split on old invoices, to the paisa | {i['same']:,} of {i['invoices']:,} invoices | That the tax rule is right for real use: ask a CA |", "",
           "Note on the paisa: freight such as Rs 0.945 a piece lies exactly between two paise. Our code rounds it up, in Decimal. The old quotes "
           "were made with floating-point numbers, which rounded it down. In one line this moves a price by one rupee. The rule for money (ADR-002) "
           "was not changed to hide the difference.", "",
           "## Every synthetic lead that is ready", "",
           f"{n['ready']:,} leads, read by free code. {n['priced']:,} get a price, {n['ready'] - n['priced']:,} go to a person because code can't price them. "
           "Opening price, 30 days credit, costs of the day the lead arrived.", "",
           "| Who has to say yes | Leads | Share |", "|---|---|---|"]
    out += [f"| {WHO[a]} | {c['who'][a]:,} | {c['who'][a] / n['priced']:.1%} |" for a in Approver]
    out += ["", "| Why | Leads |", "|---|---|"]
    out += [f"| {WHO[a]}: {why} | {k:,} |" for (a, why), k in c["why"].most_common()]
    out += ["", "| On the card | Leads | Share |", "|---|---|---|"]
    out += [f"| {name} | {n[k]:,} | {share(n[k])} |" for name, k in (
        ("Below the minimum order of Rs 50,000 at the opening price", "minimum"), ("SCH 40 assumed", "sch40"),
        ("Schedule taken from the page the buyer clicked", "page"), ("Reducer, small end only noted", "reducer"),
        ("Warning: last deal was advance only", "advance"))]
    out += ["", f"The middle order is worth Rs {inr(median(c['values']))} at the opening price. {n['several']:,} drafts have more than one line. "
            f"At the target price {n['minimum_target']:,} would be below the minimum order.", "",
            "What this does not show: how real buyers write, whether they accept the price, whether the goods are in stock, and how long a "
            "person needs for a card. The guardrail says ALLOW to every opening price here, because the opening price is the anchor; "
            "its refusals are tested in `tests/test_quotes_offer.py`."]
    return "\n".join(out) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not DATA.exists():
        print("The dataset is missing. Create it first, see the README.")
        return 1
    book = tables()
    q, i, c = old_quotes(book), old_invoices(), count(ready_leads(), book)
    n = c["n"]
    print(f"old first quotes: same costs {q['costs']} of {q['lines']} ({q['paisa']} are off by one paisa), same prices {q['prices']} of {q['lines']}")
    print(f"old invoices: same GST {i['same']} of {i['invoices']}")
    print(f"ready leads: priced {n['priced']} of {n['ready']}, allowed by the guardrail {n['allowed']}")
    print("approvals: " + ", ".join(f"{WHO[a]} {c['who'][a]}" for a in Approver))
    print(f"below minimum order {n['minimum']}, SCH 40 assumed {n['sch40']}, advance only last time {n['advance']}")
    save(REPORT, report(q, i, c))
    ok = q["costs"] + q["paisa"] == q["lines"] and q["lines"] - q["prices"] <= 1 and i["same"] == i["invoices"] and n["priced"] == n["ready"] == n["allowed"]
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
