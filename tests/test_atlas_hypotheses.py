"""Tests for research_engine.hypotheses using literal proofs."""
import ast
import copy
from pathlib import Path

import pytest

from research_engine import hypotheses


def proof(subject, relation, obj, steps, source="s1", school="Advaita"):
    return dict(source_id=source, school=school, subject=subject, relation=relation, object=obj,
                steps=steps, passages=["p-" + s for s in steps])


def ask(proofs, relation="PRECEDES", subject="a", obj="b", source="s1", school="Advaita"):
    return hypotheses.assess(proofs, source, school, subject, relation, obj)


def test_module_has_no_imports():
    tree = ast.parse(Path(hypotheses.__file__).read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


def test_empty_proofs_are_unresolved():
    assert ask([]) == {"support": [], "alternatives": [], "status": "unresolved"}


def test_support_only_is_supported_in_input_order():
    proofs = [proof("a", "PRECEDES", "b", ["e2"]), proof("x", "PRECEDES", "y", ["e9"]),
              proof("a", "PRECEDES", "b", ["e1", "e3"])]
    out = ask(proofs)
    assert out == {"support": [proofs[0], proofs[2]], "alternatives": [], "status": "supported"}


def test_precedes_reverse_only_is_counterevidence():
    rev = [proof("b", "PRECEDES", "a", ["e1"]), proof("b", "PRECEDES", "a", ["e0"])]
    out = ask(rev)
    assert out["status"] == "counterevidence" and out["support"] == []
    assert out["alternatives"] == rev


def test_precedes_both_directions_is_contested():
    proofs = [proof("b", "PRECEDES", "a", ["e1"]), proof("a", "PRECEDES", "b", ["e2"])]
    out = ask(proofs)
    assert out["status"] == "contested"
    assert out["support"] == [proofs[1]] and out["alternatives"] == [proofs[0]]


@pytest.mark.parametrize("relation", ["CAUSES", "PART_OF", "CAUSE_THEN_ORDER", "PART_OF_CAUSE"])
def test_non_temporal_reverse_paths_are_leads_only(relation):
    reverse = proof("b", relation, "a", ["e1"])
    forward = proof("a", relation, "b", ["e2"])
    assert ask([reverse], relation) == {"support": [], "alternatives": [reverse], "status": "unresolved"}
    assert ask([reverse, forward], relation) == {"support": [forward], "alternatives": [reverse],
                                                 "status": "supported"}
    assert ask([forward], relation)["status"] == "supported"


def test_filters_exact_source_school_and_relation():
    proofs = [proof("a", "PRECEDES", "b", ["e1"], source="s2"),
              proof("a", "PRECEDES", "b", ["e2"], school="Samkhya"),
              proof("a", "CAUSES", "b", ["e3"]),
              proof("b", "PRECEDES", "a", ["e4"], source="s2"),
              proof("b", "CAUSES", "a", ["e5"])]
    assert ask(proofs) == {"support": [], "alternatives": [], "status": "unresolved"}


def test_relation_is_not_mixed_between_causal_kinds():
    proofs = [proof("a", "CAUSE_THEN_ORDER", "b", ["e1", "e2"])]
    assert ask(proofs, "CAUSES")["status"] == "unresolved"
    assert ask(proofs, "CAUSE_THEN_ORDER")["status"] == "supported"


def test_does_not_mutate_inputs():
    proofs = [proof("a", "PRECEDES", "b", ["e1"]), proof("b", "PRECEDES", "a", ["e2"])]
    snapshot = copy.deepcopy(proofs)
    ask(proofs)
    assert proofs == snapshot


@pytest.mark.parametrize("override", [
    dict(source_id=""), dict(source_id="  "), dict(source_id=None), dict(source_id=3),
    dict(school=""), dict(school=" "), dict(school=None),
    dict(subject=""), dict(subject="\t"), dict(subject=None), dict(subject=1),
    dict(obj=""), dict(obj=" "), dict(obj=None), dict(obj=["b"]),
    dict(subject="a", obj="a"),
    dict(relation="FOLLOWS"), dict(relation=""), dict(relation="precedes"), dict(relation=None),
])
def test_invalid_selectors_raise(override):
    args = dict(source_id="s1", school="Advaita", subject="a", relation="PRECEDES", obj="b")
    args.update(override)
    with pytest.raises(ValueError):
        hypotheses.assess([], args["source_id"], args["school"], args["subject"],
                          args["relation"], args["obj"])
