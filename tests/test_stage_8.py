"""T8: inference.derive handles DEPENDS_ON and IS_DISTINCT_FROM as direct-only relations."""
import ast
import copy
from pathlib import Path

import pytest

from research_engine import inference

NEW = ("DEPENDS_ON", "IS_DISTINCT_FROM")
OLD = ("PRECEDES", "CAUSES", "PART_OF")


def edge(eid, subject, relation, obj, passage=None, source="s1", school="Advaita", status="confirmed"):
    return dict(id=eid, source_id=source, passage_id=passage or "p-" + eid, school=school,
                review_status=status, subject=subject, relation=relation, object=obj)


def proof(subject, relation, obj, eid, source="s1", school="Advaita", passage=None):
    return dict(source_id=source, school=school, subject=subject, relation=relation, object=obj,
                steps=[eid], passages=[passage or "p-" + eid])


def test_module_still_has_no_imports():
    tree = ast.parse(Path(inference.__file__).read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


def test_relations_set_is_exactly_the_five():
    assert inference._RELATIONS == {"PRECEDES", "CAUSES", "PART_OF", "DEPENDS_ON", "IS_DISTINCT_FROM"}
    assert inference._COMPOSITIONS == {
        ("PRECEDES", "PRECEDES"): "PRECEDES", ("CAUSES", "PRECEDES"): "CAUSE_THEN_ORDER",
        ("PART_OF", "CAUSES"): "PART_OF_CAUSE"}


@pytest.mark.parametrize("relation", NEW)
def test_direct_confirmed_school_scoped_proof(relation):
    assert inference.derive([edge("e1", "a", relation, "b")]) == [proof("a", relation, "b", "e1")]


@pytest.mark.parametrize("relation", NEW)
@pytest.mark.parametrize("status", ["rejected", "disputed", "unreviewed", "accepted", ""])
def test_unconfirmed_new_edges_are_ignored(relation, status):
    assert inference.derive([edge("e1", "a", relation, "b", status=status)]) == []


@pytest.mark.parametrize("relation", NEW)
@pytest.mark.parametrize("school", ["", "  ", "\t"])
def test_new_edges_without_school_are_ignored(relation, school):
    assert inference.derive([edge("e1", "a", relation, "b", school=school)]) == []


@pytest.mark.parametrize("first,second", [(f, s) for f in NEW + OLD for s in NEW + OLD if f in NEW or s in NEW])
def test_new_relations_never_join(first, second):
    out = inference.derive([edge("e1", "a", first, "b"), edge("e2", "b", second, "c")])
    assert [p["steps"] for p in out] == [["e1"], ["e2"]]
    assert {p["relation"] for p in out} == {first, second}


def test_new_relations_do_not_disturb_existing_joins():
    edges = [edge("e1", "a", "PRECEDES", "b"), edge("e2", "b", "PRECEDES", "c"),
             edge("e3", "c", "DEPENDS_ON", "d"), edge("e4", "x", "IS_DISTINCT_FROM", "y")]
    out = inference.derive(edges)
    assert [p["steps"] for p in out] == [["e1"], ["e1", "e2"], ["e2"], ["e3"], ["e4"]]
    assert out[1]["relation"] == "PRECEDES"


def test_new_edges_sorted_by_steps_and_deduplicated():
    e1, e2 = edge("e2", "a", "DEPENDS_ON", "b"), edge("e1", "c", "IS_DISTINCT_FROM", "d")
    out = inference.derive([e1, e2, copy.deepcopy(e1)])
    assert [p["steps"] for p in out] == [["e1"], ["e2"]]


def test_conflicting_new_edge_bodies_raise():
    with pytest.raises(ValueError):
        inference.derive([edge("e1", "a", "DEPENDS_ON", "b"), edge("e1", "a", "DEPENDS_ON", "c")])


@pytest.mark.parametrize("relation", ["CAUSAL_PATH", "CAUSE_THEN_ORDER", "PART_OF_CAUSE", "depends_on",
                                      "DEPENDS", "IS_DISTINCT", "", "FOLLOWS"])
def test_unknown_relations_raise(relation):
    with pytest.raises(ValueError):
        inference.derive([edge("e1", "a", relation, "b")])


def test_empty_gives_empty_list_and_inputs_are_not_mutated():
    assert inference.derive([]) == []
    edges = [edge("e1", "a", "DEPENDS_ON", "b"), edge("e2", "b", "IS_DISTINCT_FROM", "c")]
    before = copy.deepcopy(edges)
    out = inference.derive(edges)
    assert edges == before
    out[0]["steps"].append("x")
    assert inference.derive(edges)[0]["steps"] == ["e1"]
