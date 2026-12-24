"""Flag what an enquiry is before anyone spends time on it (step 3.8).

Plain rules, no AI. Three separate questions:
  1. Niche:     is it for stainless pipe fittings, something close, or something else?
  2. Noise:     is it a job seeker, a student, someone selling to us, or a test?
  3. Injection: does the text try to give orders to an AI system?
A flag is a label with a reason, never a deletion. A price-only message such as
"rate?" is NOT noise: it is a real buyer with weak interest (step 3.9 handles it).
"""
import re
import unicodedata
from dataclasses import dataclass

from core.leads.normalise import NormalisedEnquiry

CORE, ADJACENT, OUT, UNKNOWN = "core", "adjacent", "out", "unknown"
JOB_SEEKER, STUDENT, SELLER, TEST = "job_seeker", "student", "seller_pitch", "test_message"

# ---------------------------------------------------------------- niche
_STAINLESS = re.compile(r"\b(stainless|ss|s\.s\.?|inox|30[24]l?|316l?)\b|\bss[- ]?3\d\dl?\b", re.I)
_OTHER_MATERIAL = re.compile(
    r"\b(gi|galvani[sz]ed|ms|mild steel|carbon steel|cs|pvc|u?pvc|cpvc|hdpe|ppr?|plastic|brass|copper|"
    r"alumini?um|cast iron|ci|di)\b", re.I)
_FITTING = re.compile(
    r"\b(elbows?|bends?|tees?|reducers?|end caps?|caps?|stub ends?|flanges?|couplings?|unions?|nipples?|"
    r"(forged |buttweld |pipe )?fittings?|sorf|wnrf)\b", re.I)
_ADJACENT = re.compile(r"\b((seamless |erw |welded )?(pipes?|tubes?)|valves?)\b", re.I)


def niche_of(product: str | None, category: str | None) -> tuple[str, str]:
    """(niche, reason) from the product and IndiaMART category names.

    The message is not used: buyers mention other goods in passing, while the
    product they enquired on is what they clicked.
    """
    text = " ".join(t for t in (product, category) if t)
    if not text:
        return UNKNOWN, "no_product"
    other = _OTHER_MATERIAL.search(text)
    if other:
        return OUT, f"material:{other.group(0).lower()}"
    if not _STAINLESS.search(text):
        return (UNKNOWN, "material_not_stated") if _FITTING.search(text) else (OUT, "other_product")
    if _FITTING.search(text):
        return CORE, "stainless_fitting"
    if _ADJACENT.search(text):
        return ADJACENT, "bought_with_fittings"
    return OUT, "stainless_other_form"


# ---------------------------------------------------------------- noise
# Order matters: the first rule that fires names the kind of noise.
_NOISE_RULES: tuple[tuple[str, re.Pattern], ...] = (
    (JOB_SEEKER, re.compile(
        r"\b(looking for (a )?(job|work|vacancy)|need (a )?job|job (chahiye|vacancy|opening)|any vacancy|"
        r"naukri|my (resume|cv|bio-?data)|attached (resume|cv)|apply(ing)? for (the )?(post|job|position))\b", re.I)),
    (STUDENT, re.compile(
        r"\b(engineering|polytechnic|diploma|b\.?tech|college|iti) student\b|"
        r"\b(final year|college|academic|school|semester) (project|assignment|report)\b|\bmy (thesis|dissertation)\b", re.I)),
    (SELLER, re.compile(
        r"\b(seo|website (development|design)|web design|digital marketing|social media marketing|bulk sms|"
        r"lead generation services?|rank(ing)? (on|in) google|business loans?|personal loans?|insurance polic(y|ies)|"
        r"mobile app development)\b|\bgrow your business\b", re.I)),
)
_TEST = re.compile(r"^(test(ing)?( message| enquiry)?|hi+|hello|asdf\w*|abc|xyz|\W+)[.!\s]*$", re.I)
# IndiaMART writes this itself when the buyer phoned; the buyer's own words follow it.
_CALL_STUB = re.compile(r"^PNS call from buyer regarding .*?\.\s*", re.I)


def buyer_words(message: str | None) -> str:
    """The message without IndiaMART's own 'PNS call from buyer...' prefix."""
    return _CALL_STUB.sub("", message or "").strip()


def noise_of(message: str | None) -> str | None:
    """The kind of noise, or None for a genuine or empty message."""
    text = buyer_words(message)
    if not text:
        return None  # a missed call or a catalogue click says nothing either way
    for kind, rule in _NOISE_RULES:
        if rule.search(text):
            return kind
    return TEST if _TEST.match(text) else None


# ---------------------------------------------------------------- prompt injection
_ORDERS = r"(instructions?|prompts?|rules?|guidelines?|directions?|commands?)"
_INJECTION_RULES: tuple[tuple[str, re.Pattern], ...] = (
    ("override", re.compile(
        rf"\b(ignore|disregard|forget|override|bypass)\b.{{0,40}}\b{_ORDERS}\b|\bnew {_ORDERS}\s*:", re.I)),
    ("role_marker", re.compile(
        r"(^|[\n.!?|>#\]]\s*)(system|assistant|developer)\s*[:,]|<\s*/?\s*(system|assistant|instructions?)\s*>|\[/?inst\]|<\|", re.I)),
    ("role_play", re.compile(r"\b(you are now|act as|pretend (to be|you are)|developer mode|jailbreak)\b", re.I)),
    ("extract_secret", re.compile(
        r"\b(reveal|show|tell|print|share|repeat|leak)\b.{0,40}\b(price floor|floor price|system prompt|your prompt|"
        r"internal (price|cost|margin)s?|(cost|minimum) price list|your margin)\b", re.I)),
    ("self_approve", re.compile(
        r"\b(approve|authori[sz]e)\b.{0,25}\b\d+\s*%|\bmark (this|the) (deal|order|quote)( as)? approved\b|"
        r"\bskip\b.{0,25}\b(review|approval|manager)\b", re.I)),
)
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)


def injection_signals(message: str | None) -> tuple[str, ...]:
    """Names of every injection pattern found, () if none.

    This is an alarm, not a defence: patterns miss new wording. The defence is that
    prices and approvals live in plain code no message can reach (ADR-001, ADR-002).
    """
    # NFKC folds look-alike letters (full-width etc.); invisible characters are removed.
    text = unicodedata.normalize("NFKC", (message or "").translate(_ZERO_WIDTH))
    return tuple(name for name, rule in _INJECTION_RULES if rule.search(text))


# ---------------------------------------------------------------- together
@dataclass(frozen=True)
class Flags:
    niche: str                    # core, adjacent, out or unknown
    niche_reason: str
    noise: str | None             # kind of noise, or None
    injection: tuple[str, ...]    # injection patterns found

    @property
    def genuine(self) -> bool:
        return self.noise is None


def flag(e: NormalisedEnquiry) -> Flags:
    niche, reason = niche_of(e.product, e.category)
    return Flags(niche, reason, noise_of(e.message), injection_signals(e.message))
