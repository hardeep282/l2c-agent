"""Read product details out of a message with plain patterns (step 3.9).

This is NOT the Phase 4 extractor. It is a cheap first look, enough to judge how
complete an enquiry is, and the baseline the Phase 4 LLM has to beat to be worth
its cost. It never guesses: a detail that is not stated stays None.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime

from core.leads.flags import buyer_words

# Longer names first, so "eccentric reducer" is not read as a plain reducer.
_TYPES: tuple[tuple[str, re.Pattern], ...] = tuple((k, re.compile(p, re.I)) for k, p in (
    ("REDE", r"\becc(entric)?\.? reducers?\b|एक्सेंट्रिक रिड्यूसर"),
    ("REDC", r"\b(conc(entric)?\.? )?reducers?\b|रिड्यूसर"),
    ("ELB45", r"\b45\s*(deg(ree)?s?|°)?\.?\s*(lr |sr )?(elbows?|bends?)\b|45 डिग्री एल्बो"),
    ("ELB90", r"\b(elbows?|bends?)\b|एल्बो"),
    ("STUB", r"\bstub ends?\b|स्टब एंड"),
    ("CAP", r"\b(end )?caps?\b|एंड कैप|कैप"),
    ("FLGWN", r"\b(weld ?neck|wn(rf)?)( rf)?( flanges?)?\b|वेल्ड नेक"),
    ("FLGSO", r"\b(slip[- ]?on|so(rf)?)( flanges?)\b|\bflanges?\b|फ्लैंज|फ्लेंज"),
    ("CPL", r"\bcouplings?\b|कपलिंग"),
    ("UNI", r"\bunions?\b|यूनियन"),
    ("NIP", r"\bnipples?\b|निप्पल"),
    ("TEE", r"\btees?\b|\bटी\b|(?<!\w)टी(?!\w)"),
))
NO_SCHEDULE = frozenset({"FLGSO", "FLGWN", "CPL", "UNI", "NIP"})  # sold by class, not schedule
_GRADE = re.compile(r"(?<!\d)(304L|316L|304|316)(?![\dA-Z])", re.I)
_DN = re.compile(r"(?<![\w.])(?:DN\s*(\d{2,3})|(\d{2,3})\s*(?:mm\s*NB|NB|mm))(?!\w)", re.I)
_INCH = re.compile(r"(?<![\d/.-])(\d(?:-\d/\d)?|\d/\d|1\.5|0\.5|0\.75)\s*(?:\"|”|inch(?:es)?\b|in\b|इंच|ଇଞ୍ଚ)", re.I)
_SCHEDULE = re.compile(r"(?<!\w)(?:sch(?:edule)?\.?\s*|s)(10|40|80)s?(?!\w)", re.I)
_QTY = re.compile(
    r"(?<![\w./-])(\d{1,6})\s*(?:pcs|pc|pieces|piece|nos|no's|no|numbers|number|mtr|meters|metres|sets|set|पीस|ପିସ୍)(?!\w)",
    re.I)
_INCH_TO_NB = {"1/2": 15, "0.5": 15, "3/4": 20, "0.75": 20, "1": 25, "1-1/2": 40, "1.5": 40, "2": 50, "3": 80, "4": 100, "6": 150}
_SIZES = frozenset(_INCH_TO_NB.values())
_URGENT = re.compile(r"\burgent(ly)?\b|\basap\b|\bimmediate(ly)?\b|\bjaldi\b|तुरंत|जल्दी", re.I)
_WITHIN = re.compile(r"\b(?:within|in)\s+(\d{1,3})\s+days?\b", re.I)
_BY_DATE = re.compile(r"\b(?:by|before)\s+(\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4})\b")
_ANGLE = re.compile(r"\b(?:45|90)\s*(?:deg(?:ree)?s?|°|डिग्री)?", re.I)
_ODIA_DIGITS = str.maketrans("୦୧୨୩୪୫୬୭୮୯०१२३४५६७८९", "01234567890123456789")
_CRITICAL = 4  # grade, size, quantity, schedule


@dataclass(frozen=True)
class LineHint:
    product_type: str
    grade: str | None = None
    size_nb_mm: int | None = None
    schedule: str | None = None
    quantity: int | None = None

    @property
    def completeness(self) -> float:
        """Share of the four details needed to price this line that were stated."""
        schedule_ok = self.schedule is not None or self.product_type in NO_SCHEDULE
        return sum((self.grade is not None, self.size_nb_mm is not None, self.quantity is not None, schedule_ok)) / _CRITICAL


@dataclass(frozen=True)
class SpecHints:
    lines: tuple[LineHint, ...] = ()
    urgent: bool = False
    days_to_need: int | None = None

    @property
    def completeness(self) -> float:
        return sum(x.completeness for x in self.lines) / len(self.lines) if self.lines else 0.0

    @property
    def quotable(self) -> bool:
        """ADR-004 'strong' needs a product, a size or grade, and a quantity on at least one line."""
        return any(x.quantity is not None and (x.size_nb_mm is not None or x.grade is not None) for x in self.lines)


def _product_type(text: str) -> str | None:
    return next((k for k, rule in _TYPES if rule.search(text)), None)


def _size(text: str) -> int | None:
    m = _DN.search(text)
    if m and int(m.group(1) or m.group(2)) in _SIZES:
        return int(m.group(1) or m.group(2))
    m = _INCH.search(text)
    return _INCH_TO_NB.get(m.group(1)) if m else None


def read_line(text: str) -> LineHint | None:
    """One requirement line, or None if no product is named in it."""
    text = text.translate(_ODIA_DIGITS)
    kind = _product_type(text)
    if kind is None:
        return None
    grade, sched, qty = _GRADE.search(text), _SCHEDULE.search(text), _QTY.search(text)
    return LineHint(kind, grade.group(1).upper() if grade else None, _size(text),
                    f"S{sched.group(1)}" if sched else None, int(qty.group(1)) if qty else None)


def read_hints(message: str | None, received_at: datetime) -> SpecHints:
    """Every line in the message (buyers separate them with ';' or new lines), plus timing."""
    text = buyer_words(message)
    lines = tuple(h for part in re.split(r"[;\n]", text) if (h := read_line(part)))
    days = None
    within, by = _WITHIN.search(text), _BY_DATE.search(text)
    if within:
        days = int(within.group(1))
    elif by:
        days = (_date(by.group(1)) - received_at.date()).days if _date(by.group(1)) else None
    return SpecHints(lines, bool(_URGENT.search(text)), days)


def unread_numbers(message: str | None) -> tuple[str, ...]:
    """Numbers in the message that the patterns did not use: a sign that something was missed.

    Only the first grade, size, schedule and quantity of each part are read, so only those are
    crossed out. "200 pcs. Edit: 150 pcs" leaves 150 over.
    """
    text = _BY_DATE.sub(" ", _WITHIN.sub(" ", buyer_words(message).translate(_ODIA_DIGITS)))
    left: list[str] = []
    for part in re.split(r"[;\n]", text):
        if _product_type(part):
            size = _DN if _DN.search(part) else _INCH
            # One at a time and in this order, so "2 inch 304" loses the size and the grade, not a mix of both.
            for rule in (_GRADE, size, _SCHEDULE, _QTY, _ANGLE):
                part = rule.sub(" ", part, count=1)
        left += re.findall(r"\d+(?:[./]\d+)?", part)
    return tuple(left)


def _date(text: str) -> date | None:
    try:
        return datetime.strptime(text, "%d %b %Y").date()
    except ValueError:
        return None
