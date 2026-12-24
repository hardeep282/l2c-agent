"""Check step 3.10: the lead score and the rough order value.

Usage:  python -m evals.eval_score
A lead score has no true answer. Three checks instead: does it agree with the score
stored in the history (same formula, but fed by a simulated LLM instead of our
reader), do higher priorities win more, and is the rough value near the real quote.
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from core.leads.dedupe import find_duplicates, ref
from core.leads.flags import CORE, flag
from core.leads.score import P1, P2, P3, score, score_parts
from core.leads.spec_hints import read_hints
from core.leads.value import PriceBook, order_value
from evals.eval_match_gate import load_crm
from evals.leads_data import DATA, enquiries, rows


def load_book(data: Path = DATA) -> PriceBook:
    return PriceBook(rows("reference/products", data), rows("reference/cost_components_monthly", data),
                     rows("reference/freight_zones", data))


def run(data: Path = DATA) -> dict:
    es, ids = enquiries(data)
    crm, book = load_crm(data), load_book(data)
    stored = {r["enquiry_id"]: r for r in rows("leads/lead_scores", data)}
    deals = {d["enquiry_id"]: d for d in rows("deals/deals", data)}
    repeats = {d.ref for d in find_duplicates(es) if d.duplicate_of}
    same = both = aligned = 0
    gaps, ratios = [], []
    outcome, counts = defaultdict(Counter), Counter()
    for e in es:
        i, f = ids[ref(e)], flag(e)
        if ref(e) in repeats or f.niche != CORE or not f.genuine:
            continue
        hints, account = read_hints(e.message, e.received_at), crm.match(e).account
        value = order_value(hints, e.product, e.received_at, e.state, book)
        s = score(e, f, hints, account, crm.is_repeat(account, e.received_at), value, book.zones.get(e.state))
        counts[s.priority] += 1
        if i in stored:
            both += 1
            same += s.priority == stored[i]["priority"]
            gaps.append(abs(s.total - float(stored[i]["icp_score"])))
            # the two parts we compute differently on purpose, taken from the stored score instead
            swapped = {**s.parts, "buyer": float(stored[i]["s_buyer"]), "repeat": float(stored[i]["s_repeat"])}
            aligned += score_parts(swapped).priority == stored[i]["priority"]
        if i in deals:
            outcome[s.priority][deals[i]["status"]] += 1
            quoted = deals[i]["deal_value_quoted_inr"]
            if value and quoted:
                ratios.append(float(value) / float(quoted))
    ratios.sort()
    return {"counts": counts, "both": both, "same": same, "aligned": aligned, "gap": median(gaps), "outcome": outcome, "quotes": len(ratios),
            "ratio": median(ratios), "low": ratios[len(ratios) // 10], "high": ratios[-len(ratios) // 10]}


def main() -> int:
    r = run()
    n = sum(r["counts"].values())
    print(f"Lead score over {n} genuine enquiries for our products (repeats merged)")
    rates = {}
    for p in (P1, P2, P3):
        o = r["outcome"][p]
        deals = sum(o.values())
        rates[p] = o["won"] / deals
        print(f"  {p}  {r['counts'][p]:>5}  {r['counts'][p] / n:6.1%}   {o['won']}/{deals} deals won = {rates[p]:.1%}")
    print(f"  same priority as the stored score: {r['same']}/{r['both']} = {r['same'] / r['both']:.1%}; "
          f"median gap {r['gap']:.1f} points")
    print(f"    with the stored company and repeat-buyer parts: {r['aligned']}/{r['both']} = {r['aligned'] / r['both']:.1%}")
    print("    (the stored score counts a missing company or GSTIN as present, and ignores customers from before")
    print("    the history starts; ours does neither, see A-29)")
    print(f"Rough order value against the quote actually sent ({r['quotes']} deals)")
    print(f"  median {r['ratio']:.2f} of the quote; 8 in 10 between {r['low']:.2f} and {r['high']:.2f}")
    print("Note: in the synthetic history a higher stored score was given a better chance of winning, so the")
    print("win rates show the score is computed sensibly. They do not show that it would predict real buyers.")
    ok = rates[P1] > rates[P2] > rates[P3] and r["aligned"] / r["both"] >= 0.9
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
