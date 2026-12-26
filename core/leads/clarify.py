"""What happens after a message is read: quote it, ask ONE question, or give it to a person (step 4.7, ADR-041).

Plain code, no AI, and it cannot send anything: it returns a draft for a person to look at.

The question is built only from our own word lists and from values the form has already checked. The buyer's
text is not even handed to next_step(), so nothing a buyer writes can end up in a message from us.
"""
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from core.leads.normalise import detect_script, language_hint
from core.leads.requirement import OTHER, Requirement, RequirementLine
from core.leads.spec_hints import LineHint

READY, ASK, PERSON = "ready", "ask", "person"
ENGLISH, HINGLISH, HINDI = "english", "hinglish", "hindi"

# The names buyers use, not our internal codes.
PRODUCT = {"ELB90": "90 degree elbow", "ELB45": "45 degree elbow", "TEE": "equal tee", "REDC": "concentric reducer",
           "REDE": "eccentric reducer", "CAP": "end cap", "STUB": "stub end", "FLGSO": "slip-on flange",
           "FLGWN": "weld neck flange", "CPL": "socket weld coupling", "UNI": "threaded union", "NIP": "hex nipple"}
INCH = {6: "1/8", 8: "1/4", 10: "3/8", 15: "1/2", 20: "3/4", 25: "1", 32: "1-1/4", 40: "1-1/2", 50: "2", 65: "2-1/2", 80: "3",
        100: "4", 125: "5", 150: "6", 200: "8", 250: "10", 300: "12", 350: "14", 400: "16", 450: "18", 500: "20", 600: "24"}
# What our price list has (reference/products.csv, checked by a test). Anything else needs a person, not a question.
_FORGED = ("CPL", "UNI", "NIP")
SIZES = {k: (15, 20, 25, 40, 50) if k in _FORGED else (15, 20, 25, 40, 50, 80, 100, 150) for k in PRODUCT}
SCHEDULES = ("S10", "S40")
CLASSES = {"FLGSO": 150, "FLGWN": 150, "CPL": 3000, "UNI": 3000, "NIP": 3000}
# Without these four nothing can be quoted. A missing schedule is not asked for (A-38).
NEEDED = ("product_type", "size_nb_mm", "grade", "quantity")
PLAIN = {"product_type": "product", "size_nb_mm": "size", "grade": "grade", "quantity": "quantity"}

WORDS = {
    ENGLISH: {
        "thanks": "Thank you for your enquiry.", "and": " and ",
        "product_type": "fitting", "size_nb_mm": "size", "grade": "grade",
        "which": "Which {what} do you need for {item}{pieces}?", "which_product": "Which {what} do you need for {item}{pieces}?",
        "how_many": "How many pieces of {item} do you need?", "pieces": ", and how many pieces",
        "same_grade": "Do you need {item} in {grade} as well?",
        "grades": "We make 304, 304L, 316 and 316L.", "sizes": "Our sizes run from 1/2 to {top} inch.",
        "fittings": "We make elbows, tees, reducers, end caps, stub ends, flanges, couplings, unions and nipples.",
        "list": "Could you please tell us the missing details?", "count": "number of pieces",
        "page": "You asked about our {item}. Is this the one you need, and how many pieces?",
        "open": "Which fitting do you need, in which size and grade, and how many pieces?"},
    HINGLISH: {
        "thanks": "Enquiry ke liye dhanyavaad.", "and": " aur ",
        "product_type": "fitting", "size_nb_mm": "size", "grade": "grade",
        "which": "{item} ke liye kaunsa {what} chahiye{pieces}?", "which_product": "{item} ke liye kaunsi {what} chahiye{pieces}?",
        "how_many": "{item} kitne piece chahiye?", "pieces": ", aur kitne piece",
        "same_grade": "Kya {item} bhi {grade} mein chahiye?",
        "grades": "Hum 304, 304L, 316 aur 316L banate hain.", "sizes": "Hamare paas 1/2 se {top} inch tak size hain.",
        "fittings": "Hum elbow, tee, reducer, end cap, stub end, flange, coupling, union aur nipple banate hain.",
        "list": "Kya aap yeh jaankari bata sakte hain?", "count": "kitne piece",
        "page": "Aapne hamare {item} ke baare mein poocha hai. Kya yahi chahiye, aur kitne piece?",
        "open": "Kaunsi fitting chahiye, kis size aur grade mein, aur kitne piece?"},
    HINDI: {
        "thanks": "पूछताछ के लिए धन्यवाद।", "and": " और ",
        "product_type": "फिटिंग", "size_nb_mm": "साइज़", "grade": "ग्रेड",
        "which": "{item} के लिए कौन सा {what} चाहिए{pieces}?", "which_product": "{item} के लिए कौन सी {what} चाहिए{pieces}?",
        "how_many": "{item} कितने पीस चाहिए?", "pieces": ", और कितने पीस",
        "same_grade": "क्या {item} भी {grade} में चाहिए?",
        "grades": "हम 304, 304L, 316 और 316L बनाते हैं।", "sizes": "हमारे पास 1/2 से {top} inch तक साइज़ हैं।",
        "fittings": "हम elbow, tee, reducer, end cap, stub end, flange, coupling, union और nipple बनाते हैं।",
        "list": "क्या आप यह जानकारी बता सकते हैं?", "count": "कितने पीस",
        "page": "आपने हमारे {item} के बारे में पूछा है। क्या यही चाहिए, और कितने पीस?",
        "open": "कौन सी फिटिंग चाहिए, किस साइज़ और ग्रेड में, और कितने पीस?"}}
