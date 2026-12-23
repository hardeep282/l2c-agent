"""Grade the plain-code spec reader: the baseline the Phase 4 LLM must beat.

Usage:  python -m evals.eval_spec_hints
Scored on enquiries that are NOT in the 500-row gold set. That set is kept
unseen for Phase 4, so the LLM and this baseline can be compared fairly there.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from core.leads.dedupe import ref
from core.leads.flags import buyer_words
from core.leads.spec_hints import read_hints
from evals.leads_data import DATA, enquiries, rows, truth

FIELDS = ("grade", "size_nb_mm", "schedule", "quantity")


def run(data: Path = DATA) -> dict:
    es, ids = enquiries(data)
    key = truth(data)
    held_out = {r["enquiry_id"] for r in rows("eval/requirement_extraction_gold", data)}
    right, total, invented, absent = Counter(), Counter(), Counter(), Counter()
    n = lines_ok = types_ok = types = whole = 0
    misses = []
    for e in es:
        t = key[ids[ref(e)]]
        gold = json.loads(t["gold_requirement"])["lines"]
        if ids[ref(e)] in held_out or t["message_style"] == "vague" or not gold or not buyer_words(e.message):
            continue
        n += 1
        got = read_hints(e.message, e.received_at).lines
        types += len(gold)
        if len(got) != len(gold):
            misses.append(e.message)
            for g in gold:
                total.update(f for f in FIELDS if g[f] is not None)
            continue
        lines_ok += 1
        all_right = True
        for g, h in zip(gold, got):
            types_ok += g["product_type"] == h.product_type
            all_right &= g["product_type"] == h.product_type
            for f in FIELDS:
                have, want = getattr(h, f), g[f]
                all_right &= have == want
                if want is None:
                    absent[f] += 1
                    invented[f] += have is not None
                else:
                    total[f] += 1
                    right[f] += have == want
        whole += all_right
        if not all_right:
            misses.append(e.message)
    return {"n": n, "lines_ok": lines_ok, "types": types, "types_ok": types_ok, "whole": whole,
            "right": right, "total": total, "invented": invented, "absent": absent, "misses": misses}


def main() -> int:
    r = run()
    print(f"Spec-hints baseline over {r['n']} enquiries with a stated requirement (500-row gold set left out)")
    print(f"  right number of lines    {r['lines_ok']}/{r['n']} = {r['lines_ok'] / r['n']:.1%}")
    print(f"  product type             {r['types_ok']}/{r['types']} = {r['types_ok'] / r['types']:.1%}")
    for f in FIELDS:
        print(f"  {f:<24} {r['right'][f]}/{r['total'][f]} = {r['right'][f] / r['total'][f]:.1%}"
              f"   invented when not stated: {r['invented'][f]}/{r['absent'][f]}")
    print(f"  every detail right       {r['whole']}/{r['n']} = {r['whole'] / r['n']:.1%}")
    print("Note: the patterns were written after reading how the generator phrases enquiries, so these scores")
    print("flatter them. Real buyers write in more ways than the generator does.")
    ok = min(r["right"][f] / r["total"][f] for f in FIELDS) >= 0.9
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
