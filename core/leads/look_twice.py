"""Hints for the person who approves: what is worth a second look before a price goes out (step 4.8, ADR-042).

Plain code, no AI. A hint changes nothing and stops nothing. It is shown next to the reading.
"""
from core.leads.requirement import OTHER, Requirement

FIELDS = {"product_type": "product", "grade": "grade", "size_nb_mm": "size", "quantity": "quantity"}
MANY = 5000          # the largest single line in our 8,034 synthetic quote lines is 4,560 pieces


def look_twice(read: Requirement, plain: Requirement) -> tuple[str, ...]:
    """Where the free reader understood something else, and quantities larger than anything quoted before.

    The two readings are compared only when they found the same number of items. Free code misses details all the
    time, so a gap says nothing; two different values do.
    """
    hints = []
    if len(read.lines) == len(plain.lines):
        for n, (a, b) in enumerate(zip(read.lines, plain.lines), 1):
            for field, name in FIELDS.items():
                x, y = getattr(a, field), getattr(b, field)
                if x is not None and y is not None and x != y and x != OTHER:
                    hints.append(f"item {n} {name}: read as {x}, free code says {y}")
    hints += [f"item {n} quantity: {x.quantity} is more than we ever quoted on one line"
              for n, x in enumerate(read.lines, 1) if x.quantity and x.quantity > MANY]
    return tuple(hints)
