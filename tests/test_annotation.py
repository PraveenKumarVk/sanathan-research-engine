"""Behavior tests for research_engine.annotation.annotate using literal rows and a fake verifier."""
import copy

import pytest

from research_engine.annotation import annotate
from research_engine.research import fingerprint

TEXT = ("6. Who verily knows and who can here declare it, whence it was born and whence comes this creation? "
        "The Gods are later than this world's production. Who knows then whence it first came into being?")
QUOTE = "The Gods are later than this world's production."
START = TEXT.index(QUOTE)
ROW = {
    "id": "src:1-1", "reference": "10.129.6", "source_id": "src", "edition": "Edition 1896",
    "translator": "A. Translator", "work": "Rigveda", "text": TEXT,
}
CHECKS = {"quote_start": 1, "quote_end": 1, "source_sha256": "abc", "transcription_match": True}


class FakeVerifier:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def check(self, row, quote):
        self.calls.append((copy.deepcopy(row), quote))
        if self.error:
            raise self.error
        return dict(CHECKS)


def entry(**over):
    base = dict(passage_id="src:1-1", quote=QUOTE, start=START, subject="this world's production",
                object="The Gods", relation="PRECEDES", school="Samkhya", reviewer="Reviewer A",
                version="r1", note="Checked against the print edition")
    base.update(over)
    return base


def pre_id(**over):
    record = dict(
        version=1, rule_id="manual", rule_version=1, passage_id="src:1-1", reference="10.129.6",
        source_id="src", edition="Edition 1896", attribution="A. Translator", quote=QUOTE,
        start=START, end=START + len(QUOTE), subject="this world's production", relation="PRECEDES",
        object="The Gods", polarity="positive", modality="asserted", decision="accept",
        reason="Attributed annotation")
    record.update(over)
    return record


def test_valid_annotation_builds_complete_confirmed_record():
    verifier = FakeVerifier()
    given = entry()
    record = annotate(ROW, given, verifier)
    expected_id = fingerprint(pre_id())
    expected = dict(pre_id(), id=expected_id, checks=CHECKS)
    expected["reviews"] = [dict(given, decision="confirm", proposition_id=expected_id)]
    expected["review_status"] = "confirmed"
    assert record == expected
    assert verifier.calls == [(ROW, QUOTE)]


def test_id_changes_with_content_but_not_with_reviewer_metadata():
    base = annotate(ROW, entry(), FakeVerifier())
    other_reviewer = annotate(ROW, entry(reviewer="Reviewer B", note="Other", version="r2", school="Nyaya"),
                              FakeVerifier())
    swapped = annotate(ROW, entry(subject="The Gods", object="this world's production"), FakeVerifier())
    assert base["id"] == other_reviewer["id"]
    assert base["id"] != swapped["id"]
    assert (swapped["subject"], swapped["object"]) == ("The Gods", "this world's production")
    assert other_reviewer["reviews"][0]["school"] == "Nyaya"


def test_quote_at_start_zero_and_offsets_use_text_slice():
    row = dict(ROW, text="Day is earlier than night. And more.")
    quote = "Day is earlier than night."
    record = annotate(row, entry(quote=quote, start=0, subject="Day", object="night"), FakeVerifier())
    assert (record["start"], record["end"]) == (0, len(quote))
    assert row["text"][record["start"]:record["end"]] == record["quote"]


def test_inputs_are_not_mutated():
    row, given = copy.deepcopy(ROW), entry()
    before = copy.deepcopy((row, given))
    record = annotate(row, given, FakeVerifier())
    assert (row, given) == before
    record["reviews"][0]["note"] = "changed"
    assert given["note"] == "Checked against the print edition"


@pytest.mark.parametrize("bad", [None, "text", ["a"], 5])
def test_entry_must_be_a_dict(bad):
    with pytest.raises(ValueError):
        annotate(ROW, bad, FakeVerifier())


@pytest.mark.parametrize("field", ["passage_id", "quote", "subject", "object", "school", "reviewer",
                                   "version", "note"])
@pytest.mark.parametrize("value", ["missing", "", "   ", 5, None, ["x"]])
def test_required_strings_must_be_nonblank(field, value):
    given = entry()
    if value == "missing":
        del given[field]
    else:
        given[field] = value
    with pytest.raises(ValueError):
        annotate(ROW, given, FakeVerifier())


@pytest.mark.parametrize("relation", ["missing", "precedes", "PRECEDES ", "LATER_THAN", "", None])
def test_relation_must_be_exactly_precedes(relation):
    given = entry()
    if relation == "missing":
        del given["relation"]
    else:
        given["relation"] = relation
    with pytest.raises(ValueError):
        annotate(ROW, given, FakeVerifier())


def test_passage_id_must_match_row():
    with pytest.raises(ValueError):
        annotate(ROW, entry(passage_id="src:2-2"), FakeVerifier())


@pytest.mark.parametrize("start", ["missing", True, False, 1.0, float(START), "100", None, -1, [START]])
def test_start_must_be_a_nonnegative_exact_int(start):
    given = entry()
    if start == "missing":
        del given["start"]
    else:
        given["start"] = start
    with pytest.raises(ValueError):
        annotate(ROW, given, FakeVerifier())


@pytest.mark.parametrize("start", [START - 1, START + 1, START + 1000, 0])
def test_text_slice_must_equal_quote(start):
    with pytest.raises(ValueError):
        annotate(ROW, entry(start=start), FakeVerifier())


def test_quote_not_present_in_row_text_is_rejected():
    with pytest.raises(ValueError):
        annotate(ROW, entry(quote="The Gods are earlier than this world's production."), FakeVerifier())


@pytest.mark.parametrize("over", [
    dict(subject="the gods"),                      # case differs, not verbatim
    dict(object="the Gods"),
    dict(subject="Rigveda"),                       # absent from quote
    dict(object="creation"),                       # in the passage, outside the quote
    dict(subject="The Gods", object="The Gods"),   # arguments must be distinct
])
def test_arguments_must_be_distinct_and_verbatim_inside_quote(over):
    with pytest.raises(ValueError):
        annotate(ROW, entry(**over), FakeVerifier())


def test_verification_errors_propagate():
    with pytest.raises(ValueError, match="Unverified quotation"):
        annotate(ROW, entry(), FakeVerifier(ValueError("Unverified quotation for src:1-1")))
    with pytest.raises(KeyError):
        annotate(ROW, entry(), FakeVerifier(KeyError("source")))


def test_invalid_entries_do_not_return_partial_records():
    verifier = FakeVerifier()
    with pytest.raises(ValueError):
        annotate(ROW, entry(start=START + 1), verifier)
    with pytest.raises(ValueError):
        annotate(ROW, entry(relation="precedes"), verifier)
