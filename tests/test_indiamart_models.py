"""Tests for the IndiaMART lead model (Phase 3, step 3.2)."""
import json
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from adapters.indiamart.models import DEFAULT_SENDER_NAME, IST, IndiaMartLead

FEED = Path("data/l2c_dataset/raw/indiamart_pull_replay.jsonl")

# Shape of the v2 sample on IndiaMART's help page: nulls, extra fields, receiver catalog.
DOC_SAMPLE = {
    "UNIQUE_QUERY_ID": "2012487827", "QUERY_TYPE": "W", "QUERY_TIME": "2021-12-08 12:47:25",
    "SENDER_NAME": "Arun", "SENDER_MOBILE": "+91-999XXXXXXX", "SENDER_EMAIL": "arun@example.com",
    "SENDER_COMPANY": "Arun Industries", "SENDER_CITY": "Meerut", "SENDER_STATE": "Uttar Pradesh",
    "SENDER_PINCODE": 250001, "SENDER_COUNTRY_ISO": "IN", "SENDER_MOBILE_ALT": None,
    "SENDER_EMAIL_ALT": "arun1@example.com", "QUERY_PRODUCT_NAME": "SS Elbow",
    "QUERY_MESSAGE": "Need rate", "QUERY_MCAT_NAME": "Stainless Steel Elbow", "CALL_DURATION": None,
    "RECEIVER_CATALOG": "https://www.indiamart.com/example/", "RECEIVER_MOBILE": "+91-9000000000",
}


def lead(**changes):
    return IndiaMartLead.model_validate({**DOC_SAMPLE, **changes})


def test_doc_sample_validates_and_ignores_unknown_fields():
    m = lead()
    assert m.unique_query_id == "2012487827"
    assert m.sender_mobile_alt is None and m.call_duration is None
    assert m.sender_pincode == "250001"          # number from the API becomes text
    assert not hasattr(m, "receiver_catalog")    # extra field ignored, raw JSON is kept elsewhere
    assert m.is_known_type


def test_query_time_is_ist_aware():
    assert lead().query_time == datetime(2021, 12, 8, 12, 47, 25, tzinfo=IST)
    utc = lead(QUERY_TIME="2021-12-08T07:17:25+00:00").query_time
    assert utc == datetime(2021, 12, 8, 12, 47, 25, tzinfo=IST) and utc.utcoffset() == IST.utcoffset(None)


def test_blanks_become_none_and_type_is_upper_case():
    m = lead(SENDER_COMPANY="  ", SENDER_EMAIL="", QUERY_TYPE="bl")
    assert m.sender_company is None and m.sender_email is None
    assert m.query_type == "BL"


def test_missing_or_blank_name_gets_indiamart_default():
    assert lead(SENDER_NAME="").sender_name == DEFAULT_SENDER_NAME
    no_name = {k: v for k, v in DOC_SAMPLE.items() if k != "SENDER_NAME"}
    assert IndiaMartLead.model_validate(no_name).sender_name == DEFAULT_SENDER_NAME


def test_receiver_number_accepts_both_spellings():
    replay_style = {k: v for k, v in DOC_SAMPLE.items() if k != "RECEIVER_MOBILE"}
    replay_style["RECEIVERMOBILE"] = "+91-9000000000"
    assert IndiaMartLead.model_validate(replay_style).receiver_mobile == "+91-9000000000"


def test_unknown_query_type_is_kept_but_flagged():
    m = lead(QUERY_TYPE="ZZ")
    assert m.query_type == "ZZ" and not m.is_known_type


@pytest.mark.parametrize("bad", [
    {"SENDER_MOBILE": "", "SENDER_EMAIL": None},   # no way to contact the buyer
    {"UNIQUE_QUERY_ID": ""},                         # no idempotency key
    {"QUERY_TIME": "yesterday"},                     # unparseable time
    {"SENDER_COUNTRY_ISO": "IND"},                   # not a 2-letter code
])
def test_invalid_leads_are_rejected(bad):
    with pytest.raises(ValidationError):
        lead(**bad)


def test_model_is_read_only():
    with pytest.raises(ValidationError):
        lead().sender_name = "changed"


@pytest.mark.skipif(not FEED.exists(), reason="local dataset not generated")
def test_every_replay_record_validates():
    leads = [IndiaMartLead.model_validate(json.loads(line)) for line in FEED.open(encoding="utf-8")]
    assert len(leads) == 5355
    assert all(m.query_time.tzinfo is IST and m.is_known_type for m in leads)
    assert len({m.unique_query_id for m in leads}) == 5355
