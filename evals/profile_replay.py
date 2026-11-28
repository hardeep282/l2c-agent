"""Phase 3, step 3.1: profile the raw IndiaMART replay feed before building ingestion.

Read-only. Prints counts only (no message text), so it is safe on a Windows console.
Run from the project root:  python -m evals.profile_replay
"""
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

FEED = Path("data/l2c_dataset/raw/indiamart_pull_replay.jsonl")


def phone_format(raw: str) -> str:
    if raw.startswith("+91-"):
        return "+91-XXXXXXXXXX"
    if raw.startswith("+91"):
        return "+91XXXXXXXXXX"
    if raw.startswith("0"):
        return "0XXXXXXXXXX"
    if " " in raw:
        return "XXXXX XXXXX"
    return "other"


def main() -> None:
    recs = [json.loads(line) for line in FEED.open(encoding="utf-8")]
    ids = [r["UNIQUE_QUERY_ID"] for r in recs]
    times = [datetime.strptime(r["QUERY_TIME"], "%Y-%m-%d %H:%M:%S") for r in recs]

    print(f"records            : {len(recs)}")
    print(f"distinct query ids : {len(set(ids))}")
    print(f"fields per record  : {sorted({len(r) for r in recs})}")
    print(f"first / last time  : {min(times)}  ->  {max(times)}  (IST)")
    print(f"query types        : {dict(Counter(r['QUERY_TYPE'] for r in recs).most_common())}")
    print(f"phone formats      : {dict(Counter(phone_format(r['SENDER_MOBILE']) for r in recs).most_common())}")
    print(f"blank email        : {sum(not r['SENDER_EMAIL'] for r in recs)}")
    print(f"blank company      : {sum(not r['SENDER_COMPANY'] for r in recs)}")
    print(f"blank message      : {sum(not r['QUERY_MESSAGE'] for r in recs)}")
    print(f"non-ASCII message  : {sum(any(ord(ch) > 127 for ch in r['QUERY_MESSAGE']) for r in recs)}")
    print(f"distinct MCATs     : {len({r['QUERY_MCAT_NAME'] for r in recs})}")

    # Busiest 7-day window: tells us how many leads one pull may return.
    busiest, j = 0, 0
    for i in range(len(times)):
        while times[i] - times[j] > timedelta(days=7):
            j += 1
        busiest = max(busiest, i - j + 1)
    print(f"busiest 7-day window: {busiest} leads")

    # Preview of the dedupe problem: same phone (last 10 digits) again within 48 hours.
    last_seen: dict[str, datetime] = {}
    repeat_48h = 0
    for r, t in zip(recs, times):
        key = re.sub(r"\D", "", r["SENDER_MOBILE"])[-10:]
        if key in last_seen and t - last_seen[key] <= timedelta(hours=48):
            repeat_48h += 1
        last_seen[key] = t
    print(f"same phone again within 48h: {repeat_48h}")


if __name__ == "__main__":
    main()
