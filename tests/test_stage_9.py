"""T9: hypotheses.assess accepts DEPENDS_ON, IS_DISTINCT_FROM and CAUSAL_PATH."""
import ast
import copy
from pathlib import Path

import pytest

from research_engine import hypotheses

NEW = ("DEPENDS_ON", "IS_DISTINCT_FROM", "CAUSAL_PATH")


def proof(subject, relation, obj, steps, source="s1", school="Advaita"):
    return dict(source_id=source, school=school, subject=subject, relation=relation, object=obj,
                steps=steps, passages=["p-" + s for s in steps])


def ask(proofs, relation, subject="a", obj="b", source="s1", school="Advaita"):
    return hypotheses.assess(proofs, source, school, subject, relation, obj)


def test_module_still_has_no_imports():
    tree = ast.parse(Path(hypotheses.__file__).read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


@pytest.mark.parametrize("relation", NEW)
def test_no_proofs_are_unresolved(relation):
    assert ask([], relation) == {"support": [], "alternatives": [], "status": "unresolved"}


@pytest.mark.parametrize("relation", NEW)
def test_support_is_supported_in_input_order(relation):
    proofs = [proof("a", relation, "b", ["e2"]), proof("x", relation, "y", ["e9"]), proof("a", relation, "b", ["e1"])]
    result = ask(proofs, relation)
    assert result["status"] == "supported"
    assert result["support"] == [proofs[0], proofs[2]] and result["alternatives"] == []


@pytest.mark.parametrize("relation", NEW)
def test_reverse_only_is_unresolved_not_counterevidence(relation):
    reverse = proof("b", relation, "a", ["e1"])
    result = ask([reverse], relation)
    assert result == {"support": [], "alternatives": [reverse], "status": "unresolved"}


@pytest.mark.parametrize("relation", NEW)
def test_support_with_reverse_is_still_supported_not_contested(relation):
    forward, reverse = proof("a", relation, "b", ["e1"]), proof("b", relation, "a", ["e2"])
    result = ask([forward, reverse], relation)
    assert result["status"] == "supported"
    assert result["support"] == [forward] and result["alternatives"] == [reverse]


@pytest.mark.parametrize("relation", NEW)
def test_selectors_must_match_source_school_and_relation(relation):
    proofs = [proof("a", relation, "b", ["e1"], source="s2"), proof("a", relation, "b", ["e2"], school="Samkhya"),
              proof("a", "CAUSES", "b", ["e3"]), proof("a", relation, "c", ["e4"])]
    assert ask(proofs, relation) == {"support": [], "alternatives": [], "status": "unresolved"}


def test_legacy_temporal_semantics_unchanged():
    f, r = proof("a", "PRECEDES", "b", ["e1"]), proof("b", "PRECEDES", "a", ["e2"])
    assert ask([f, r], "PRECEDES")["status"] == "contested"
    assert ask([r], "PRECEDES")["status"] == "counterevidence"
    assert ask([f], "PRECEDES")["status"] == "supported"
    assert ask([], "CAUSES")["status"] == "unresolved"
    assert ask([proof("a", "CAUSE_THEN_ORDER", "b", ["e1", "e2"])], "CAUSE_THEN_ORDER")["status"] == "supported"


@pytest.mark.parametrize("relation", ["CAUSAL", "causal_path", "DEPENDS", "IS_DISTINCT", "", "  ", None, 5,
                                      "FOLLOWS"])
def test_invalid_relations_raise(relation):
    with pytest.raises(ValueError):
        ask([], relation)


@pytest.mark.parametrize("relation", NEW)
@pytest.mark.parametrize("field", ["source_id", "school", "subject", "object"])
@pytest.mark.parametrize("bad", ["", "  ", None, 3])
def test_invalid_selectors_raise(relation, field, bad):
    args = dict(source_id="s1", school="Advaita", subject="a", object="b")
    args[field] = bad
    with pytest.raises(ValueError):
        hypotheses.assess([], args["source_id"], args["school"], args["subject"], relation, args["object"])


@pytest.mark.parametrize("relation", NEW)
def test_same_subject_and_object_raise(relation):
    with pytest.raises(ValueError):
        ask([], relation, subject="a", obj="a")


def test_proofs_are_not_mutated():
    proofs = [proof("a", "CAUSAL_PATH", "b", ["e1", "e2", "e3"]), proof("b", "CAUSAL_PATH", "a", ["e4"])]
    before = copy.deepcopy(proofs)
    ask(proofs, "CAUSAL_PATH")
    assert proofs == before
