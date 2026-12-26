"""T10: paths.three over literal graph edges."""
import copy

import pytest

from research_engine import paths


def edge(eid, subject, relation, obj, passage=None, source="s1", school="Advaita", status="confirmed"):
    return dict(id=eid, original_id="r-" + eid, source_id=source, passage_id=passage or "p-" + eid,
                school=school, review_status=status, subject=subject, relation=relation, object=obj)


def chain(relation="PRECEDES", names=("a", "b", "c", "d"), prefix="e", **kw):
    return [edge(f"{prefix}{i}", names[i - 1], relation, names[i], **kw) for i in range(1, len(names))]


def steps(edges):
    return [p["steps"] for p in paths.three(edges)]


def test_empty_gives_empty_list():
    assert paths.three([]) == []


def test_temporal_chain_emits_exact_proof():
    assert paths.three(chain()) == [dict(
        source_id="s1", school="Advaita", subject="a", relation="PRECEDES", object="d",
        steps=["e1", "e2", "e3"], passages=["p-e1", "p-e2", "p-e3"])]


def test_causal_chain_is_causal_path_never_direct_cause():
    out = paths.three(chain("CAUSES"))
    assert out == [dict(source_id="s1", school="Advaita", subject="a", relation="CAUSAL_PATH", object="d",
                        steps=["e1", "e2", "e3"], passages=["p-e1", "p-e2", "p-e3"])]
    assert all(p["relation"] != "CAUSES" and len(p["steps"]) == 3 for p in out)


def test_input_order_does_not_matter_for_chaining_or_output():
    edges = chain()
    assert paths.three(list(reversed(edges))) == paths.three(edges)
    assert paths.three([edges[1], edges[2], edges[0]]) == paths.three(edges)


def test_two_edge_chains_and_single_edges_produce_nothing():
    assert paths.three(chain(names=("a", "b", "c"))) == []
    assert paths.three(chain(names=("a", "b"))) == []


def test_longer_chain_gives_every_three_edge_window():
    edges = chain(names=("a", "b", "c", "d", "e"))
    out = paths.three(edges)
    assert [p["steps"] for p in out] == [["e1", "e2", "e3"], ["e2", "e3", "e4"]]
    assert [(p["subject"], p["object"]) for p in out] == [("a", "d"), ("b", "e")]
    assert not any(len(p["steps"]) != 3 for p in out)


@pytest.mark.parametrize("status", ["rejected", "disputed", "unreviewed", "accepted", ""])
def test_any_unconfirmed_edge_breaks_the_path(status):
    for index in range(3):
        edges = chain()
        edges[index]["review_status"] = status
        assert paths.three(edges) == []


@pytest.mark.parametrize("school", ["", "   ", "\t"])
def test_blank_school_breaks_the_path(school):
    edges = chain()
    edges[1]["school"] = school
    assert paths.three(edges) == []
    assert paths.three(chain(school=school)) == []


def test_mixed_school_source_or_relation_breaks_the_path():
    for field, value in (("school", "Samkhya"), ("source_id", "s2")):
        for index in range(3):
            edges = chain()
            edges[index][field] = value
            assert paths.three(edges) == [], (field, index)
    for index in range(3):
        edges = chain()
        edges[index]["relation"] = "CAUSES"
        assert paths.three(edges) == []
    edges = chain()
    edges[1]["relation"] = "PART_OF"
    assert paths.three(edges) == []
    for relation in ("PART_OF", "DEPENDS_ON", "IS_DISTINCT_FROM"):
        assert paths.three(chain(relation)) == []


def test_independent_scopes_do_not_interfere():
    edges = chain() + chain("CAUSES", names=("a", "b", "c", "d"), prefix="c") + chain(
        names=("a", "b", "c", "d"), prefix="s", school="Samkhya") + chain(
        names=("a", "b", "c", "d"), prefix="t", source="s2")
    out = paths.three(edges)
    assert sorted(p["steps"] for p in out) == [["c1", "c2", "c3"], ["e1", "e2", "e3"], ["s1", "s2", "s3"],
                                                ["t1", "t2", "t3"]]


