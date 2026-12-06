

"""Grade step 3.7 duplicate detection against the dataset's answer key.

Usage:  python -m evals.eval_dedupe
Cleans every enquiry (step 3.6), finds duplicates (step 3.7), and only then opens
eval/dedupe_truth.csv (219 known repeats) to score the result. A pair counts as
correct only if we link the repeat to the same first enquiry the key names.
"""
import csv
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from core.leads.dedupe import find_duplicates, ref
from core.leads.normalise import RawEnquiry, normalise

DATA = Path("data/l2c_dataset")


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load(data: Path = DATA):
    """Cleaned enquiries plus a map from our ref back to the dataset's enquiry_id."""
    enquiries, ids = [], {}
    for r in _rows(data / "leads" / "enquiries.csv"):
        e = normalise(RawEnquiry(
            source=r["source"], source_id=r["source_query_id"],
            received_at=datetime.fromisoformat(r["received_at"]), name=r["sender_name"],
            mobile=r["sender_mobile_raw"], email=r["sender_email"], company=r["sender_company"],
            city=r["sender_city_raw"], state=r["sender_state"], pincode=r["sender_pincode"],
            product=r["product_name"], message=r["message"]))
        enquiries.append(e)
        ids[ref(e)] = r["enquiry_id"]
    return enquiries, ids


def score(decisions, ids, truth) -> dict:
    pred = {ids[d.ref]: ids[d.duplicate_of] for d in decisions if d.duplicate_of}
    tp = sum(truth.get(k) == v for k, v in pred.items())
    return {"flagged": len(pred), "tp": tp, "fp": len(pred) - tp, "fn": len(truth) - tp,
            "precision": tp / len(pred) if pred else 0.0, "recall": tp / len(truth)}


def run(data: Path = DATA) -> dict:
    enquiries, ids = load(data)
    truth = {r["enquiry_id"]: r["is_duplicate_of"] for r in _rows(data / "eval" / "dedupe_truth.csv")}
    phone_only = [replace(e, product="any") for e in enquiries]
    return {
        "n": len(enquiries), "truth": len(truth),
        "final": score(find_duplicates(enquiries), ids, truth),
        "no_quantity_check": score(find_duplicates(enquiries, check_quantities=False), ids, truth),
        "phone_only": score(find_duplicates(phone_only, check_quantities=False), ids, truth),
        "windows": {h: score(find_duplicates(enquiries, timedelta(hours=h)), ids, truth)
                    for h in (24, 48, 72, 168)},
    }


def _line(name: str, s: dict) -> str:
    return (f"  {name:<34} flagged {s['flagged']:>4}  right {s['tp']:>3}  wrong {s['fp']:>3}  "
            f"missed {s['fn']:>3}  precision {s['precision']:6.1%}  recall {s['recall']:6.1%}")


def main() -> int:
    r = run()
    print(f"Dedupe eval over {r['n']} enquiries; answer key lists {r['truth']} repeats")
    print(_line("phone only (baseline)", r["phone_only"]))
    print(_line("phone + product, 48h", r["no_quantity_check"]))
    print(_line("+ quantity conflict check (final)", r["final"]))
    print("Window size, final rules:")
    for h, s in r["windows"].items():
        print(_line(f"{h} hours", s))
    print("Note: the data was generated with repeats 2-48 hours apart, same phone, same product and")
    print("the same quantities, so a perfect score shows the rules capture that definition; it is not")
    print("a real-world accuracy figure. Wrong links (precision) cost more than misses: a wrong link")
    print("could hide a genuine new order, a miss only means a second call.")
    f = r["final"]
    ok = f["precision"] >= 0.95 and f["recall"] >= 0.95
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())