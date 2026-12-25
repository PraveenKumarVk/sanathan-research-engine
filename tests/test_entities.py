"""Behavior tests for research_engine.entities using literal records."""
import copy

import pytest

from research_engine.entities import edge, entity_id


def record(**over):
    base = dict(
        version=1, rule_id="later-than", rule_version=1, passage_id="src:1-1", reference="10.129.6",
        source_id="src", edition="Edition", attribution="A. Translator",
        quote="The Gods are later than this world's production.", start=0, end=48,
        subject="this world's production", relation="PRECEDES", object="The Gods",
        polarity="positive", modality="asserted", decision="accept", reason="Direct.", id="prop-1",
        checks={"transcription_match": True}, reviews=[], review_status="unreviewed")
    base.update(over)
    return base


PASSAGE = {"id": "src:1-1", "source_id": "src", "work": "Rigveda", "reference": "10.129.6", "text": "x"}


def review(school=None, decision="confirm", **over):
    item = dict(kind="proposition", question="Q?", proposition_id="prop-1", passage_id="src:1-1",
                quote="q", decision=decision, reviewer="R", version="r1", note="n")
    if school is not None:
        item["school"] = school
    item.update(over)
    return item


# entity_id -------------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("The Gods", "entity:the gods"),
    ("  The \t Gods\n of   Heaven ", "entity:the gods of heaven"),
    ("Straße", "entity:strasse"),
    ("Prajāpati's Śakti!", "entity:prajāpati's śakti!"),
    ("A-B (c), d.", "entity:a-b (c), d."),
    ("Ātman", "entity:ātman"),
])
def test_entity_id_normalizes_case_and_whitespace_only(text, expected):
    assert entity_id(text) == expected


def test_entity_id_keeps_distinct_accents_and_punctuation_distinct():
    assert entity_id("Atman") != entity_id("Ātman")
    assert entity_id("gods") != entity_id("gods.")
    assert entity_id("THE GODS") == entity_id("the   gods")


@pytest.mark.parametrize("bad", [None, 5, b"gods", ["gods"], "", "   ", "\t\n"])
def test_entity_id_rejects_nonstrings_and_empty_results(bad):
    with pytest.raises(ValueError):
        entity_id(bad)


# edge: eligibility ---------------------------------------------------------------------------

@pytest.mark.parametrize("over", [
    dict(decision="defer", subject=None, object=None),
    dict(decision="reject", polarity="negative"),
    dict(relation="FOLLOWS"),
])
def test_non_accepted_precedes_records_have_no_edge(over):
    assert edge(record(**over), PASSAGE, "study-1") is None


def test_edge_requires_matching_passage_and_source():
    with pytest.raises(ValueError):
        edge(record(), dict(PASSAGE, id="src:2-2"), "study-1")
    with pytest.raises(ValueError):
        edge(record(), dict(PASSAGE, source_id="other"), "study-1")


# edge: output --------------------------------------------------------------------------------

def test_edge_has_convention_shape_and_leaves_record_unchanged():
    rec = record()
    before = copy.deepcopy(rec)
    passage_before = copy.deepcopy(PASSAGE)
    result = edge(rec, PASSAGE, "study-1")
    assert result == dict(
        id="prop-1", subject="entity:this world's production", object="entity:the gods",
        relation="PRECEDES", source_id="src", school="", work="Rigveda", passage_id="src:1-1",
        record=before, studies=["study-1"])
    assert rec == before and PASSAGE == passage_before
    result["studies"].append("y")
    assert edge(rec, PASSAGE, "study-1")["studies"] == ["study-1"]


@pytest.mark.parametrize("status", ["unreviewed", "confirmed", "rejected", "disputed"])
def test_every_review_status_yields_an_edge(status):
    result = edge(record(review_status=status), PASSAGE, "s")
    assert result["id"] == "prop-1" and result["record"]["review_status"] == status


def test_arguments_are_normalized_independently_of_the_record():
    result = edge(record(subject="  Ātman  ", object="BRAHMAN"), PASSAGE, "s")
    assert (result["subject"], result["object"]) == ("entity:ātman", "entity:brahman")
    assert result["record"]["subject"] == "  Ātman  "


# edge: school ----------------------------------------------------------------------------------

def test_school_defaults_to_empty_when_missing_or_blank():
    assert edge(record(reviews=[review()]), PASSAGE, "s")["school"] == ""
    assert edge(record(reviews=[review("   ")]), PASSAGE, "s")["school"] == ""
    assert edge(record(reviews=[review(""), review()]), PASSAGE, "s")["school"] == ""


def test_school_is_stripped_and_repeats_collapse():
    reviews = [review(" Advaita "), review("Advaita", reviewer="R2"), review(None), review("  ")]
    assert edge(record(reviews=reviews), PASSAGE, "s")["school"] == "Advaita"


def test_school_counts_rejecting_reviews_too():
    reviews = [review("Advaita", decision="reject")]
    assert edge(record(reviews=reviews, review_status="rejected"), PASSAGE, "s")["school"] == "Advaita"


def test_multiple_distinct_schools_are_rejected():
    reviews = [review("Advaita"), review("Dvaita", reviewer="R2")]
    with pytest.raises(ValueError):
        edge(record(reviews=reviews), PASSAGE, "s")
    # Case is significant: schools are compared as stripped strings.
    with pytest.raises(ValueError):
        edge(record(reviews=[review("Advaita"), review("advaita")]), PASSAGE, "s")


@pytest.mark.parametrize("bad", [5, ["Advaita"], {"name": "x"}, True])
def test_nonstring_school_is_rejected(bad):
    item = review()
    item["school"] = bad
    with pytest.raises(ValueError):
        edge(record(reviews=[item]), PASSAGE, "s")
