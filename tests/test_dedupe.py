

"""Step 3.7: spotting repeat enquiries (exact ID, same buyer + product, quantity conflict)."""
from datetime import datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from adapters.indiamart.models import IST
from core.leads.dedupe import (NEW, SAME_ID, SAME_NEED, WINDOW, buyer_key, conflicting_quantities,
                               find_duplicates, quantities, ref)
from core.leads.normalise import RawEnquiry, normalise

T0 = datetime(2025, 3, 3, 10, 0, tzinfo=IST)


def enq(qid, hours=0.0, mobile="+91-9400716331", email=None, product="SS 304 Elbow",
        message="Need SS 304 elbow 2 inch 60 nos", source="indiamart"):
    return normalise(RawEnquiry(source=source, source_id=qid, received_at=T0 + timedelta(hours=hours),
                                mobile=mobile, email=email, product=product, message=message))


def by_ref(decisions):
    return {d.ref: d for d in decisions}


def test_first_enquiry_is_new_and_repeat_within_48h_links_to_it():
    d = by_ref(find_duplicates([enq("1"), enq("2", hours=30, message="Sir 60 pcs elbow rate bhejo")]))
    assert d["indiamart:1"].reason == NEW and d["indiamart:1"].duplicate_of is None
    assert (d["indiamart:2"].duplicate_of, d["indiamart:2"].reason) == ("indiamart:1", SAME_NEED)


def test_phone_written_differently_still_matches_after_normalising():
    d = by_ref(find_duplicates([enq("1", mobile="094007 16331"), enq("2", hours=2, mobile="+919400716331")]))
    assert d["indiamart:2"].duplicate_of == "indiamart:1"


def test_after_the_window_it_is_a_new_need():
    d = by_ref(find_duplicates([enq("1"), enq("2", hours=49)]))
    assert d["indiamart:2"].reason == NEW
    assert WINDOW == timedelta(hours=48)


def test_window_is_counted_from_the_first_enquiry_not_the_last_repeat():
    d = by_ref(find_duplicates([enq("1"), enq("2", hours=40), enq("3", hours=60)]))
    assert d["indiamart:2"].reason == SAME_NEED
    assert d["indiamart:3"].reason == NEW


def test_different_product_or_different_buyer_is_not_a_repeat():
    d = by_ref(find_duplicates([enq("1"), enq("2", hours=1, product="SS 304 Flange"),
                                enq("3", hours=1, mobile="+91-9876543210")]))
    assert d["indiamart:2"].reason == NEW and d["indiamart:3"].reason == NEW


def test_product_match_ignores_case_and_spaces():
    d = by_ref(find_duplicates([enq("1", product="SS 304 Elbow"), enq("2", hours=1, product=" ss 304 elbow ")]))
    assert d["indiamart:2"].reason == SAME_NEED


def test_conflicting_quantities_mean_a_new_requirement():
    first = enq("1", message="Need PVC Pipe Fittings 50mm 122 pcs. Send rate.")
    second = enq("2", hours=6, message="Need PVC Pipe Fittings 2 inch 186 nos. Send rate.")
    assert by_ref(find_duplicates([first, second]))["indiamart:2"].reason == NEW
    assert by_ref(find_duplicates([first, second], check_quantities=False))["indiamart:2"].reason == SAME_NEED


def test_a_later_repeat_can_match_the_second_need_when_the_first_conflicts():
    d = by_ref(find_duplicates([enq("1", message="elbow 60 nos"), enq("2", hours=1, message="elbow 200 nos"),
                                enq("3", hours=2, message="elbow 200 pcs please")]))
    assert d["indiamart:2"].reason == NEW
    assert d["indiamart:3"].duplicate_of == "indiamart:2"


def test_email_is_used_when_there_is_no_mobile():
    a = enq("1", mobile=None, email="Buyer@Acme.example")
    b = enq("2", hours=3, mobile=None, email="buyer@acme.example")
    assert buyer_key(a) == "buyer@acme.example"
    assert by_ref(find_duplicates([a, b]))["indiamart:2"].duplicate_of == "indiamart:1"


def test_unknown_buyer_or_missing_product_is_never_matched():
    d = by_ref(find_duplicates([enq("1", mobile=None), enq("2", hours=1, mobile=None),
                                enq("3", product=None), enq("4", hours=1, product=None)]))
    assert all(x.reason == NEW for x in d.values())


def test_same_query_id_twice_is_an_exact_repeat():
    out = find_duplicates([enq("1"), enq("1")])
    assert [x.reason for x in out] == [NEW, SAME_ID]
    assert out[1].duplicate_of == "indiamart:1"


def test_same_query_id_from_a_different_source_is_a_different_enquiry():
    out = find_duplicates([enq("1"), enq("1", source="website_form", product="SS 304 Flange")])
    assert [x.reason for x in out] == [NEW, NEW]


def test_quantities_are_read_in_several_scripts_and_units():
    assert quantities("elbow 25NB sch 40 60 nos; tee 50 numbers; 110 no's") == {60, 50, 110}
    assert quantities("6 इंच एल्बो 45 पीस चाहिए") == {45}
    assert quantities("୧ ଇଞ୍ଚ flange ୩୦ ପିସ୍ ଦରକାର") == {30}
    assert quantities("2 inch 168 mtr, 5 kg, 3 sets") == {168, 5, 3}
    assert quantities("50mm pipe, sch 40") == frozenset()
    assert quantities(None) == frozenset()


def test_conflict_needs_quantities_on_both_sides():
    assert conflicting_quantities("60 nos", "200 nos")
    assert not conflicting_quantities("60 nos", "60 pcs and 10 nos")
    assert not conflicting_quantities("60 nos", "PNS call from buyer")
    assert not conflicting_quantities(None, "60 nos")


def test_ref_is_source_and_id():
    assert ref(enq("42")) == "indiamart:42"


_enquiries = st.lists(
    st.builds(lambda i, h, m, p, q: enq(str(i), hours=h, mobile=m, product=p, message=f"item {q} nos"),
              st.integers(0, 30), st.floats(0, 200), st.sampled_from(["9400716331", "9876543210", None]),
              st.sampled_from(["SS 304 Elbow", "SS 316 Tee"]), st.sampled_from([10, 20])),
    max_size=25)


@settings(max_examples=300, deadline=None)
@given(_enquiries, st.randoms())
def test_result_does_not_depend_on_input_order_and_links_point_back_in_time(items, rnd):
    first = find_duplicates(items)
    shuffled = list(items)
    rnd.shuffle(shuffled)
    assert find_duplicates(shuffled) == first
    when = {}
    for e in sorted(items, key=lambda e: (e.received_at, ref(e))):
        when.setdefault(ref(e), e.received_at)
    for d in first:
        assert (d.duplicate_of is None) == (d.reason == NEW)
        if d.reason == SAME_NEED:
            assert when[d.duplicate_of] <= when[d.ref]