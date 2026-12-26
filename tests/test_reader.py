"""Step 4.6: which reader is used, and that one word changes it. No key, no internet, no money."""
from datetime import datetime

import pytest

from adapters.indiamart.models import IST
from agents.fake_extractor import FakeExtractor
from core.leads.reader import CHOICES, READER, chosen_reader
from core.leads.requirement import ExtractorError, Requirement, RequirementLine

NOW = datetime(2026, 12, 26, 11, 0, tzinfo=IST)
CLEAR, MESSY = "SS 304 elbow 2 inch 50 pcs", "316 socket weld coupling 1 inch 20 pcs, jaldi 5 ghante mein"


def item(product, grade, size, quantity):
    return Requirement(lines=(RequirementLine(product_type=product, grade=grade, size_nb_mm=size, quantity=quantity, unit="pcs"),))


def test_the_mix_asks_the_llm_only_when_unsure_and_checks_its_answer():
    llm = FakeExtractor({MESSY: item("OTHER", "316", 25, 20)})
    mix = chosen_reader(llm, "mix")
    assert mix.extract(CLEAR, NOW).requirement == item("ELB90", "304", 50, 50) and llm.calls == []
    assert mix.extract(MESSY, NOW).requirement == item("CPL", "316", 25, 20) and len(llm.calls) == 1


def test_the_llm_alone_reads_everything_and_free_code_never_calls_it():
    llm = FakeExtractor({CLEAR: item("ELB90", "304", 50, 50)})
    assert chosen_reader(llm, "code").extract(CLEAR, NOW).requirement == item("ELB90", "304", 50, 50) and llm.calls == []
    chosen_reader(llm, "llm").extract(CLEAR, NOW)
    assert len(llm.calls) == 1


def test_why_the_mix_was_not_chosen():
    """Free code is sure, so the LLM is not asked, and the city and the boiler certificate are lost (ADR-040)."""
    message = "SS 304 elbow 2 inch 50 pcs, Rourkela delivery, IBR required"
    full = item("ELB90", "304", 50, 50).model_copy(update={"delivery_city": "Rourkela", "certifications": ("IBR",)})
    llm = FakeExtractor({message: full})
    assert chosen_reader(llm, "mix").extract(message, NOW).requirement == item("ELB90", "304", 50, 50)
    assert READER == "llm" and chosen_reader(llm).extract(message, NOW).requirement == full


def test_no_answer_from_the_llm_is_never_replaced_by_a_guess():
    with pytest.raises(ExtractorError):
        chosen_reader(FakeExtractor({MESSY: ExtractorError("busy")}), "mix").extract(MESSY, NOW)


def test_the_choice_is_one_known_word():
    assert READER in CHOICES
    with pytest.raises(ValueError, match="unknown reader"):
        chosen_reader(FakeExtractor({}), "best")
