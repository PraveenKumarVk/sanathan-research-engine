"""Tests for research_engine.ontology using literal data only."""
import copy

import pytest

from research_engine import ontology, rules

KEYS = {"id", "concept", "school", "gloss"}


def ids(found):
    return [s["id"] for s in found]


def test_imports_shared_text_helpers():
    assert ontology.normalize is rules.normalize
    assert ontology.contains is rules.contains


def test_all_senses_for_blank_school_sorted_by_id():
    found = ontology.senses("Atman and Brahman, prakriti and purusha.")
    assert ids(found) == [
        "concept:atman:advaita", "concept:atman:vishishtadvaita",
        "concept:brahman:advaita", "concept:brahman:vishishtadvaita",
        "concept:prakriti:samkhya", "concept:purusha:samkhya",
    ]
    assert all(set(s) == KEYS for s in found)
    assert [(s["concept"], s["school"]) for s in found] == [
        ("atman", "Advaita"), ("atman", "Vishishtadvaita"),
        ("brahman", "Advaita"), ("brahman", "Vishishtadvaita"),
        ("prakriti", "Samkhya"), ("purusha", "Samkhya"),
    ]
    assert all(isinstance(s["gloss"], str) and s["gloss"].strip() for s in found)


def test_glosses_follow_editorial_wording():
    by_id = {s["id"]: s["gloss"].casefold() for s in
             ontology.senses("atman brahman prakriti purusha")}
    assert "ultimately identical with brahman" in by_id["concept:atman:advaita"]
    assert "nondual ultimate reality" in by_id["concept:brahman:advaita"]
    assert "distinct dependent self" in by_id["concept:atman:vishishtadvaita"]
    assert "supreme reality qualified by selves and matter" in by_id["concept:brahman:vishishtadvaita"]
    assert "material nature" in by_id["concept:prakriti:samkhya"]
    assert "conscious witness" in by_id["concept:purusha:samkhya"]


@pytest.mark.parametrize("text,concept", [
    ("The atman", "atman"), ("the ATMA is here", "atman"), ("Ātman", "atman"),
    ("Brahman!", "brahman"), ("prakriti", "prakriti"), ("Prakṛti is prakrti", "prakriti"),
    ("purusha", "purusha"), ("Purusa, the witness", "purusha"),
])
def test_aliases_match_whole_words(text, concept):
    found = ontology.senses(text)
    assert found and {s["concept"] for s in found} == {concept}


@pytest.mark.parametrize("text", ["atmanic", "brahmanical", "nonprakriti", "purushas", "at man", ""])
def test_partial_or_empty_text_has_no_senses(text):
    assert ontology.senses(text) == []


def test_each_sense_appears_once_for_repeated_aliases():
    found = ontology.senses("atman atma atman")
    assert ids(found) == ["concept:atman:advaita", "concept:atman:vishishtadvaita"]


def test_school_filters_exactly_by_normalized_name():
    assert ids(ontology.senses("atman brahman prakriti", "Advaita")) == [
        "concept:atman:advaita", "concept:brahman:advaita"]
    assert ids(ontology.senses("atman brahman", "  VISHISHTADVAITA ")) == [
        "concept:atman:vishishtadvaita", "concept:brahman:vishishtadvaita"]
    found = ontology.senses("prakriti purusha atman", "samkhya")
    assert ids(found) == ["concept:prakriti:samkhya", "concept:purusha:samkhya"]
    assert {s["school"] for s in found} == {"Samkhya"}


def test_blank_school_means_all_senses():
    assert ontology.senses("atman", "   ") == ontology.senses("atman") == ontology.senses("atman", "")


def test_unknown_school_or_no_match_gives_empty_list():
    assert ontology.senses("atman", "Mimamsa") == []
    assert ontology.senses("atman", "advait") == []
    assert ontology.senses("prakriti", "Advaita") == []
    assert ontology.senses("fire and water", "Advaita") == []


@pytest.mark.parametrize("args", [(None,), (5,), (b"atman",), (["atman"],),
                                  ("atman", None), ("atman", 3), ("atman", ["Advaita"])])
def test_nonstring_inputs_raise(args):
    with pytest.raises(ValueError):
        ontology.senses(*args)


def test_results_are_fresh_copies():
    first = ontology.senses("atman")
    snapshot = copy.deepcopy(first)
    first[0]["gloss"] = "changed"
    first.pop()
    assert ontology.senses("atman") == snapshot
