"""Compare a requirement that was read with the one that should have been (step 4.2).

The same marking for plain code and for an LLM. Every detail ends in one of five piles:
  right      stated and read correctly
  missed     stated, but left empty        (costs a question to the buyer)
  wrong      stated, but read as something else
  invented   NOT stated, but filled in     (the dangerous one: a quote for goods nobody asked for)
  blank      not stated and left empty     (correct)
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from math import sqrt

from core.leads.requirement import Requirement, RequirementLine

RIGHT, MISSED, WRONG, INVENTED, BLANK = "right", "missed", "wrong", "invented", "blank"
ITEM = ("product_type", "grade", "size_nb_mm", "schedule", "quantity", "unit", "small_end_nb_mm", "pressure_class")
HEADER = ("delivery_city", "due", "urgent", "certifications", "budget_inr_per_pc", "same_as_before")


def _pile(want, got) -> str:
    want, got = want or None, got or None      # False and () mean "not stated"
    if want == got:
        return RIGHT if want is not None else BLANK
    if want is None:
        return INVENTED
    return MISSED if got is None else WRONG


def pair_lines(want: tuple[RequirementLine, ...], got: tuple[RequirementLine, ...]):
    """Match lines so that the most details agree; order does not matter. Leftovers pair with None."""
    def agree(w: RequirementLine, g: RequirementLine) -> int:
        return sum(getattr(w, f) is not None and getattr(w, f) == getattr(g, f) for f in ITEM)

    @lru_cache(maxsize=None)
    def best(i: int, used: int) -> tuple[int, tuple[int | None, ...]]:
        if i == len(want):
            return 0, ()
        score, rest = best(i + 1, used)
        top = (score, (None, *rest))
        for j in range(len(got)):
            if not used >> j & 1 and (a := agree(want[i], got[j])):
                score, rest = best(i + 1, used | 1 << j)
                if score + a > top[0]:
                    top = (score + a, (j, *rest))
        return top

    chosen = best(0, 0)[1]
    pairs = [(w, None if j is None else got[j]) for w, j in zip(want, chosen)]
    return pairs + [(None, g) for j, g in enumerate(got) if j not in chosen]


@dataclass
class Grade:
    details: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    lines_missed: int = 0
    lines_extra: int = 0

    @property
    def all_right(self) -> bool:
        """The items are exactly right: nothing missed, wrong or invented in any detail of an item."""
        return not (self.lines_missed or self.lines_extra or any(
            self.details[f][p] for f in ITEM for p in (MISSED, WRONG, INVENTED)))

    @property
    def invents(self) -> bool:
        """At least one detail the buyer never gave, in an item or in the rest (city, date, urgent ...)."""
        return any(c[INVENTED] for c in self.details.values())


def grade(want: Requirement, got: Requirement, received_at: datetime) -> Grade:
    g = Grade()
    for w, r in pair_lines(want.lines, got.lines):
        g.lines_missed += r is None
        g.lines_extra += w is None
        for f in ITEM:
            g.details[f][_pile(getattr(w, f, None), getattr(r, f, None))] += 1
    for f in HEADER:
        a, b = (x.due(received_at) if f == "due" else getattr(x, f) for x in (want, got))
        g.details[f][_pile(*(tuple(sorted(x)) if f == "certifications" else x for x in (a, b)))] += 1
    return g


@dataclass
class Total:
    n: int = 0
    all_right: int = 0
    details: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))
    failed: list[str] = field(default_factory=list)
    inventing: int = 0                         # messages with at least one invented detail
    rest_lost: int = 0                         # messages with something missed or wrong outside the items: city, date, papers ...

    def add(self, name: str, g: Grade) -> None:
        self.n += 1
        self.all_right += g.all_right
        self.inventing += g.invents
        self.rest_lost += any(g.details[f][p] for f in HEADER for p in (MISSED, WRONG))
        if not g.all_right:
            self.failed.append(name)
        for f, c in g.details.items():
            self.details[f].update(c)

    def pile(self, name: str, fields=ITEM) -> int:
        return sum(self.details[f][name] for f in fields)

    def stated(self, fields=ITEM) -> int:
        return sum(self.pile(p, fields) for p in (RIGHT, MISSED, WRONG))

    def not_stated(self, fields=ITEM) -> int:
        return self.pile(INVENTED, fields) + self.pile(BLANK, fields)


def likely_range(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson 95% interval: where the true share plausibly lies, given only n messages."""
    if not n:
        return 0.0, 1.0
    p, z2 = k / n, z * z
    mid, half = p + z2 / (2 * n), z * sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return max(0.0, (mid - half) / (1 + z2 / n)), min(1.0, (mid + half) / (1 + z2 / n))
