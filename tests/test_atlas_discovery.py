"""Tests for research_engine.discovery using literal proofs."""
import ast
import copy
from pathlib import Path

import pytest

from research_engine import discovery


def proof(subject, relation, obj, passages, source="s1", school="Advaita"):
    return dict(source_id=source, school=school, subject=subject, relation=relation, object=obj,
                steps=["e" + p for p in passages], passages=list(passages))


def test_module_has_no_imports():
    tree = ast.parse(Path(discovery.__file__).read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


def test_empty_and_zero_limit():
    assert discovery.questions([]) == []
    assert discovery.questions([proof("a", "PRECEDES", "b", ["p1"])], limit=0) == []


def test_question_format_and_fields():
    out = discovery.questions([proof("a", "CAUSES", "b", ["p2", "p1"], source="s9", school="Samkhya")])
    assert out == [dict(source_id="s9", school="Samkhya", subject="a", relation="CAUSES", object="b",
                        passages=["p1", "p2"],
                        question="What evidence challenges a CAUSES b in s9 (Samkhya)?")]


def test_groups_merge_distinct_passages_sorted():
    proofs = [proof("a", "PRECEDES", "b", ["p3", "p1"]), proof("a", "PRECEDES", "b", ["p1", "p2"])]
    out = discovery.questions(proofs)
    assert len(out) == 1 and out[0]["passages"] == ["p1", "p2", "p3"]


def test_groups_distinguish_all_five_fields():
    base = ("a", "PRECEDES", "b", ["p1"])
    proofs = [proof(*base), proof("a2", *base[1:]), proof("a", "CAUSES", "b", ["p1"]),
              proof(*base, source="s2"), proof(*base, school="Samkhya"), proof("a", "PRECEDES", "b2", ["p1"])]
    assert len(discovery.questions(proofs)) == 6


def test_sorting_multi_relation_then_count_then_tuple():
    proofs = [
        proof("a", "PRECEDES", "b", ["p1", "p2", "p3"]),           # 3 passages, plain
        proof("c", "CAUSES", "d", ["p1"]),                          # 1 passage, plain
        proof("e", "PART_OF_CAUSE", "f", ["p1"]),                   # multi, 1
        proof("g", "CAUSE_THEN_ORDER", "h", ["p1", "p2"]),          # multi, 2
        proof("b", "PRECEDES", "c", ["p4", "p5"]),                  # 2 passages
        proof("a", "PART_OF", "z", ["p1"]),                         # 1 passage, tuple before CAUSES
    ]
    out = discovery.questions(proofs, limit=10)
    assert [(q["subject"], q["relation"]) for q in out] == [
        ("g", "CAUSE_THEN_ORDER"), ("e", "PART_OF_CAUSE"),
        ("a", "PRECEDES"), ("b", "PRECEDES"),
        ("a", "PART_OF"), ("c", "CAUSES")]


def test_tie_break_uses_whole_tuple_ascending():
    proofs = [proof("a", "PRECEDES", "b", ["p1"], source="s2"), proof("a", "PRECEDES", "b", ["p1"], source="s1"),
              proof("a", "PRECEDES", "b", ["p1"], source="s1", school="Aa")]
    out = discovery.questions(proofs)
    assert [(q["source_id"], q["school"]) for q in out] == [("s1", "Aa"), ("s1", "Advaita"), ("s2", "Advaita")]


def test_limit_truncates_after_sorting():
    proofs = [proof("c", "PRECEDES", "d", ["p1"]), proof("a", "PRECEDES", "b", ["p1"]),
              proof("e", "PRECEDES", "f", ["p1"])]
    assert [q["subject"] for q in discovery.questions(proofs, limit=2)] == ["a", "c"]
    assert len(discovery.questions(proofs, limit=99)) == 3


def test_default_limit_is_ten():
    proofs = [proof("n%02d" % i, "PRECEDES", "x", ["p1"]) for i in range(15)]
    out = discovery.questions(proofs)
    assert len(out) == 10 and out[0]["subject"] == "n00"


@pytest.mark.parametrize("limit", [-1, 1.0, 2.5, "3", None, True, False, [1], (1,)])
def test_invalid_limit_raises(limit):
    with pytest.raises(ValueError):
        discovery.questions([], limit=limit)


def test_invalid_limit_raises_even_with_proofs():
    with pytest.raises(ValueError):
        discovery.questions([proof("a", "PRECEDES", "b", ["p1"])], -5)


def test_does_not_mutate_inputs_and_output_is_fresh():
    proofs = [proof("a", "PRECEDES", "b", ["p2", "p1"])]
    snapshot = copy.deepcopy(proofs)
    out = discovery.questions(proofs)
    out[0]["passages"].append("zz")
    assert proofs == snapshot
