"""Step 3.9: plain-code spec reading, account matching and the interest gate."""
from datetime import date, datetime

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from adapters.indiamart.models import IST
from core.leads.flags import ADJACENT, CORE, OUT, UNKNOWN, Flags
from core.leads.interest import (ASK_DETAILS, MEDIUM, NOBODY, NURTURE, PERSON, REJECT, SHORTLIST, STRONG,
                                 WEAK, gate)
from core.leads.match import COMPANY_CITY, DOMAIN, EMAIL, MOBILE, NONE, Crm, company_key
from core.leads.normalise import RawEnquiry, normalise
from core.leads.spec_hints import LineHint, SpecHints, read_hints, read_line

NOW = datetime(2025, 6, 10, 11, 0, tzinfo=IST)


# ---------------------------------------------------------------- spec hints
@pytest.mark.parametrize("text,want", [
    ('304 grade tee 40NB S40 45 no\'s', LineHint("TEE", "304", 40, "S40", 45)),
    ("SS-316L 90 deg elbow DN150 sch 10 45 Nos.", LineHint("ELB90", "316L", 150, "S10", 45)),
    ("316 45 deg elbow 1-1/2in 20 pcs", LineHint("ELB45", "316", 40, None, 20)),
    ('ecc reducer 3/4" 60 pieces', LineHint("REDE", None, 20, None, 60)),
    ("WNRF flange 2 inch", LineHint("FLGWN", None, 50, None, None)),
    ("2 इंच 304 ग्रेड एल्बो 45 पीस", LineHint("ELB90", "304", 50, None, 45)),
    ("୧ ଇଞ୍ଚ ୩୦୪ hex nipple ୮୦ ପିସ୍", LineHint("NIP", "304", 25, None, 80)),
    ("tee 5 inch 10 pcs", LineHint("TEE", None, None, None, 10)),
    ("tee 30mm 10 pcs", LineHint("TEE", None, None, None, 10)),
])
def test_one_line(text, want):
    assert read_line(text) == want


def test_a_line_without_a_product_is_not_a_line():
    assert read_line("Delivery at Cuttack 751024") is None


def test_lines_timing_and_completeness():
    h = read_hints("Dear Sir, SS 304 elbow 2 inch sch 40 60 nos; flange 316. Need urgently. Required within 8 days.", NOW)
    assert [x.product_type for x in h.lines] == ["ELB90", "FLGSO"]
    assert h.lines[0].completeness == 1.0
    assert h.lines[1].completeness == 0.5          # grade, and a flange has no schedule to state
    assert h.completeness == 0.75 and h.quotable and h.urgent and h.days_to_need == 8


def test_needed_by_date_and_nonsense_date():
    assert read_hints("Needed by 20 Jun 2025.", NOW).days_to_need == 10
    assert read_hints("Needed by 31 Feb 2025.", NOW).days_to_need is None


def test_empty_message_and_indiamarts_own_words_give_no_hints():
    assert read_hints(None, NOW) == SpecHints()
    assert read_hints("PNS call from buyer regarding SS 304 Elbow 2 Inch. ", NOW).lines == ()


# ---------------------------------------------------------------- matching
def acc(i, company="Kalinga Engineering Pvt Ltd", city="Cuttack", **kw):
    return {"account_id": f"A{i}", "company_name": company, "city": city, "state": "Odisha", "gstin": "21X",
            "freight_zone": "A", "blacklisted": "False", "key_account": "False", "customer_since": "", **kw}


def con(i, account, mobile="", email=""):
    return {"contact_id": f"C{i}", "account_id": f"A{account}", "mobile_e164": mobile, "email": email}


def enq(**kw):
    return normalise(RawEnquiry("indiamart", "1", NOW, **kw))


CRM = Crm(
    [acc(1), acc(2, company="Utkal Fabricators", city="Bhubaneswar", customer_since="2024-01-05"),
     acc(3, company="Shree Steel", city="Kolkata"), acc(4, company="SHREE STEEL LTD.", city="Calcutta"),
     acc(5, company=None, blacklisted=True)],
    [con(1, 1, "919400716331", "raj@kalinga.example"), con(2, 2, "9876543210", "buyer@gmail.com"),
     con(3, 3, "", "a@shree.example"), con(4, 4, "", "b@shree.example"), con(5, 1, "", "store@kalinga.example"),
     con(6, 1, "9400716331", "")],
    [{"account_id": "A1", "order_date": "2025-06-01T10:00:00+05:30"},
     {"account_id": "A1", "order_date": "2025-03-01T10:00:00+05:30"},
     {"account_id": "A1", "order_date": "2025-05-01T10:00:00+05:30"}])


@pytest.mark.parametrize("fields,account,method", [
    ({"mobile": "098765 43210"}, "A2", MOBILE),
    ({"mobile": "9000000001", "email": "RAJ@kalinga.example"}, "A1", EMAIL),
    ({"email": "buyer@gmail.com"}, "A2", EMAIL),
    ({"email": "new.person@kalinga.example"}, "A1", DOMAIN),
    ({"company": "kalinga engineering", "city": "Cuttak"}, "A1", COMPANY_CITY),
])
def test_match_uses_the_best_key_available(fields, account, method):
    m = CRM.match(enq(**fields))
    assert (m.account.account_id, m.method) == (account, method)
    assert m.certain == (method in (MOBILE, EMAIL))


