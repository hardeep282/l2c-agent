"""IndiaMART Lead Manager (CRM API v2) lead record, validated with Pydantic.

Field names follow IndiaMART's published help pages (checked 30 Sep 2026):
- always present: UNIQUE_QUERY_ID, QUERY_TYPE, QUERY_TIME, SENDER_NAME
  (default 'IndiaMART Buyer'), SENDER_MOBILE or SENDER_EMAIL, SENDER_COUNTRY_ISO;
- any other field may be empty or null;
- QUERY_TIME is IST, formatted 'YYYY-MM-DD HH:MM:SS'.
UNVERIFIED: the pull API name of the receiver number. Our replay uses
RECEIVERMOBILE, the push API docs show RECEIVER_MOBILE, so both are accepted.
Unknown extra fields are ignored here; the adapter keeps the raw JSON verbatim.
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated

from pydantic import (AliasChoices, BaseModel, BeforeValidator, ConfigDict, Field,
                      field_validator, model_validator)

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_SENDER_NAME = "IndiaMART Buyer"
KNOWN_QUERY_TYPES = frozenset({"W", "B", "BL", "P", "V", "BIZ", "WA"})


def _text_or_none(value: object) -> str | None:
    """None, '' and whitespace become None; numbers become text."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


Text = Annotated[str | None, BeforeValidator(_text_or_none)]


class IndiaMartLead(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    unique_query_id: Annotated[str, BeforeValidator(_text_or_none)] = Field(
        validation_alias="UNIQUE_QUERY_ID")
    query_type: Annotated[str, BeforeValidator(_text_or_none)] = Field(validation_alias="QUERY_TYPE")
    query_time: datetime = Field(validation_alias="QUERY_TIME")
    sender_name: Text = Field(default=DEFAULT_SENDER_NAME, validation_alias="SENDER_NAME")
    sender_mobile: Text = Field(default=None, validation_alias="SENDER_MOBILE")
    sender_email: Text = Field(default=None, validation_alias="SENDER_EMAIL")
    sender_company: Text = Field(default=None, validation_alias="SENDER_COMPANY")
    sender_address: Text = Field(default=None, validation_alias="SENDER_ADDRESS")
    sender_city: Text = Field(default=None, validation_alias="SENDER_CITY")
    sender_state: Text = Field(default=None, validation_alias="SENDER_STATE")
    sender_pincode: Text = Field(default=None, validation_alias="SENDER_PINCODE")
    sender_country_iso: Annotated[str, BeforeValidator(_text_or_none)] = Field(
        min_length=2, max_length=2, validation_alias="SENDER_COUNTRY_ISO")
    sender_mobile_alt: Text = Field(default=None, validation_alias="SENDER_MOBILE_ALT")
    sender_phone: Text = Field(default=None, validation_alias="SENDER_PHONE")
    sender_phone_alt: Text = Field(default=None, validation_alias="SENDER_PHONE_ALT")
    sender_email_alt: Text = Field(default=None, validation_alias="SENDER_EMAIL_ALT")
    product_name: Text = Field(default=None, validation_alias="QUERY_PRODUCT_NAME")
    message: Text = Field(default=None, validation_alias="QUERY_MESSAGE")
    mcat_name: Text = Field(default=None, validation_alias="QUERY_MCAT_NAME")
    call_duration: Text = Field(default=None, validation_alias="CALL_DURATION")
    receiver_mobile: Text = Field(
        default=None, validation_alias=AliasChoices("RECEIVER_MOBILE", "RECEIVERMOBILE"))

    @field_validator("query_type")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()

    @field_validator("query_time")
    @classmethod
    def _to_ist(cls, value: datetime) -> datetime:
        """IndiaMART sends IST without an offset; attach it. Convert if an offset is present."""
        return value.replace(tzinfo=IST) if value.tzinfo is None else value.astimezone(IST)

    @field_validator("sender_name")
    @classmethod
    def _default_name(cls, value: str | None) -> str:
        return value or DEFAULT_SENDER_NAME

    @model_validator(mode="after")
    def _needs_contact(self) -> "IndiaMartLead":
        if not (self.sender_mobile or self.sender_email):
            raise ValueError("lead has neither SENDER_MOBILE nor SENDER_EMAIL")
        return self

    @property
    def is_known_type(self) -> bool:
        return self.query_type in KNOWN_QUERY_TYPES
