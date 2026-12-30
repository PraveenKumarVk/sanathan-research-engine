"""Milestone 1: attributed reviews of extracted origin meanings, on synthetic records."""
import copy
import hashlib
import json
import re

import pytest

QUESTION = "What flows from ember?"
INVALID = re.escape("Invalid origin review")


def apply(entries, question, records):
    from research_engine import origin_reviews
    return origin_reviews.apply(entries, question, records)


def meaning(record):
    """Independent meaning ID from the documented field order."""
    fields = [record["passage_id"], record["start"], record["end"], record["quote"], record["kind"],
              record["origin"], record["predicate"], record["result"], record["speaker"], record["flags"]]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def record(origin="Ember", result="Ash", start=0, *, passage="p:1-9", kind="origin", predicate="flows",
           speaker="Kavi", flags=(), quote=None):
    text = quote if quote is not None else f"From {origin} flows {result}."
    return dict(passage_id=passage, source_id="src", work="W", reference="R", edition="E", translator="T",
                quote=text, start=start, end=start + len(text), sentence=text, predicate=predicate, origin=origin,
                result=result, kind=kind, speaker=speaker, speech=None, flags=list(flags),
                checks=dict(quote_start=1, quote_end=1, source_sha256="0" * 64, transcription_match=True),
                role="proposal", interpretation="unresolved")


def entry(target, decision="confirm", reviewer="Rhea", version="1", note="Checked against the source.", **changes):
    item = dict(kind="origin", question=QUESTION, meaning_id=meaning(target), passage_id=target["passage_id"],
                quote=target["quote"], reviewer=reviewer, version=version, note=note, decision=decision)
    item.update(changes)
    return item


@pytest.fixture()
def records():
    return [record("Ember", "Ash", 0), record("Ash", "Dust", 40), record("Dust", "Clay", 80)]


# --- unreviewed rows --------------------------------------------------------------------------------------------

def test_no_records_and_no_entries_give_an_empty_list():
    assert apply([], QUESTION, []) == []
    assert apply((), QUESTION, []) == []


def test_every_record_gets_a_fresh_aligned_unreviewed_row(records):
    rows = apply([], QUESTION, records)
    assert len(rows) == len(records)
    for row, target in zip(rows, records):
        assert set(row) == {"meaning_id", "review_status", "reviews"}
        assert row["meaning_id"] == meaning(target)
        assert re.fullmatch(r"[0-9a-f]{64}", row["meaning_id"])
        assert row["review_status"] == "unreviewed" and row["reviews"] == []
    assert rows[0]["reviews"] is not rows[1]["reviews"]


def test_ids_use_unescaped_unicode_and_compact_json():
    target = record("Ember", "Ash", 0, quote="From Émber flows “Ash”.", speaker=None, flags=["uncertain"])
    expected = hashlib.sha256(json.dumps(
        ["p:1-9", 0, len(target["quote"]), "From Émber flows “Ash”.", "origin", "Ember", "flows", "Ash", None,
         ["uncertain"]], ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
    assert apply([], QUESTION, [target])[0]["meaning_id"] == expected
    ascii_form = hashlib.sha256(json.dumps(
        ["p:1-9", 0, len(target["quote"]), "From Émber flows “Ash”.", "origin", "Ember", "flows", "Ash", None,
         ["uncertain"]]).encode("utf-8")).hexdigest()
    assert expected != ascii_form


# --- meaning changes --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("field,value", [
    ("passage_id", "p:10-19"), ("start", 1), ("end", 999), ("quote", "From Ember flows Ash!"), ("kind", "production"),
    ("origin", "Embers"), ("predicate", "flowed"), ("result", "Soot"), ("speaker", "Mira"), ("speaker", None),
    ("flags", ["uncertain"]),
])
def test_changing_any_hashed_field_changes_the_meaning_id(field, value):
    base = record()
    assert apply([], QUESTION, [dict(base, **{field: value})])[0]["meaning_id"] != meaning(base)


@pytest.mark.parametrize("field,value", [
    ("sentence", "Another sentence."), ("source_id", "other"), ("work", "X"), ("reference", "Y"),
    ("edition", "Z"), ("translator", "Q"), ("speech", dict(start=1, end=2, cue="c", line=1)),
    ("checks", {}), ("role", "context"), ("interpretation", "wording"),
])
def test_fields_outside_the_meaning_do_not_change_the_id(field, value):
    base = record()
    assert apply([], QUESTION, [dict(base, **{field: value})])[0]["meaning_id"] == meaning(base)


def test_flag_order_is_part_of_the_meaning():
    one = record(flags=["question", "negative"])
    two = record(flags=["negative", "question"])
    assert apply([], QUESTION, [one])[0]["meaning_id"] != apply([], QUESTION, [two])[0]["meaning_id"]


