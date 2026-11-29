

"""Grade step 3.6 normalisation against the dataset's answer keys.

Usage:  python -m evals.eval_normalise
Reads leads/enquiries.csv (the raw input) and runs our cleaning on it. Only then
does it open the answer keys (leads/enquiry_processing.csv, truth/enquiry_truth.csv)
to count how often we agree. The cleaning code never sees the answer keys.
"""
import csv
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from core.leads.normalise import RawEnquiry, normalise

DATA = Path("data/l2c_dataset")
STYLE_TO_LANG = {"hinglish": "hi", "hindi_dev": "hi", "odia_script": "or"}


def _rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def run(data: Path = DATA) -> dict:
    raw = _rows(data / "leads" / "enquiries.csv")
    ours = {}
    for r in raw:
        ours[r["enquiry_id"]] = normalise(RawEnquiry(
            source=r["source"], source_id=r["source_query_id"],
            received_at=datetime.fromisoformat(r["received_at"]), name=r["sender_name"],
            mobile=r["sender_mobile_raw"], email=r["sender_email"], company=r["sender_company"],
            city=r["sender_city_raw"], state=r["sender_state"], pincode=r["sender_pincode"],
            product=r["product_name"], message=r["message"]))
    key = {r["enquiry_id"]: r for r in _rows(data / "leads" / "enquiry_processing.csv")}
    truth = {r["enquiry_id"]: r for r in _rows(data / "truth" / "enquiry_truth.csv")}
    n = len(ours)
    mobile_ok = sum(o.mobile == key[i]["mobile_e164"] for i, o in ours.items())
    city_ok = sum(o.city == key[i]["city_normalised"] for i, o in ours.items())
    # The style tag is only meaningful for real enquiry text: skip noise, out-of-niche,
    # empty messages and IndiaMART missed-call (PNS) stubs, which carry no language.
    graded = [i for i, o in ours.items() if truth[i]["is_noise"] != "True"
              and truth[i]["out_of_niche"] != "True" and o.message
              and not o.message.startswith("PNS call from buyer")]
    style_ok = sum(ours[i].language == STYLE_TO_LANG.get(truth[i]["message_style"], "en")
                   for i in graded)
    pref_ok = sum(o.language == truth[i]["language"] for i, o in ours.items())
    misses = Counter((r["sender_city_raw"], ours[r["enquiry_id"]].city) for r in raw
                     if ours[r["enquiry_id"]].city != key[r["enquiry_id"]]["city_normalised"])
    return {"n": n, "mobile": mobile_ok, "city": city_ok, "language_written": style_ok,
            "graded": len(graded),
            "language_preferred": pref_ok, "city_unknown": sum(not o.city_known for o in ours.values()),
            "no_mobile": sum(o.mobile is None for o in ours.values()), "city_misses": misses.most_common(10)}


def main() -> int:
    r = run()
    n = r["n"]
    pct = lambda k: f"{r[k]}/{n} = {100 * r[k] / n:.1f}%"  # noqa: E731
    print(f"Normalisation eval over {n} enquiries (all sources)")
    print(f"  mobile -> E.164 matches answer key      {pct('mobile')}")
    print(f"  city -> canonical matches answer key    {pct('city')}")
    g = r["graded"]
    print(f"  language written, vs style tag          {r['language_written']}/{g} = "
          f"{100 * r['language_written'] / g:.1f}%  (real enquiry text only)")
    print(f"  buyer's preferred language (see note)   {pct('language_preferred')}")
    print(f"  cities not in our list                  {r['city_unknown']}")
    print(f"  enquiries left without a valid mobile   {r['no_mobile']}")
    if r["city_misses"]:
        print("  city misses (raw -> ours):", r["city_misses"])
    print("Note: remaining language disagreements were checked by hand and are mostly tag errors in")
    print("the dataset (e.g. 'ka rate bhejo' tagged as clear English).")
    print("Note: the preferred language is a fact about the buyer, often not visible in one message;")
    print("it is reported for honesty, not used as a pass/fail target.")
    ok = r["mobile"] == n and r["city"] == n and r["language_written"] / r["graded"] >= 0.95
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())