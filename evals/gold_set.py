"""The dataset's 500-row answer key, with its label errors dealt with openly (step 4.2, A-27, A-31).

A label may only say what the message says. The generator broke that rule in several ways:
  no words      nothing to read (a missed call, a catalogue click): the row is left out
  wrong label   listed one by one in evals/data/gold_fixes.csv, with the reason
  city, date    the label often gives one the message never mentions, so the gold set is
                used to grade the items only, never the city, the date or the urgency
"""
import csv
import json
from collections import Counter
from pathlib import Path

from core.leads.dedupe import ref
from core.leads.flags import buyer_words
from core.leads.requirement import Requirement
from evals.challenge import Example
from evals.leads_data import DATA, enquiries, rows

FIXES = Path("evals/data/gold_fixes.csv")


def load(data: Path = DATA) -> tuple[list[Example], Counter]:
    """Usable rows as examples, and a count of every problem found."""
    es, ids = enquiries(data)
    by_id = {ids[ref(e)]: e for e in es}
    fixes: dict[str, list[dict]] = {}
    with FIXES.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            fixes.setdefault(r["enquiry_id"], []).append(r)
    out, problems = [], Counter()
    for r in rows("eval/requirement_extraction_gold", data):
        e, gold = by_id[r["enquiry_id"]], json.loads(r["gold_requirement"])
        text = buyer_words(e.message)
        if not text:
            problems["no words"] += 1
            continue
        city = gold["delivery_city"]
        problems["city not in message"] += bool(city) and city.lower() not in text.lower()
        # every real date in this data is written "within N days" or "by DD Mon YYYY"
        problems["date not in message"] += bool(gold["needed_by"]) and not any(w in text for w in ("within", "by "))
        lines = gold["lines"]
        for fix in fixes.get(r["enquiry_id"], ()):
            line, name, new = lines[int(fix["line"]) - 1], fix["field"], fix["new"]
            if str(line[name] or "") != fix["old"]:
                raise ValueError(f"{r['enquiry_id']}: label is {line[name]!r}, the fix expected {fix['old']!r}")
            line[name] = (int(new) if name == "size_nb_mm" else new) if new else None
            problems["product not in message" if name == "product_type" else "detail in message, label empty"] += 1
        lines = [x for x in lines if any(v is not None for v in x.values())]
        out.append(Example(r["enquiry_id"], "generator", "gold", r["language"], (r["message_style"],), text,
                           Requirement.model_validate({"lines": lines}), e.received_at))
    return out, problems
