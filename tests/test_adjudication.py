"""Unit tests for research_engine.adjudication.apply with literal records and votes."""
import copy
import hashlib
import json

import pytest

from research_engine import adjudication

QUOTE = "Fire causes smoke."


def make_record(rid="r1", quote=QUOTE, subject="Fire", relation="CAUSES", obj="smoke", decision="accept", **extra):
    record = dict(id=rid, passage_id="p:" + rid, source_id="src", reference="1.1", quote=quote, start=0,
                  end=len(quote), subject=subject if decision == "accept" else None, relation=relation,
                  object=obj if decision == "accept" else None, decision=decision, modality="asserted",
                  polarity="positive", reviews=[], review_status="unreviewed", analysis={"left": "Fire"},
                  speaker="Arjuna")
    record.update(extra)
    return record


def vote(rid="r1", reviewer="Amy", school="Advaita", decision="confirm", quote=QUOTE, **extra):
    return dict(id=rid, quote=quote, reviewer=reviewer, school=school, decision=decision, **extra)


def corrected(rid="r1", reviewer="Amy", subject="smoke", relation="CAUSES", obj="Fire", **extra):
    return vote(rid, reviewer, correction=dict(subject=subject, relation=relation, object=obj), **extra)


def changed_id(rid, subject, relation, obj):
    payload = json.dumps([rid, subject, relation, obj], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_one(votes, record=None):
    [result] = adjudication.apply([record or make_record()], votes)
    return result


def test_empty_inputs_give_empty_list():
    assert adjudication.apply([], []) == []


def test_unreviewed_records_keep_everything_and_gain_empty_fields():
    records = [make_record("a"), make_record("b", decision="defer"), make_record("c", decision="reject")]
    result = adjudication.apply(records, [])
    assert [r["id"] for r in result] == ["a", "b", "c"]
    for original, item in zip(records, result):
        assert item["reviews"] == [] and item["review_status"] == "unreviewed"
        assert item["school"] == "" and item["effective"] is None
        assert {k: v for k, v in item.items() if k not in ("school", "effective")} == original


def test_plain_confirmation_uses_the_original_id():
    result = apply_one([vote()])
    assert result["review_status"] == "confirmed" and result["school"] == "Advaita"
    assert result["effective"] == dict(id="r1", subject="Fire", relation="CAUSES", object="smoke")
    assert result["reviews"] == [vote()]
    assert result["analysis"] == {"left": "Fire"} and result["speaker"] == "Arjuna" and result["quote"] == QUOTE


def test_rejection_has_no_effective_triple():
    result = apply_one([vote(decision="reject")])
    assert (result["review_status"], result["effective"], result["school"]) == ("rejected", None, "Advaita")


def test_correction_creates_a_derived_id_and_preserves_the_vote():
    entry = corrected()
    result = apply_one([entry])
    assert result["review_status"] == "confirmed"
    assert result["effective"] == dict(id=changed_id("r1", "smoke", "CAUSES", "Fire"), subject="smoke",
                                       relation="CAUSES", object="Fire")
    assert result["reviews"] == [entry] and result["subject"] == "Fire" and result["object"] == "smoke"
    assert result["effective"]["id"] != "r1"


def test_correction_can_change_relation_only_and_non_ascii_ids_use_raw_characters():
    result = apply_one([corrected(subject="Fire", relation="PART_OF", obj="smoke")])
    assert result["effective"]["id"] == changed_id("r1", "Fire", "PART_OF", "smoke")
    record = make_record(quote="Śiva causes Kṛṣṇa.", subject="Śiva", obj="Kṛṣṇa")
    entry = vote(quote=record["quote"], correction=dict(subject="Kṛṣṇa", relation="PRECEDES",
                                                         object="Śiva"))
    [result] = adjudication.apply([record], [entry])
    assert result["effective"]["id"] == changed_id("r1", "Kṛṣṇa", "PRECEDES", "Śiva")


def test_correction_equal_to_the_original_triple_keeps_the_original_id():
    result = apply_one([corrected(subject="Fire", relation="CAUSES", obj="smoke")])
    assert result["effective"] == dict(id="r1", subject="Fire", relation="CAUSES", object="smoke")


def test_agreeing_reviewers_confirm_and_reviews_are_sorted_by_reviewer():
    votes = [vote(reviewer="Zed"), vote(reviewer="Amy"), vote(reviewer="Bo")]
    result = apply_one(votes)
    assert [r["reviewer"] for r in result["reviews"]] == ["Amy", "Bo", "Zed"]
    assert result["review_status"] == "confirmed" and result["effective"]["id"] == "r1"


def test_agreeing_corrections_confirm_with_one_effective_triple():
    result = apply_one([corrected(reviewer="Amy"), corrected(reviewer="Bo")])
    assert result["review_status"] == "confirmed"
    assert result["effective"]["id"] == changed_id("r1", "smoke", "CAUSES", "Fire")


def test_correction_matching_an_uncorrected_confirmation_is_agreement():
    result = apply_one([vote(reviewer="Amy"), corrected(reviewer="Bo", subject="Fire", obj="smoke")])
    assert result["review_status"] == "confirmed" and result["effective"]["id"] == "r1"


@pytest.mark.parametrize("votes", [
    [vote(reviewer="Amy"), corrected(reviewer="Bo")],                               # uncorrected vs correction
    [corrected(reviewer="Amy"), corrected(reviewer="Bo", relation="PRECEDES")],     # different corrections
    [vote(reviewer="Amy"), vote(reviewer="Bo", decision="reject")],                 # mixed votes
    [corrected(reviewer="Amy"), vote(reviewer="Bo", decision="reject")],
])
def test_disagreement_is_disputed_without_effective(votes):
    result = apply_one(votes)
    assert result["review_status"] == "disputed" and result["effective"] is None
    assert result["school"] == "Advaita" and len(result["reviews"]) == 2


def test_input_is_not_mutated_and_output_is_independent():
    records = [make_record("a"), make_record("b")]
    votes = [corrected("a"), vote("b", decision="reject")]
    before = copy.deepcopy((records, votes))
    result = adjudication.apply(records, votes)
    assert (records, votes) == before
    result[0]["reviews"][0]["reviewer"] = "changed"
    result[0]["analysis"]["left"] = "changed"
    assert (records, votes) == before
    assert [r["id"] for r in adjudication.apply(records, votes)] == ["a", "b"]


def test_votes_for_several_records_attach_in_record_order():
    records = [make_record("a"), make_record("b", decision="defer"), make_record("c")]
    result = adjudication.apply(records, [vote("c", decision="reject"), vote("a")])
    assert [(r["id"], r["review_status"]) for r in result] == [("a", "confirmed"), ("b", "unreviewed"),
                                                              ("c", "rejected")]


@pytest.mark.parametrize("votes,record", [
    ([vote(rid="missing")], None),
    ([vote(quote="Other.")], None),
    ([vote(decision="correct")], None),
    ([vote(decision="maybe")], None),
    ([vote(reviewer=" ")], None),
    ([vote(school="")], None),
    (["not a dict"], None),
    ([vote(), vote()], None),                                           # duplicate reviewer
    ([vote(reviewer="Amy"), vote(reviewer="Bo", school="Madhva")], None),   # conflicting schools
    ([vote()], make_record(decision="defer")),
    ([vote()], make_record(decision="reject")),
    ([vote(decision="reject")], make_record(decision="defer")),
])
def test_standard_vote_validation_errors(votes, record):
    with pytest.raises(ValueError):
        apply_one(votes, record)


@pytest.mark.parametrize("correction", [
    None, "smoke", ["smoke"], {},
    dict(subject="smoke", relation="CAUSES"),                                       # missing object
    dict(subject="smoke", relation="CAUSES", object="Fire", extra="x"),             # extra key
    dict(subject="", relation="CAUSES", object="Fire"),
    dict(subject="   ", relation="CAUSES", object="Fire"),
    dict(subject="smoke", relation="CAUSES", object=""),
    dict(subject=None, relation="CAUSES", object="Fire"),
    dict(subject=5, relation="CAUSES", object="Fire"),
    dict(subject="smoke", relation="CAUSES", object=["Fire"]),
    dict(subject="water", relation="CAUSES", object="Fire"),                        # not in quote
    dict(subject="smoke", relation="CAUSES", object="fire"),                        # case differs from quote
    dict(subject="Fire", relation="CAUSES", object="Fire"),                         # same argument
    dict(subject="smoke", relation="LIKES", object="Fire"),
    dict(subject="smoke", relation="causes", object="Fire"),
    dict(subject="smoke", relation="CAUSE_THEN_ORDER", object="Fire"),
    dict(subject="smoke", relation="PART_OF_CAUSE", object="Fire"),
    dict(subject="smoke", relation=None, object="Fire"),
])
def test_malformed_corrections_are_rejected(correction):
    entry = vote()
    entry["correction"] = correction
    with pytest.raises(ValueError):
        apply_one([entry])


def test_correction_arguments_must_resolve_to_distinct_entities():
    record = make_record(quote="Atman causes ātman.", subject="Atman", obj="ātman")
    entry = vote(quote=record["quote"], correction=dict(subject="Atman", relation="CAUSES", object="ātman"))
    with pytest.raises(ValueError):
        adjudication.apply([record], [entry])
    record = make_record(quote="Atman causes Brahman.", subject="Atman", obj="Brahman")
    entry = vote(quote=record["quote"], correction=dict(subject="Atman", relation="CAUSES", object="Brahman"))
    assert adjudication.apply([record], [entry])[0]["effective"]["id"] == "r1"


def test_corrections_on_rejections_are_invalid_even_when_well_formed():
    entry = vote(decision="reject", correction=dict(subject="smoke", relation="CAUSES", object="Fire"))
    with pytest.raises(ValueError):
        apply_one([entry])
    entry["correction"] = None
    with pytest.raises(ValueError):
        apply_one([entry])


@pytest.mark.parametrize("changes", [dict(subject=None), dict(obj=None), dict(subject=5), dict(obj=["smoke"])])
def test_accepted_items_need_string_original_arguments(changes):
    record = make_record()
    record["subject" if "subject" in changes else "object"] = changes.get("subject", changes.get("obj"))
    with pytest.raises(ValueError):
        apply_one([vote()], record)