def test_four_distinct_entities_are_required():
    # cycle back to start
    assert paths.three([edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c"),
                        edge("e3", "c", "PRECEDES", "a")]) == []
    # revisit a middle node
    assert paths.three([edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c"),
                        edge("e3", "c", "PRECEDES", "b")]) == []
    # two-cycle loops
    assert paths.three([edge("e1", "a", "CAUSES", "b"), edge("e2", "b", "CAUSES", "a"),
                        edge("e3", "a", "CAUSES", "b", passage="p3")]) == []
    # self loops
    assert paths.three([edge("e1", "a", "CAUSES", "a"), edge("e2", "a", "CAUSES", "b"),
                        edge("e3", "b", "CAUSES", "c")]) == []


def test_cycle_does_not_hide_a_real_path():
    edges = chain() + [edge("x1", "d", "PRECEDES", "b")]
    assert steps(edges) == [["e1", "e2", "e3"]]
    four_cycle = chain() + [edge("x1", "d", "PRECEDES", "a")]
    assert steps(four_cycle) == [["e1", "e2", "e3"], ["e2", "e3", "x1"], ["e3", "x1", "e1"], ["x1", "e1", "e2"]]


def test_three_distinct_passages_are_required():
    edges = chain()
    edges[2]["passage_id"] = edges[0]["passage_id"]
    assert paths.three(edges) == []
    edges = chain()
    edges[1]["passage_id"] = edges[0]["passage_id"]
    assert paths.three(edges) == []
    edges = chain()
    for e in edges:
        e["passage_id"] = "same"
    assert paths.three(edges) == []


def test_reverse_direction_is_never_followed():
    edges = [edge("e1", "a", "PRECEDES", "b"), edge("e2", "c", "PRECEDES", "b"), edge("e3", "c", "PRECEDES", "d")]
    assert paths.three(edges) == []


def test_alternative_paths_are_all_kept_and_sorted_lexicographically():
    edges = [
        edge("e9", "m2", "CAUSES", "x"), edge("e1", "a", "CAUSES", "m1"), edge("e2", "m1", "CAUSES", "n"),
        edge("e3", "n", "CAUSES", "x"), edge("e4", "a", "CAUSES", "m2"), edge("e5", "m2", "CAUSES", "n"),
        edge("e10", "a", "CAUSES", "k"), edge("e11", "k", "CAUSES", "n"),
    ]
    out = paths.three(edges)
    got = [p["steps"] for p in out]
    assert got == sorted(got)
    assert got == [["e1", "e2", "e3"], ["e10", "e11", "e3"], ["e4", "e5", "e3"]]
    assert all((p["subject"], p["object"], p["relation"]) == ("a", "x", "CAUSAL_PATH") for p in out)


def test_ids_sort_as_strings_not_numbers():
    edges = [edge("e10", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c"), edge("e3", "c", "PRECEDES", "d"),
             edge("e1", "a", "PRECEDES", "b2"), edge("e4", "b2", "PRECEDES", "c"), edge("e5", "c", "PRECEDES", "d")]
    assert steps(edges) == [["e1", "e4", "e3"], ["e1", "e4", "e5"], ["e10", "e2", "e3"], ["e10", "e2", "e5"]]


def test_branching_at_every_level_enumerates_all_paths_once():
    edges = [edge("a1", "s", "PRECEDES", "m"), edge("a2", "s", "PRECEDES", "m"),
             edge("b1", "m", "PRECEDES", "n"), edge("c1", "n", "PRECEDES", "t"),
             edge("c2", "n", "PRECEDES", "u")]
    out = paths.three(edges)
    assert [p["steps"] for p in out] == [["a1", "b1", "c1"], ["a1", "b1", "c2"], ["a2", "b1", "c1"],
                                         ["a2", "b1", "c2"]]
    assert [p["object"] for p in out] == ["t", "u", "t", "u"]


def test_passage_ids_follow_step_order():
    edges = chain(names=("w", "x", "y", "z"))
    for e, p in zip(edges, ("p9", "p1", "p5")):
        e["passage_id"] = p
    assert paths.three(edges)[0]["passages"] == ["p9", "p1", "p5"]


def test_inputs_not_mutated_and_output_is_fresh():
    edges = chain()
    before = copy.deepcopy(edges)
    out = paths.three(edges)
    assert edges == before
    out[0]["steps"].append("x")
    out[0]["passages"].append("x")
    assert paths.three(edges)[0]["steps"] == ["e1", "e2", "e3"]
    assert paths.three(edges) == paths.three(copy.deepcopy(edges))
