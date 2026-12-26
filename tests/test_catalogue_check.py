"""ADR-038: plain code looks again when the LLM says "we do not sell this". No key, no internet, no money."""
import csv
from datetime import datetime

import pytest

from adapters.indiamart.models import IST
from agents.fake_extractor import FakeExtractor
from core.leads.catalogue_check import CatalogueChecked, check, sold_names
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import Requirement, RequirementLine
from evals.challenge import LOCKED, load
from evals.leads_data import DATA

NOW = datetime(2026, 12, 21, 11, 0, tzinfo=IST)


def items(*rows):
    return Requirement(lines=tuple(RequirementLine(product_type=p, grade=g, size_nb_mm=s, quantity=q) for p, g, s, q in rows))


def checked(message, *rows):
    after = check(message, items(*rows), PlainCodeExtractor().extract(message, NOW).requirement)
    return [x.product_type for x in after.lines]


@pytest.mark.parametrize("message, code", [
    ("316 socket weld coupling 1 inch 20 pcs", "CPL"), ("316 SW couplings 1 inch 20 pcs", "CPL"),
    ("316 socketweld full coupling 1 inch 20 pcs", "CPL"), ("316 threaded union 1 inch 20 pcs", "UNI"),
    ("316 hex nipple 1 inch 20 pcs", "NIP")])
def test_a_product_we_sell_gets_its_name_back(message, code):
    assert checked(message, ("OTHER", "316", 25, 20)) == [code]


@pytest.mark.parametrize("message", [
    "316 socket weld elbow 1 inch 20 pcs", "316 ball valve 1 inch 20 pcs", "316 socket weld half coupling 1 inch 20 pcs",
    "316 socket weld coupling received. Now send ball valve 316 1 inch 20 pcs",               # OTHER is the valve
    "316 socket weld elbow 1 inch 20 pcs, 316 socket weld coupling 1 inch 20 pcs"])           # which of the two is it?
def test_when_in_doubt_a_person_decides(message):
    assert checked(message, ("OTHER", "316", 25, 20)) == ["OTHER"]


def test_every_other_detail_must_agree():
    message = "316 socket weld coupling 1 inch 20 pcs"
    for grade, size, quantity in (("304", 25, 20), ("316", 50, 20), ("316", 25, 200), ("316", None, 20)):
        assert checked(message, ("OTHER", grade, size, quantity)) == ["OTHER"]


def test_only_other_is_ever_touched_and_only_the_product():
    message = "304 tee 2 inch 5 pcs; 316 socket weld coupling 1 inch 20 pcs"
    read = items(("TEE", "304", 50, 5), ("OTHER", "316", 25, 20))
    after = check(message, read, PlainCodeExtractor().extract(message, NOW).requirement)
    assert after == items(("TEE", "304", 50, 5), ("CPL", "316", 25, 20))
    assert checked(message, ("CAP", "304", 50, 5), ("CPL", "316", 25, 20)) == ["CAP", "CPL"]     # a wrong name is not its job


def test_a_product_already_read_right_is_not_counted_twice():
    message = "316 socket weld coupling 1 inch 20 pcs and 316 1 inch 20 pcs of the other one"
    assert checked(message, ("CPL", "316", 25, 20), ("OTHER", "316", 25, 20)) == ["CPL", "OTHER"]


def test_more_unknown_items_than_names_means_hands_off():
    """Plain code mixes up items split by a comma, so it would have called the strainer a coupling."""
    message = "316 strainer 1 inch 20 pcs, 304 socket weld coupling 2 inch 5 pcs"
    assert checked(message, ("OTHER", "316", 25, 20), ("OTHER", "304", 50, 5)) == ["OTHER", "OTHER"]


def test_it_fits_the_same_socket():
    message = "316 socket weld coupling 1 inch 20 pcs"
    reader = CatalogueChecked(FakeExtractor({message: items(("OTHER", "316", 25, 20))}))
    assert reader.name.endswith("+ check") and reader.extract(message, NOW).requirement.lines[0].product_type == "CPL"


def test_the_exam_score_does_not_depend_on_the_check():
    """No locked message names one of these products, so 48 of 50 is the same with the check and without it."""
    assert not any(sold_names(e.message) for e in load(LOCKED))


@pytest.mark.skipif(not DATA.exists(), reason="needs the synthetic dataset")
def test_the_names_are_the_ones_in_the_catalogue():
    with (DATA / "reference/products.csv").open(encoding="utf-8", newline="") as fh:
        names = {(r["product_type"], r["product_name"]) for r in csv.DictReader(fh)}
    for code, name in names:
        assert set(sold_names(name.replace("Hex Nipple Threaded", "Hex Nipple"))) == ({code} if code in ("CPL", "UNI", "NIP") else set())