def test_a_review_of_an_old_meaning_is_stale_after_the_wording_changes():
    old = record()
    new = dict(old, result="Soot")
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(old)], QUESTION, [new])


# --- attribution and ordering -----------------------------------------------------------------------------------

def test_a_confirmed_review_is_attached_as_a_deep_copy(records):
    review = entry(records[1], reviewer="Rhea", version="2", note="Direction and wording match.")
    rows = apply([review], QUESTION, records)
    assert [row["review_status"] for row in rows] == ["unreviewed", "confirmed", "unreviewed"]
    assert rows[1]["reviews"] == [review] and rows[1]["reviews"][0] is not review
    assert rows[0]["reviews"] == [] and rows[2]["reviews"] == []
    rows[1]["reviews"][0]["note"] = "changed"
    assert review["note"] == "Direction and wording match."


def test_a_rejection_is_marked_rejected(records):
    rows = apply([entry(records[0], "reject", note="Direction is reversed.")], QUESTION, records)
    assert rows[0]["review_status"] == "rejected"
    assert rows[0]["reviews"][0]["decision"] == "reject" and rows[0]["reviews"][0]["note"] == "Direction is reversed."


def test_all_matching_entries_are_kept_in_input_order(records):
    first = entry(records[2], reviewer="Rhea", version="1")
    second = entry(records[0], reviewer="Omar", version="1")
    third = entry(records[2], reviewer="Omar", version="1", note="Second look.")
    fourth = entry(records[2], reviewer="Rhea", version="2", note="Revised.")
    rows = apply([first, second, third, fourth], QUESTION, records)
    assert rows[2]["reviews"] == [first, third, fourth]
    assert rows[0]["reviews"] == [second] and rows[1]["reviews"] == []


def test_extra_fields_on_a_review_are_preserved(records):
    review = entry(records[0], school="Test school", confidence=0.5)
    assert apply([review], QUESTION, records)[0]["reviews"] == [review]


# --- statuses ---------------------------------------------------------------------------------------------------

def test_two_confirmations_stay_confirmed(records):
    rows = apply([entry(records[0], reviewer="Rhea"), entry(records[0], reviewer="Omar")], QUESTION, records)
    assert rows[0]["review_status"] == "confirmed" and len(rows[0]["reviews"]) == 2


def test_two_rejections_stay_rejected(records):
    rows = apply([entry(records[0], "reject", reviewer="Rhea"), entry(records[0], "reject", reviewer="Omar")],
                 QUESTION, records)
    assert rows[0]["review_status"] == "rejected"


@pytest.mark.parametrize("decisions", [("confirm", "reject"), ("reject", "confirm"),
                                       ("confirm", "reject", "confirm"), ("reject", "confirm", "reject")])
def test_any_mixture_of_decisions_is_disputed(records, decisions):
    reviewers = ["Rhea", "Omar", "Ines"]
    entries = [entry(records[0], d, reviewer=reviewers[i]) for i, d in enumerate(decisions)]
    rows = apply(entries, QUESTION, records)
    assert rows[0]["review_status"] == "disputed"
    assert [r["decision"] for r in rows[0]["reviews"]] == list(decisions)


def test_a_dispute_on_one_record_does_not_touch_the_others(records):
    entries = [entry(records[0], "confirm"), entry(records[0], "reject", reviewer="Omar"), entry(records[1])]
    assert [row["review_status"] for row in apply(entries, QUESTION, records)] == ["disputed", "confirmed",
                                                                                     "unreviewed"]


def test_the_same_reviewer_may_review_again_with_a_new_version(records):
    entries = [entry(records[0], "confirm", version="1"), entry(records[0], "reject", version="2")]
    rows = apply(entries, QUESTION, records)
    assert rows[0]["review_status"] == "disputed" and len(rows[0]["reviews"]) == 2


def test_two_reviewers_may_share_a_version(records):
    rows = apply([entry(records[0], reviewer="Rhea", version="1"), entry(records[0], reviewer="Omar", version="1")],
                 QUESTION, records)
    assert len(rows[0]["reviews"]) == 2


# --- other questions are skipped before anything else is checked -----------------------------------------------

def test_entries_for_other_questions_are_ignored(records):
    other = entry(records[0], question="What springs from stone?")
    assert [row["review_status"] for row in apply([other], QUESTION, records)] == ["unreviewed"] * 3


def test_entries_for_other_questions_are_not_validated_further():
    junk = dict(kind="origin", question="Another question?", meaning_id=None, decision="maybe", reviewer=5)
    assert apply([junk], QUESTION, [record()])[0]["review_status"] == "unreviewed"
    assert apply([junk], QUESTION, []) == []


def test_question_matching_is_exact(records):
    for question in ("what flows from ember?", "What flows from ember? ", "What flows from ember"):
        assert apply([entry(records[0], question=question)], QUESTION, records)[0]["review_status"] == "unreviewed"


