"""Reconcile the pricing engine against every quote line stored in the database.

Recomputes floor, target and anchor for each line from its stored inputs and the
Director policy, then counts exact matches. Run from the project root:
    python -m evals.reconcile_pricing
    python -m evals.reconcile_pricing --stored-band   (shows why rounded inputs mislead)
"""
import argparse
import os
import sys
from decimal import Decimal

import psycopg
from dotenv import load_dotenv

from core.pricing.engine import Band, CostInputs, Terms, build_price_card

QUERY = """
SELECT ql.quote_id, ql.version, ql.line_no, ql.material, ql.conversion, ql.packaging, ql.freight,
       ql.landed_cost, ql.risk_cost, ql.tier_discount, ql.director_floor, ql.director_ceiling,
       ql.floor_price, ql.target_price, ql.anchor_price, q.credit_days,
       p.m_floor, p.m_target, p.m_anchor, p.floor_inr_per_kg, p.ceiling_inr_per_kg, pr.weight_kg
FROM deals_quote_lines ql
JOIN deals_quotes q ON q.quote_id = ql.quote_id AND q.version = ql.version
JOIN reference_price_policies p ON p.policy_id = ql.policy_id AND p.version = ql.policy_version
JOIN reference_products pr ON pr.sku = ql.sku
"""
RISK_RATES = [Decimal(x) for x in ("0", "0.0025", "0.005", "0.0075", "0.01", "0.015")]


def dec(value) -> Decimal:
    """Database floats -> exact Decimal via their text form (never Decimal(float))."""
    return Decimal(str(value))


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconcile engine vs stored quote lines")
    parser.add_argument("--stored-band", action="store_true",
                        help="use the rounded per-unit band stored on each line instead of the per-kg policy")
    args = parser.parse_args()
    load_dotenv()
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(url) as conn:
        rows = conn.execute(QUERY).fetchall()

    mismatches = []
    for (qid, ver, line, mat, conv, pack, frt, landed, risk, tier, d_floor, d_ceil,
         floor_p, target_p, anchor_p, credit, m_f, m_t, m_a, floor_kg, ceil_kg, weight) in rows:
        landed, risk = dec(landed), dec(risk)
        risk_rate = min(RISK_RATES, key=lambda r: abs(landed * r - risk))  # grade rate, or half with 50% advance
        if args.stored_band:
            band_floor, band_ceiling = dec(d_floor), dec(d_ceil)
        else:
            band_floor, band_ceiling = dec(floor_kg) * dec(weight), dec(ceil_kg) * dec(weight)
        card = build_price_card(
            CostInputs(dec(mat), dec(conv), dec(pack), dec(frt)),
            Terms(credit_days=int(credit), risk_rate=risk_rate),
            Band(dec(m_f), dec(m_t), dec(m_a), band_floor, band_ceiling, dec(tier)),
        )
        got = (card.floor_price, card.target_price, card.anchor_price)
        want = (dec(floor_p), dec(target_p), dec(anchor_p))
        if got != want:
            mismatches.append((qid, ver, line, want, got))

    print(f"Quote lines checked : {len(rows):,}")
    print(f"Exact matches       : {len(rows) - len(mismatches):,}")
    print(f"Mismatches          : {len(mismatches):,}")
    for qid, ver, line, want, got in mismatches[:10]:
        print(f"  {qid} v{ver} line {line}: stored {tuple(map(int, want))} vs engine {tuple(map(int, got))}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
