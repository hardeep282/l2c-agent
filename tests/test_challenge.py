"""Step 4.1: the labelled messages are valid, private and split the way docs/LABELLING.md says."""
import re

from evals.challenge import EXTRA, FILE, LOCKED, PRACTICE, WEAK, _all, load

ALL = list(_all(FILE))


def test_every_label_fits_the_schema_and_ids_are_unique():
    assert len(ALL) >= 40
    assert len({e.id for e in ALL}) == len({e.message for e in ALL}) == len(ALL)
    assert {e.half for e in ALL} <= {PRACTICE, WEAK, EXTRA, LOCKED}


def test_both_halves_are_complete_and_say_who_wrote_them():
    assert [len(load(x)) for x in (PRACTICE, WEAK, EXTRA, LOCKED)] == [40, 14, 10, 50]
    assert {e.author for e in ALL} <= {"claude", "hardeep"}      # never left blank, never guessed (ADR-031)


def test_a_quantity_always_has_a_unit():
    for e in ALL:
        assert all((x.quantity is None) == (x.unit is None) for x in e.gold.lines), e.id


def test_no_phone_numbers_or_emails():
    for e in ALL:
        assert "@" not in re.sub(r"@ ", "", e.message), e.id
        assert not re.search(r"\d[\d\s-]{8,}\d", e.message), e.id


def test_the_weak_spot_messages_test_both_sides_of_the_copying_rule():
    """Six where a detail must NOT be copied, four where it must: a prompt that stops copying altogether fails too."""
    def tagged(tag):
        return [e.gold.lines for e in load(WEAK) if tag in e.tags]
    assert len(tagged("carry_trap")) == 6 and all(any(x.grade is None for x in lines) for lines in tagged("carry_trap"))
    assert len(tagged("carry_said")) == 4 and all(len({x.grade for x in lines}) == 1 and lines[0].grade for lines in tagged("carry_said"))