def test_duplicate_triples_for_other_questions_do_not_count(records):
    other = entry(records[0], question="Another question?")
    rows = apply([other, entry(records[0])], QUESTION, records)
    assert rows[0]["review_status"] == "confirmed" and len(rows[0]["reviews"]) == 1


# --- invalid entries --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "text", 5, ["confirm"], ()])
def test_an_entry_must_be_a_dict(records, bad):
    with pytest.raises(ValueError, match=INVALID):
        apply([bad], QUESTION, records)


@pytest.mark.parametrize("kind", [None, "", "proposition", "Origin", "reading", 5])
def test_the_kind_must_be_origin(records, kind):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], kind=kind)], QUESTION, records)


def test_a_missing_kind_is_invalid(records):
    item = entry(records[0])
    del item["kind"]
    with pytest.raises(ValueError, match=INVALID):
        apply([item], QUESTION, records)


@pytest.mark.parametrize("question", [None, "", "   ", 5, ["q"]])
def test_the_question_must_be_a_nonblank_string_even_when_it_does_not_match(records, question):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], question=question)], QUESTION, records)


@pytest.mark.parametrize("field", ["meaning_id", "passage_id", "quote", "reviewer", "version", "note"])
@pytest.mark.parametrize("value", ["", "   ", "\n", None, 5, 1.5, ["x"], True])
def test_required_strings_must_be_nonblank(records, field, value):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], **{field: value})], QUESTION, records)


@pytest.mark.parametrize("field", ["meaning_id", "passage_id", "quote", "reviewer", "version", "note", "decision"])
def test_every_required_field_must_be_present(records, field):
    item = entry(records[0])
    del item[field]
    with pytest.raises(ValueError, match=INVALID):
        apply([item], QUESTION, records)


@pytest.mark.parametrize("decision", ["accept", "Confirm", "CONFIRM", "rejected", "confirmed", "", None, 1, True])
def test_the_decision_must_be_confirm_or_reject(records, decision):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], decision=decision)], QUESTION, records)


def test_an_unknown_meaning_id_is_invalid(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], meaning_id="0" * 64)], QUESTION, records)


def test_an_uppercase_meaning_id_does_not_match(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], meaning_id=meaning(records[0]).upper())], QUESTION, records)


def test_a_review_for_a_record_that_is_not_in_the_list_is_invalid(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(record("Moss", "Fern", 500))], QUESTION, records)


def test_any_review_for_this_question_is_invalid_when_there_are_no_records():
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(record())], QUESTION, [])


def test_the_passage_must_match_exactly(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], passage_id="p:2-9")], QUESTION, records)


@pytest.mark.parametrize("quote", ["From Ember flows Ash", "from ember flows ash.", " From Ember flows Ash.",
                                   "From Ember flows Ash. "])
def test_the_quote_must_match_exactly(records, quote):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], quote=quote)], QUESTION, records)


def test_a_duplicate_meaning_reviewer_and_version_is_invalid(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0]), entry(records[0], note="Again.")], QUESTION, records)


def test_a_duplicate_is_invalid_even_with_a_different_decision(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0], "confirm"), entry(records[0], "reject")], QUESTION, records)


def test_one_invalid_entry_fails_the_whole_call_even_after_valid_ones(records):
    with pytest.raises(ValueError, match=INVALID):
        apply([entry(records[0]), entry(records[1], decision="maybe")], QUESTION, records)


def test_the_error_message_is_exactly_invalid_origin_review(records):
    with pytest.raises(ValueError) as caught:
        apply([entry(records[0], decision="maybe")], QUESTION, records)
    assert str(caught.value) == "Invalid origin review"


# --- no mutation ------------------------------------------------------------------------------------------------

def test_inputs_are_not_modified(records):
    entries = [entry(records[0]), entry(records[0], "reject", reviewer="Omar"), entry(records[1])]
    entries_before, records_before = copy.deepcopy(entries), copy.deepcopy(records)
    apply(entries, QUESTION, records)
    assert entries == entries_before and records == records_before


def test_inputs_are_not_modified_when_validation_fails(records):
    entries = [entry(records[0]), entry(records[0])]
    entries_before, records_before = copy.deepcopy(entries), copy.deepcopy(records)
    with pytest.raises(ValueError):
        apply(entries, QUESTION, records)
    assert entries == entries_before and records == records_before


def test_results_are_independent_between_calls(records):
    entries = [entry(records[0])]
    first = apply(entries, QUESTION, records)
    first[0]["reviews"].clear()
    first[0]["review_status"] = "rejected"
    again = apply(entries, QUESTION, records)
    assert again[0]["review_status"] == "confirmed" and len(again[0]["reviews"]) == 1


def test_a_generator_of_entries_is_accepted_once(records):
    rows = apply((item for item in [entry(records[0])]), QUESTION, records)
    assert rows[0]["review_status"] == "confirmed"
