"""Step 5.6: the report of the quote drafts, on the full synthetic data. Skipped when the dataset is not there."""
import pytest

from core.quotes.price import NoPrice
from evals import eval_quotes as ev
from evals.leads_data import DATA
from tests.quote_data import lead, tables

needs_data = pytest.mark.skipif(not DATA.exists(), reason="the synthetic dataset is missing")


@needs_data
def test_old_quotes_and_old_invoices_come_out_the_same():
    q, i = ev.old_quotes(ev.tables()), ev.old_invoices()
    assert (q["lines"], q["costs"], q["paisa"], q["prices"], q["opened"]) == (4024, 3999, 25, 4023, 4024)
    assert i["same"] == i["invoices"] == 1012


@needs_data
def test_every_ready_lead_gets_a_price_and_an_approver():
    c = ev.count(ev.ready_leads(), ev.tables())
    assert c["n"]["priced"] == c["n"]["ready"] == c["n"]["allowed"] == 2894
    assert sorted(c["who"].values()) == [6, 73, 2815] and not c["reasons"]


def test_a_lead_without_a_price_is_counted_with_its_reason():
    book = tables(policies=[])
    with pytest.raises(NoPrice):
        ev.opening_draft(lead(), book)
    c = ev.count([lead(), lead()], book)
    assert c["n"]["ready"] == 2 and c["n"]["priced"] == 0 and sum(c["reasons"].values()) == 2
