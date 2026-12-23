

"""Clean up the contact fields of an enquiry so later steps compare like with like.

Plain rules, no AI. Each function takes raw text and returns a cleaned value or
None when the input cannot be trusted. The rules mirror what an inside-sales
desk does by hand: +91 phone numbers, one spelling per city, lower-case email.
"""
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

from core.leads.places import CANONICAL_CITIES, CITY_ALIASES

_CANON_BY_LOWER = {c.lower(): c for c in CANONICAL_CITIES}
_EMAIL = re.compile(r"^[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}$")
FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com",
    "rediff.com", "live.com", "icloud.com", "protonmail.com", "freemail.example",
})
# Romanised Hindi words that do not occur in English enquiries ("rate bhejo", "chahiye").
# Short words such as "ka" or "ke" are left out on purpose: alone they are too weak.
_HINGLISH = re.compile(
    r"\b(chahiye|chaiye|chahie|bhejo|bhejiye|dijiye|batao|bataiye|kijiye|karo|jaldi|"
    r"hai|hain|kya|zaroorat|jarurat)\b", re.IGNORECASE)
# Unicode blocks of the Indian scripts we expect. Danda (U+0964/5) is shared, so ignored.
_SCRIPTS = (("devanagari", 0x0900, 0x097F), ("bengali", 0x0980, 0x09FF), ("odia", 0x0B00, 0x0B7F))
_SHARED = {0x0964, 0x0965}


def clean_text(value: object) -> str | None:
    """Unicode NFC, collapse runs of whitespace, trim. Empty -> None."""
    if value is None:
        return None
    text = unicodedata.normalize("NFC", str(value))
    text = " ".join(text.split())
    return text or None


def normalise_mobile(raw: object) -> str | None:
    """Indian mobile number in E.164 form (+91 and ten digits), or None.

    Accepts +91-98xxxxxxxx, +9198xxxxxxxx, 98xxx xxxxx, 098xxxxxxxx, 0091..., 91...
    Ten-digit Indian mobiles start with 6, 7, 8 or 9; anything else (a landline,
    a foreign number, a typo) is rejected rather than guessed.
    Known gap: a landline whose STD code starts 06-09 (e.g. 0674 Bhubaneswar) has
    the same shape as a mobile with a leading 0 and will pass. Rare in enquiries.
    """
    text = clean_text(raw)
    if text is None:
        return None
    digits = re.sub(r"\D", "", text)
    if text.startswith("+") and not (len(digits) == 12 and digits.startswith("91")):
        return None  # a + means a country code follows: it must be +91 and ten digits
    if len(digits) == 14 and digits.startswith("0091"):
        digits = digits[4:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        return None
    return "+91" + digits


def normalise_email(raw: object) -> str | None:
    """Lower-case, trimmed email if it looks valid, else None."""
    text = clean_text(raw)
    if text is None:
        return None
    text = text.lower().strip("<>").replace(" ", "")
    return text if _EMAIL.match(text) else None


def email_domain(email: str | None) -> str | None:
    return email.rsplit("@", 1)[1] if email else None


def is_free_mail(email: str | None) -> bool:
    return email_domain(email) in FREE_MAIL_DOMAINS


def normalise_city(raw: object) -> tuple[str | None, bool]:
    """(city, known). Known cities come back in our CRM's spelling.

    Unknown cities are kept, title-cased, with known=False, so nothing is lost.
    """
    text = clean_text(raw)
    if text is None:
        return None, False
    key = text.lower().rstrip(".")
    for candidate in (key, re.sub(r"\s*\(.*\)$", "", key)):
        if candidate in _CANON_BY_LOWER:
            return _CANON_BY_LOWER[candidate], True
        if candidate in CITY_ALIASES:
            return CITY_ALIASES[candidate], True
    return text.title(), False


def normalise_pincode(raw: object) -> str | None:
    """Six-digit Indian PIN code (first digit 1-9), or None."""
    text = clean_text(raw)
    if text is None:
        return None
    digits = re.sub(r"\D", "", text.removesuffix(".0"))
    return digits if re.fullmatch(r"[1-9]\d{5}", digits) else None


def detect_script(text: str | None) -> str:
    """Main script of the message: latin, devanagari, bengali, odia or none."""
    counts = dict.fromkeys([name for name, _, _ in _SCRIPTS], 0)
    latin = 0
    for ch in text or "":
        code = ord(ch)
        if code in _SHARED:
            continue
        if ch.isascii() and ch.isalpha():
            latin += 1
            continue
        for name, lo, hi in _SCRIPTS:
            if lo <= code <= hi:
                counts[name] += 1
    best = max(counts, key=lambda name: counts[name])
    if counts[best]:
        return best
    return "latin" if latin else "none"


def language_hint(text: str | None) -> str:
    """Best guess at the language the buyer wrote in: hi, or, bn or en.

    Indian script wins; otherwise one clear Hinglish word means Hindi written
    in English letters. This is the message's language, not the buyer's
    preferred language, which a message often does not reveal.
    """
    script = detect_script(text)
    if script == "devanagari":
        return "hi"
    if script == "odia":
        return "or"
    if script == "bengali":
        return "bn"
    return "hi" if _HINGLISH.search(text or "") else "en"


@dataclass(frozen=True)
class RawEnquiry:
    """The fields every source gives us, before cleaning (IndiaMART, website form, referral)."""
    source: str
    source_id: str
    received_at: datetime
    name: object = None
    mobile: object = None
    email: object = None
    company: object = None
    city: object = None
    state: object = None
    pincode: object = None
    product: object = None
    message: object = None
    category: object = None    # IndiaMART's MCAT name
    query_type: object = None  # IndiaMART's W, B, BL, P, V, BIZ, WA


@dataclass(frozen=True)
class NormalisedEnquiry:
    source: str
    source_id: str
    received_at: datetime
    name: str | None
    mobile: str | None
    email: str | None
    email_domain: str | None
    free_mail: bool
    company: str | None
    city: str | None
    city_known: bool
    state: str | None
    pincode: str | None
    product: str | None
    message: str | None
    script: str
    language: str
    category: str | None = None
    query_type: str | None = None


def normalise(raw: RawEnquiry) -> NormalisedEnquiry:
    email = normalise_email(raw.email)
    city, known = normalise_city(raw.city)
    message = clean_text(raw.message)
    return NormalisedEnquiry(
        source=raw.source, source_id=raw.source_id, received_at=raw.received_at,
        name=clean_text(raw.name), mobile=normalise_mobile(raw.mobile), email=email,
        email_domain=email_domain(email), free_mail=is_free_mail(email),
        company=clean_text(raw.company), city=city, city_known=known,
        state=clean_text(raw.state), pincode=normalise_pincode(raw.pincode),
        product=clean_text(raw.product), message=message,
        script=detect_script(message), language=language_hint(message),
        category=clean_text(raw.category), query_type=clean_text(raw.query_type),
    )


def from_indiamart(lead) -> RawEnquiry:
    """Map a validated IndiaMartLead onto the common shape."""
    return RawEnquiry(
        source="indiamart", source_id=lead.unique_query_id, received_at=lead.query_time,
        name=lead.sender_name, mobile=lead.sender_mobile or lead.sender_mobile_alt,
        email=lead.sender_email or lead.sender_email_alt, company=lead.sender_company,
        city=lead.sender_city, state=lead.sender_state, pincode=lead.sender_pincode,
        product=lead.product_name, message=lead.message,
        category=lead.mcat_name, query_type=lead.query_type,
    )