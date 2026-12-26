"""Tests for research_engine.inference using literal edges."""
import copy
import itertools

import pytest

from research_engine import inference

RELATIONS = ("PRECEDES", "CAUSES", "PART_OF")
JOINED = {("PRECEDES", "PRECEDES"): "PRECEDES", ("CAUSES", "PRECEDES"): "CAUSE_THEN_ORDER",
          ("PART_OF", "CAUSES"): "PART_OF_CAUSE"}


def edge(eid, subject, relation, obj, passage=None, source="s1", school="Advaita", status="confirmed"):
    return dict(id=eid, source_id=source, passage_id=passage or "p-" + eid, school=school,
                review_status=status, subject=subject, relation=relation, object=obj)


def proof(source, school, subject, relation, obj, steps, passages):
    return dict(source_id=source, school=school, subject=subject, relation=relation,
                object=obj, steps=steps, passages=passages)


def test_empty_gives_empty_list():
    assert inference.derive([]) == []


def test_direct_confirmed_facts_are_kept():
    edges = [edge("e1", "a", "PRECEDES", "b"), edge("e2", "c", "CAUSES", "d"),
             edge("e3", "e", "PART_OF", "f", passage="px")]
    assert inference.derive(edges) == [
        proof("s1", "Advaita", "a", "PRECEDES", "b", ["e1"], ["p-e1"]),
        proof("s1", "Advaita", "c", "CAUSES", "d", ["e2"], ["p-e2"]),
        proof("s1", "Advaita", "e", "PART_OF", "f", ["e3"], ["px"]),
    ]


@pytest.mark.parametrize("status", ["rejected", "disputed", "unreviewed", "accepted", ""])
def test_unconfirmed_edges_are_ignored(status):
    assert inference.derive([edge("e1", "a", "PRECEDES", "b", status=status)]) == []


@pytest.mark.parametrize("school", ["", "   ", "\t"])
def test_edges_without_school_are_ignored(school):
    edges = [edge("e1", "a", "PRECEDES", "b", school=school),
             edge("e2", "b", "PRECEDES", "c", school=school)]
    assert inference.derive(edges) == []


def test_unconfirmed_edge_cannot_complete_a_join():
    edges = [edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c", status="disputed")]
    assert [p["steps"] for p in inference.derive(edges)] == [["e1"]]


@pytest.mark.parametrize("first,second", list(itertools.product(RELATIONS, RELATIONS)))
def test_only_the_three_compositions_exist(first, second):
    out = inference.derive([edge("e1", "a", first, "b"), edge("e2", "b", second, "c")])
    joined = [p for p in out if len(p["steps"]) == 2]
    if (first, second) in JOINED:
        assert joined == [proof("s1", "Advaita", "a", JOINED[(first, second)], "c",
                                ["e1", "e2"], ["p-e1", "p-e2"])]
    else:
        assert joined == []
    assert len(out) == 2 + len(joined)


def test_join_requires_object_to_subject_order():
    edges = [edge("e2", "b", "PRECEDES", "c"), edge("e1", "a", "PRECEDES", "b")]
    out = inference.derive(edges)
    assert [p["steps"] for p in out] == [["e1"], ["e1", "e2"], ["e2"]]
    assert out[1]["subject"] == "a" and out[1]["object"] == "c"
    assert out[1]["passages"] == ["p-e1", "p-e2"]


def test_join_requires_same_source_and_school():
    assert [p["steps"] for p in inference.derive(
        [edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c", source="s2")])] == [["e1"], ["e2"]]
    assert [p["steps"] for p in inference.derive(
        [edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c", school="Samkhya")])] == [["e1"], ["e2"]]


def test_join_requires_distinct_passages():
    edges = [edge("e1", "a", "PRECEDES", "b", passage="same"),
             edge("e2", "b", "PRECEDES", "c", passage="same")]
    assert [p["steps"] for p in inference.derive(edges)] == [["e1"], ["e2"]]


def test_join_requires_three_distinct_nodes():
    edges = [edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "a")]
    assert [p["steps"] for p in inference.derive(edges)] == [["e1"], ["e2"]]
    loop = [edge("e3", "a", "CAUSES", "a"), edge("e4", "a", "PRECEDES", "c")]
    assert all(len(p["steps"]) == 1 for p in inference.derive(loop))


def test_no_chains_longer_than_two_edges():
    edges = [edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c"),
             edge("e3", "c", "PRECEDES", "d")]
    out = inference.derive(edges)
    assert [p["steps"] for p in out] == [["e1"], ["e1", "e2"], ["e2"], ["e2", "e3"], ["e3"]]
    assert not any(p["subject"] == "a" and p["object"] == "d" for p in out)


def test_alternative_paths_are_preserved_and_sorted_by_steps():
    edges = [edge("e9", "m2", "PRECEDES", "z"), edge("e1", "a", "PRECEDES", "m1"),
             edge("e2", "m1", "PRECEDES", "z"), edge("e3", "a", "PRECEDES", "m2"),
             edge("e0", "a", "PRECEDES", "z")]
    out = inference.derive(edges)
    assert [p["steps"] for p in out] == [
        ["e0"], ["e1"], ["e1", "e2"], ["e2"], ["e3"], ["e3", "e9"], ["e9"]]
    a_to_z = [p["steps"] for p in out if (p["subject"], p["object"]) == ("a", "z")]
    assert a_to_z == [["e0"], ["e1", "e2"], ["e3", "e9"]]


def test_identical_duplicate_edges_and_steps_are_deduplicated():
    e1, e2 = edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c")
    out = inference.derive([e1, copy.deepcopy(e1), e2, copy.deepcopy(e2)])
    assert [p["steps"] for p in out] == [["e1"], ["e1", "e2"], ["e2"]]


def test_conflicting_bodies_for_one_edge_id_raise():
    with pytest.raises(ValueError):
        inference.derive([edge("e1", "a", "PRECEDES", "b"), edge("e1", "a", "PRECEDES", "c")])
    with pytest.raises(ValueError):
        inference.derive([edge("e1", "a", "PRECEDES", "b"), edge("e1", "a", "PRECEDES", "b", passage="other")])


@pytest.mark.parametrize("relation", ["CAUSE_THEN_ORDER", "PART_OF_CAUSE", "FOLLOWS", "", "precedes"])
def test_unknown_input_relation_raises(relation):
    with pytest.raises(ValueError):
        inference.derive([edge("e1", "a", relation, "b")])


def test_inputs_are_not_mutated_and_output_is_fresh():
    edges = [edge("e1", "a", "CAUSES", "b"), edge("e2", "b", "PRECEDES", "c")]
    snapshot = copy.deepcopy(edges)
    out = inference.derive(edges)
    out[0]["steps"].append("x")
    out[0]["passages"].append("x")
    assert edges == snapshot
    assert inference.derive(edges)[0]["steps"] == ["e1"]


def test_proof_keys_are_exact():
    out = inference.derive([edge("e1", "a", "PRECEDES", "b")])
    assert set(out[0]) == {"source_id", "school", "subject", "relation", "object", "steps", "passages"}
