"""Grade step 3.9: account matching and the interest gate.

Usage:  python -m evals.eval_match_gate
Matching is scored against truth/enquiry_truth.csv, first as it is, then with the
best keys hidden one after another, because the easy key (mobile) hides how good
the fallbacks are. The gate has no answer key, so its table is a description.
"""
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

from core.leads.dedupe import find_duplicates, ref
from core.leads.flags import flag
from core.leads.interest import MEDIUM, NOBODY, STRONG, WEAK, gate
from core.leads.match import NONE, Crm
from core.leads.spec_hints import read_hints
from evals.leads_data import DATA, enquiries, rows, truth


def load_crm(data: Path = DATA) -> Crm:
    return Crm(rows("crm/accounts", data), rows("crm/contacts", data), rows("o2c/sales_orders", data))


def score_matching(es, ids, key, crm) -> dict:
    out = Counter()
    for e in es:
        m = crm.match(e)
        out["n"] += 1
        out["method:" + m.method] += 1
        if m.method == NONE:
            out["ambiguous" if m.ambiguous else "unmatched"] += 1
        else:
            out["right" if m.account.account_id == key[ids[ref(e)]]["true_account_id"] else "wrong"] += 1
    return dict(out)


def run(data: Path = DATA) -> dict:
    es, ids = enquiries(data)
    key, crm = truth(data), load_crm(data)
    no_mobile = [replace(e, mobile=None) for e in es]
    name_only = [replace(e, mobile=None, email=None, email_domain=None, free_mail=False) for e in es]
    matching = {"all keys": score_matching(es, ids, key, crm),
                "mobile hidden": score_matching(no_mobile, ids, key, crm),
                "mobile and email hidden": score_matching(name_only, ids, key, crm)}

    status = {d["enquiry_id"]: d["status"] for d in rows("deals/deals", data)}
    repeats = {d.ref for d in find_duplicates(es) if d.duplicate_of}
    levels, actions, reasons = Counter(), Counter(), Counter()
    outcome = defaultdict(Counter)
    for e in es:
        if ref(e) in repeats:
            continue
        m = crm.match(e)
        g = gate(e.query_type, flag(e), read_hints(e.message, e.received_at),
                 repeat=crm.is_repeat(m.account, e.received_at),
                 blacklisted=bool(m.account and m.account.blacklisted))
        levels[g.level] += 1
        actions[g.action] += 1
        reasons[g.reasons[0]] += 1
        outcome[g.level][status.get(ids[ref(e)], "no deal")] += 1
    return {"matching": matching, "levels": levels, "actions": actions, "reasons": reasons, "outcome": outcome}


def main() -> int:
    r = run()
    print("Account matching against the true account")
    for name, s in r["matching"].items():
        joined = s.get("right", 0) + s.get("wrong", 0)
        print(f"  {name:<26} joined {joined:>4} of {s['n']}  right {s.get('right', 0):>4}  wrong {s.get('wrong', 0):>3}  "
              f"precision {s.get('right', 0) / joined:6.1%}  left alone {s['n'] - joined} "
              f"({s.get('ambiguous', 0)} because several accounts fit)")
    n = sum(r["levels"].values())
    print(f"Interest gate over {n} enquiries (repeats already merged)")
    for level in (STRONG, MEDIUM, WEAK, NOBODY):
        o = r["outcome"][level]
        deals = o["won"] + o["lost"] + o["open"]
        won = f"{o['won']}/{deals} deals won = {o['won'] / deals:.1%}" if deals else "no deals"
        print(f"  {level:<8}{r['levels'][level]:>6}  {r['levels'][level] / n:6.1%}   {won}")
    print("  next action: " + ", ".join(f"{k} {v}" for k, v in r["actions"].most_common()))
    print("Note: the gate has no answer key. The win rates only describe the synthetic history, where wins were")
    print("drawn from a model that knows about repeat buyers and lead score, not about this gate.")
    s = r["matching"]["mobile hidden"]
    ok = r["matching"]["all keys"].get("wrong", 0) == 0 and s["right"] / (s["right"] + s.get("wrong", 0)) >= 0.99
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