def test_two_people_at_one_account_match_the_account_but_no_person():
    m = CRM.match(enq(mobile="9400716331"))
    assert m.account.account_id == "A1" and m.contact_id is None


@pytest.mark.parametrize("fields", [
    {"email": "c@shree.example"},                       # two accounts share this email domain
    {"company": "Shree Steel", "city": "Kolkata"},      # two companies share this name and city
])
def test_a_key_that_fits_two_accounts_joins_neither(fields):
    m = CRM.match(enq(**fields))
    assert m.account is None and m.method == NONE and m.ambiguous


def test_free_mail_domain_and_empty_details_never_match():
    assert CRM.match(enq(email="someone.else@gmail.com")).account is None
    assert CRM.match(enq()) .ambiguous is False
    assert CRM.match(enq(company="Pvt Ltd", city="Cuttack")).account is None


def test_company_key():
    assert company_key("M. K. Industries (India) Pvt. Ltd.") == "m k industries"
    assert company_key(None) is None


def test_repeat_buyer_looks_only_at_the_past():
    a1, a2, a3 = (CRM.accounts[k] for k in ("A1", "A2", "A3"))
    assert CRM.is_repeat(a1, NOW)
    assert not CRM.is_repeat(a1, datetime(2025, 2, 1, tzinfo=IST))   # their first order is still to come
    assert CRM.is_repeat(a2, NOW) and a2.customer_since == date(2024, 1, 5)
    assert not CRM.is_repeat(a3, NOW) and not CRM.is_repeat(None, NOW)


def test_orders_read_from_the_database_are_already_datetimes():
    crm = Crm([acc(1, customer_since=date(2030, 1, 1))], [], [{"account_id": "A1", "order_date": NOW}])
    assert not crm.is_repeat(crm.accounts["A1"], NOW)


# ---------------------------------------------------------------- the gate
OK = Flags(CORE, "", None, ())
FULL = SpecHints((LineHint("TEE", "304", 40, "S40", 45),))
PART = SpecHints((LineHint("TEE"),))
EMPTY = SpecHints()


@pytest.mark.parametrize("query,hints,kw,level,action", [
    ("W", FULL, {}, STRONG, SHORTLIST),
    ("P", FULL, {}, STRONG, SHORTLIST),
    (None, FULL, {}, STRONG, SHORTLIST),                       # our own website form
    ("W", EMPTY, {"repeat": True}, STRONG, SHORTLIST),
    ("BL", FULL, {}, MEDIUM, SHORTLIST),                       # nothing left to ask
    ("BL", PART, {}, MEDIUM, ASK_DETAILS),
    ("W", PART, {}, MEDIUM, ASK_DETAILS),
    ("P", EMPTY, {}, MEDIUM, ASK_DETAILS),                     # they took the trouble to phone
    ("W", EMPTY, {"replied": True}, MEDIUM, ASK_DETAILS),
    ("W", EMPTY, {}, WEAK, NURTURE),
    ("BIZ", FULL, {}, WEAK, NURTURE),
    ("W", FULL, {"blacklisted": True}, STRONG, PERSON),
])
def test_gate_levels(query, hints, kw, level, action):
    g = gate(query, OK, hints, **kw)
    assert (g.level, g.action) == (level, action) and g.reasons


def test_gate_with_flags():
    assert gate("W", Flags(CORE, "", "job_seeker", ()), FULL).action == REJECT
    assert gate("W", Flags(OUT, "", None, ()), FULL).action == REJECT
    assert gate("W", Flags(ADJACENT, "", None, ()), FULL, repeat=True).action == PERSON
    injected = gate("W", Flags(CORE, "", None, ("override",)), FULL)
    assert (injected.level, injected.action) == (STRONG, PERSON)
    unclear = gate("W", Flags(UNKNOWN, "", None, ()), FULL)
    assert (unclear.level, unclear.action) == (MEDIUM, ASK_DETAILS)


@settings(max_examples=300, deadline=None)
@given(st.sampled_from(["W", "P", "B", "BL", "WA", "V", "BIZ", None, "NEW"]),
       st.sampled_from([CORE, ADJACENT, OUT, UNKNOWN]), st.sampled_from([None, "student"]),
       st.sampled_from([(), ("override",)]), st.sampled_from([FULL, PART, EMPTY]), st.booleans(), st.booleans(), st.booleans())
def test_gate_safety_rules_always_hold(query, niche, noise, injection, hints, repeat, replied, blacklisted):
    f = Flags(niche, "", noise, injection)
    g = gate(query, f, hints, repeat=repeat, replied=replied, blacklisted=blacklisted)
    if g.action == SHORTLIST:                       # never spend time on these
        assert noise is None and niche in (CORE, UNKNOWN) and not blacklisted and not injection
    if repeat and noise is None:                    # a loyal buyer is never silently turned away
        assert g.action != REJECT
    assert (g.level == NOBODY) == (noise is not None or niche in (OUT, ADJACENT))
    if replied and g.action != REJECT:              # answering us never lowers the level
        order = [NOBODY, WEAK, MEDIUM, STRONG]
        before = gate(query, f, hints, repeat=repeat, blacklisted=blacklisted)
        assert order.index(g.level) >= order.index(before.level)