# language_hint() knows only a few Hinglish words; these are as clear and never occur in the English messages.
_MORE_HINGLISH = re.compile(r"\b(aur|bhi|dono|wala|wale|wali|nag|bhai|mein|bhejna|kitna|kitne)\b", re.I)


@dataclass(frozen=True)
class NextStep:
    action: str                                    # ready, ask or person
    why: tuple[str, ...] = ()
    asks: tuple[tuple[int, str], ...] = ()         # (item number from 0, missing detail)
    draft: str | None = None                       # never sent: a person looks at it first


def reply_language(message: str | None) -> str:
    """The language to answer in. Odia and Bengali get English until somebody who writes them has checked a text."""
    script, language = detect_script(message), language_hint(message)
    if script == "devanagari":
        return HINDI
    return HINGLISH if language == "hi" or (script == "latin" and _MORE_HINGLISH.search(message)) else ENGLISH


def describe(line: RequirementLine | LineHint) -> str:
    """The item as we understood it, so the buyer can correct us. Only names and values from our own lists."""
    size = INCH.get(line.size_nb_mm)
    small = INCH.get(getattr(line, "small_end_nb_mm", None))
    pressure = getattr(line, "pressure_class", None)
    parts = (PRODUCT.get(line.product_type), size and (f"{size} x {small} inch" if small else f"{size} inch"), line.grade,
             line.schedule and f"SCH {line.schedule[1:]}", pressure and f"class {pressure}")
    text = " ".join(p for p in parts if p)
    pcs = f"{line.quantity} pcs" if line.quantity else ""
    return f"{text} ({pcs})" if text and pcs else text or pcs


def next_step(read: Requirement, language: str = ENGLISH, page: LineHint | None = None) -> NextStep:
    """page: the product page the buyer clicked. It is used only when the message names no item at all."""
    if why := _for_a_person(read):
        return NextStep(PERSON, why)
    w = WORDS[language]
    if not any(describe(x) for x in read.lines):
        text = w["page"].format(item=describe(page)) if page else _choices((), {0: NEEDED}, w) + w["open"]
        return NextStep(ASK, ("no item in the message",), (), f"{w['thanks']} {text}")
    gaps = {i: tuple(f for f in NEEDED if getattr(x, f) is None) for i, x in enumerate(read.lines) if describe(x)}
    gaps = {i: g for i, g in gaps.items() if g}
    if not gaps:
        return NextStep(READY)
    asks = tuple((i, f) for i, g in gaps.items() for f in g)
    why = tuple(f"{PLAIN[f]} missing" for f in NEEDED if any(f == a for _, a in asks))
    return NextStep(ASK, why, asks, f"{w['thanks']} {_question(read.lines, gaps, w)}")


def _for_a_person(read: Requirement) -> tuple[str, ...]:
    why = []
    if read.same_as_before:
        why.append("wants the same as last time: look up the past order")
    if any(OTHER in (x.product_type, x.grade) for x in read.lines):
        why.append("asks for something we do not sell")
    elif any(not _listed(x) for x in read.lines):
        why.append("a size, schedule or class that is not in our price list")
    if any(x.unit not in (None, "pcs") for x in read.lines):
        why.append("not counted in pieces")
    return tuple(why)


def _listed(x: RequirementLine) -> bool:
    return ((x.size_nb_mm is None or x.size_nb_mm in SIZES.get(x.product_type, SIZES["TEE"]))
            and (x.schedule is None or x.schedule in SCHEDULES)
            and (x.pressure_class is None or x.product_type is None or x.pressure_class == CLASSES.get(x.product_type)))


def _join(parts: Sequence[str], word: str) -> str:
    return word.join((", ".join(parts[:-1]), parts[-1])) if len(parts) > 1 else parts[0]


def _question(lines: tuple[RequirementLine, ...], gaps: dict[int, tuple[str, ...]], w: dict[str, str]) -> str:
    """One question, however much is missing: one sentence if every item lacks the same, otherwise one short list.

    What the buyer can choose from comes first, so the message ends with the question.
    """
    if len(set(gaps.values())) > 1:
        rows = [f"{n}. {describe(lines[i])}: " + _join([w.get(f, w["count"]) for f in g], w["and"])
                for n, (i, g) in enumerate(gaps.items(), 1)]
        return "\n".join([_choices(lines, gaps, w) + w["list"], *rows])
    missing, items = next(iter(gaps.values())), _join([describe(lines[i]) for i in gaps], w["and"])
    known = {x.grade for x in lines if x.grade}
    if missing == ("grade",) and len(known) == 1:                       # "304 elbow and a tee": the tee in 304 as well?
        return w["same_grade"].format(item=items, grade=known.pop())
    if missing == ("quantity",):
        return w["how_many"].format(item=items)
    form = w["which_product" if "product_type" in missing else "which"]
    what = _join([w[f] for f in missing if f != "quantity"], w["and"])
    return _choices(lines, gaps, w) + form.format(what=what, item=items, pieces=w["pieces"] if "quantity" in missing else "")


def _choices(lines: Sequence[RequirementLine], gaps: dict[int, tuple[str, ...]], w: dict[str, str]) -> str:
    """What the buyer can choose from, for the details that are missing. Couplings, unions and nipples stop at 2 inch."""
    missing = {f for g in gaps.values() for f in g}
    kinds = {lines[i].product_type if lines else None for i, g in gaps.items() if "size_nb_mm" in g}
    top = INCH[max(max(SIZES.get(k, SIZES["TEE"])) for k in kinds)] if kinds else ""
    return "".join(w[text].format(top=top) + " " for f, text in (("product_type", "fittings"), ("size_nb_mm", "sizes"),
                                                                ("grade", "grades")) if f in missing)
