"""Load the synthetic enquiries and answer keys for the Phase 3 evals.

The cleaning, flagging, matching and scoring code never imports this module; only
evals and tests do. Everything here is synthetic (seed 42).
"""
import csv
from datetime import datetime
from pathlib import Path

from core.leads.dedupe import ref
from core.leads.normalise import NormalisedEnquiry, RawEnquiry, normalise

DATA = Path("data/l2c_dataset")


def rows(name: str, data: Path = DATA) -> list[dict]:
    with (data / f"{name}.csv").open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def to_raw(r: dict) -> RawEnquiry:
    """One leads/enquiries row -> the common raw shape."""
    received = r["received_at"]
    return RawEnquiry(
        source=r["source"], source_id=r["source_query_id"],
        received_at=received if isinstance(received, datetime) else datetime.fromisoformat(received),
        name=r["sender_name"], mobile=r["sender_mobile_raw"], email=r["sender_email"],
        company=r["sender_company"], city=r["sender_city_raw"], state=r["sender_state"],
        pincode=r["sender_pincode"], product=r["product_name"], message=r["message"],
        category=r["mcat_name"], query_type=r["query_type"])


def enquiries(data: Path = DATA) -> tuple[list[NormalisedEnquiry], dict[str, str]]:
    """Cleaned enquiries, plus our ref -> the dataset's enquiry_id."""
    out, ids = [], {}
    for r in rows("leads/enquiries", data):
        e = normalise(to_raw(r))
        out.append(e)
        ids[ref(e)] = r["enquiry_id"]
    return out, ids


def truth(data: Path = DATA) -> dict[str, dict]:
    return {r["enquiry_id"]: r for r in rows("truth/enquiry_truth", data)}
