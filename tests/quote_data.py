"""A tiny price list for the quote tests: one tee, one flange, one reducer. All numbers are made up."""
from datetime import datetime, timedelta
from decimal import Decimal

from adapters.indiamart.models import IST
from core.leads.requirement import Requirement, RequirementLine
from core.pricing.guardrail import AccountContext
from core.quotes.draft import ReadyLead
from core.quotes.price import PriceTables

T0 = datetime(2025, 3, 3, 10, 0, tzinfo=IST)
BUTT, FLANGE = "Buttweld Fittings", "Flanges"


def product(sku, kind, family, schedule, kg=1.0):
    return dict(sku=sku, product_type=kind, family=family, grade="304", size_nb_mm=50, schedule_or_class=schedule, weight_kg=kg, hsn=730723,
                gst_rate_pct=18, indiamart_listing_name=f"Stainless Steel 304 {kind} 2 Inch" + (f" SCH {schedule[1:]}" if schedule[0] == "S" else ""))


PRODUCTS = [product("TEE-304-50-S40", "TEE", BUTT, "S40"), product("TEE-304-50-S10", "TEE", BUTT, "S10", 0.5),
            product("REDC-304-50-S40", "REDC", BUTT, "S40"), product("FLGSO-304-50", "FLGSO", FLANGE, "Class 150", 2.0)]
COSTS = [dict(sku=p["sku"], month="2025-03", material_inr=200.0 * p["weight_kg"], conversion_inr=20.0, overhead_rate=0.12, packaging_inr=3.0)
         for p in PRODUCTS]
FREIGHT = [dict(state="Odisha", freight_zone="A", freight_inr_per_kg=6.0), dict(state="West Bengal", freight_zone="B", freight_inr_per_kg=9.0)]


def policy(family, version=1, start="2025-01-01", end=None, floor=100.0, ceiling=9000.0, cross=False):
    return dict(policy_id=f"POL-{family[:3].upper()}-304", version=version, product_family=family, grade="304", floor_inr_per_kg=floor,
                ceiling_inr_per_kg=ceiling, m_floor=0.12, m_target=0.22, m_anchor=0.3, max_total_concession_pct=0.12,
                cross_subsidy_allowed=cross, valid_from=start, valid_until=end)


POLICIES = [policy(BUTT), policy(FLANGE, cross=True)]


def tables(**other):
    return PriceTables(**{**dict(products=PRODUCTS, costs=COSTS, freight=FREIGHT, policies=POLICIES), **other})


def item(kind="TEE", qty=100, **more):
    return RequirementLine(**{**dict(product_type=kind, grade="304", size_nb_mm=50, quantity=qty, unit="pcs", schedule="S40" if kind == "TEE" else None),
                              **more})


def req(*lines, **more):
    return Requirement(lines=lines or (item(),), **{**dict(delivery_city="Cuttack"), **more})


def lead(read=None, days=0, **more):
    return ReadyLead(**{**dict(source="indiamart", source_id="1", received_at=T0 + timedelta(days=days), message="304 tee 2 inch 100 pcs", product=None,
                               company="Kalinga Engineering", city="Cuttack", state="Odisha", priority="P1", requirement=read or req(), look_twice=(),
                               account=AccountContext()), **more})


def D(x):
    return Decimal(str(x))
