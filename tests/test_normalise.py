

"""Step 3.6: cleaning contact fields (phone, email, city, PIN, language)."""
import re
from datetime import datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from adapters.indiamart.models import IST, IndiaMartLead
from core.leads.normalise import (RawEnquiry, clean_text, detect_script, email_domain,
                                  from_indiamart, is_free_mail, language_hint, normalise,
                                  normalise_city, normalise_email, normalise_mobile,
                                  normalise_pincode)
from core.leads.places import CANONICAL_CITIES, CITY_ALIASES

E164 = re.compile(r"^\+91[6-9]\d{9}$")


@pytest.mark.parametrize("raw", ["+91-9400716331", "+919400716331", "94007 16331", "09400716331",
                                 "919400716331", "0091 94007 16331", " +91 (940) 071-6331 ", 9400716331])
def test_mobile_formats_all_become_e164(raw):
    assert normalise_mobile(raw) == "+919400716331"


@pytest.mark.parametrize("raw", [None, "", "   ", "12345", "011-23456789", "+1 415 555 0100",
                                 "5400716331", "+91-94007163", "abc"])
def test_bad_mobiles_are_rejected_not_guessed(raw):
    assert normalise_mobile(raw) is None


@given(st.text(alphabet="0123456789 +-()", max_size=20))
def test_mobile_output_is_always_valid_and_stable(raw):
    out = normalise_mobile(raw)
    assert out is None or E164.match(out)
    assert normalise_mobile(out) == out


def test_email_cleaning():
    assert normalise_email("  Pradeep.K@Freemail.Example ") == "pradeep.k@freemail.example"
    assert normalise_email("<buyer@acme.co.in>") == "buyer@acme.co.in"
    assert normalise_email("no-at-sign.example") is None
    assert normalise_email("a@b") is None
    assert normalise_email(None) is None


def test_email_domain_and_free_mail():
    assert email_domain("x@acme.example") == "acme.example"
    assert email_domain(None) is None
    assert is_free_mail("x@freemail.example") and is_free_mail("x@gmail.com")
    assert not is_free_mail("x@kalingaengineering.example")
    assert not is_free_mail(None)


@pytest.mark.parametrize("raw,city", [
    ("Howrah", "Howrah"), ("  howrah ", "Howrah"), ("BBSR", "Bhubaneswar"), ("Bhubaneshwar", "Bhubaneswar"),
    ("Calcutta", "Kolkata"), ("Jamshedpur (Tatanagar)", "Jamshedpur"), ("Vizag", "Visakhapatnam"),
    ("Bombay", "Mumbai"), ("Delhi", "New Delhi"), ("Paradeep.", "Paradip"), ("Kalinga Nagar", "Jajpur"),
    ("Rourkela (Sundargarh)", "Rourkela"),
])
def test_known_cities_and_aliases(raw, city):
    assert normalise_city(raw) == (city, True)


def test_unknown_city_is_kept_and_flagged():
    assert normalise_city("  new  town ") == ("New Town", False)
    assert normalise_city(None) == (None, False)


def test_alias_table_points_only_at_canonical_cities():
    assert set(CITY_ALIASES.values()) <= CANONICAL_CITIES
    assert all(k == k.lower() for k in CITY_ALIASES)


def test_pincode():
    assert normalise_pincode("751 024") == "751024"
    assert normalise_pincode(711903) == "711903"
    assert normalise_pincode("711903.0") == "711903"
    assert normalise_pincode("011903") is None
    assert normalise_pincode("7519") is None
    assert normalise_pincode(None) is None


def test_clean_text():
    assert clean_text("  SS   304 \n elbow ") == "SS 304 elbow"
    assert clean_text("   ") is None
    assert clean_text(None) is None


def test_script_detection():
    assert detect_script("Need SS 304 elbow 2 inch") == "latin"
    assert detect_script("नमस्ते, 6 इंच 316L ग्रेड एल्बो चाहिए।") == "devanagari"
    assert detect_script("নমস্কার, ৩০৪ ফ্ল্যাঞ্জ দরকার") == "bengali"
    assert detect_script("1234 / 56") == "none"
    assert detect_script(None) == "none"


def test_odia_with_shared_danda_is_not_mistaken_for_hindi():
    # Odia text ends sentences with U+0964, which sits in the Devanagari block.
    text = "ନମସ୍କାର, ୧ ଇଞ୍ଚ ୩୦୪ slip on flange ୩୦ ପିସ୍ ଦରକାର। Cuttack ଡେଲିଭରି।"
    assert detect_script(text) == "odia"
    assert language_hint(text) == "or"


@pytest.mark.parametrize("text,lang", [
    ("Sir SS 316 hex nipple 1 inch 30 pcs ka rate bhejo.", "hi"),
    ("Sir 304 reducer 25 NB required hai.", "hi"),
    ("नमस्ते, 6 इंच 316L ग्रेड एल्बो 45 पीस चाहिए।", "hi"),
    ("নমস্কার, ৩০৪ ফ্ল্যাঞ্জ দরকার", "bn"),
    ("Need MS ERW Pipe 3 inch 27 pcs. Send rate.", "en"),
    ("Kindly quote for the attached BOQ", "en"),
    (None, "en"),
])
def test_language_hint(text, lang):
    assert language_hint(text) == lang


def test_normalise_whole_enquiry():
    when = datetime(2024, 10, 1, 11, 9, 23, tzinfo=IST)
    out = normalise(RawEnquiry(
        source="website_form", source_id="WEB-000004", received_at=when, name="  Sanjay   Swain ",
        mobile="+91-9047988371", email="Sanjay.Swain13@freemail.example", company=" Ganga Pharma ",
        city="Baleswar", state="Odisha", pincode="756650", product="SS 304L flange",
        message="Sir SS304L slip on flange 40 pieces ka rate bhejo."))
    assert (out.name, out.mobile, out.email) == ("Sanjay Swain", "+919047988371",
                                                 "sanjay.swain13@freemail.example")
    assert (out.email_domain, out.free_mail, out.company) == ("freemail.example", True, "Ganga Pharma")
    assert (out.city, out.city_known, out.state, out.pincode) == ("Balasore", True, "Odisha", "756650")
    assert (out.script, out.language, out.received_at) == ("latin", "hi", when)


def test_from_indiamart_uses_alternate_contacts_when_main_ones_are_empty():
    lead = IndiaMartLead.model_validate({
        "UNIQUE_QUERY_ID": "9000000055", "QUERY_TYPE": "W", "QUERY_TIME": "2024-10-01 11:09:23",
        "SENDER_NAME": "Debasish Saha", "SENDER_EMAIL": "DS@Hooghly.example",
        "SENDER_MOBILE": "", "SENDER_MOBILE_ALT": "94007 16331", "SENDER_COUNTRY_ISO": "IN",
        "SENDER_CITY": "Calcutta", "QUERY_MESSAGE": "Need urgently"})
    raw = from_indiamart(lead)
    assert (raw.source, raw.source_id, raw.mobile) == ("indiamart", "9000000055", "94007 16331")
    out = normalise(raw)
    assert (out.mobile, out.email, out.city) == ("+919400716331", "ds@hooghly.example", "Kolkata")
    assert out.received_at.tzinfo == IST