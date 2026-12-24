"""Step 4.1: the hand-written messages are valid, private and split the way docs/LABELLING.md says."""
import re

from evals.challenge import FILE, LOCKED, PRACTICE, _all, load

ALL = list(_all(FILE))


def test_every_label_fits_the_schema_and_ids_are_unique():
    assert len(ALL) >= 40
    assert len({e.id for e in ALL}) == len({e.message for e in ALL}) == len(ALL)
    assert {e.half for e in ALL} <= {PRACTICE, LOCKED}


def test_the_locked_half_holds_nothing_claude_wrote():
    assert all(e.author == "hardeep" for e in load(LOCKED))


def test_a_quantity_always_has_a_unit():
    for e in ALL:
        assert all((x.quantity is None) == (x.unit is None) for x in e.gold.lines), e.id


def test_no_phone_numbers_or_emails():
    for e in ALL:
        assert "@" not in re.sub(r"@ ", "", e.message), e.id
        assert not re.search(r"\d[\d\s-]{8,}\d", e.message), e.id
