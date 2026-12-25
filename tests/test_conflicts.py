"""Behavior tests for research_engine.conflicts.conflicts using literal proofs."""
import copy

from research_engine.conflicts import conflicts


def proof(subject, obj, premises, source="src", school="S1", rule=None):
    rule = rule or ("given" if len(premises) == 1 else "precedes-transitive-v1")
    return dict(source_id=source, school=school, subject="entity:" + subject, object="entity:" + obj,
                rule=rule, premises=list(premises))


def test_empty_and_unopposed_proofs_have_no_conflicts():
    assert conflicts([]) == []
    assert conflicts([proof("a", "b", ["c1"]), proof("b", "c", ["c2"]), proof("a", "c", ["c1", "c2"])]) == []


def test_reversed_pair_in_same_scope_is_a_potential_conflict():
    forward, reverse = proof("a", "b", ["c1"]), proof("b", "a", ["c2"])
    expected = [dict(forward=forward, reverse=reverse, status="potential conflict")]
    assert conflicts([forward, reverse]) == expected
    assert conflicts([reverse, forward]) == expected


def test_forward_is_the_proof_whose_subject_sorts_first():
    low, high = proof("alpha", "omega", ["c1"]), proof("omega", "alpha", ["c2"])
    (found,) = conflicts([high, low])
    assert found["forward"] == low and found["reverse"] == high


def test_transitive_proofs_conflict_too_and_each_pair_is_reported_once():
    a_c = proof("a", "c", ["c1", "c2"])
    c_a = proof("c", "a", ["c3"])
    assert conflicts([a_c, c_a]) == [dict(forward=a_c, reverse=c_a, status="potential conflict")]


def test_scopes_are_never_compared_across_schools_or_sources():
    assert conflicts([proof("a", "b", ["c1"], school="S1"), proof("b", "a", ["c2"], school="S2")]) == []
    assert conflicts([proof("a", "b", ["c1"], source="x"), proof("b", "a", ["c2"], source="y")]) == []


def test_unknown_school_is_skipped():
    assert conflicts([proof("a", "b", ["c1"], school=""), proof("b", "a", ["c2"], school="")]) == []


def test_results_follow_sorted_scope_and_endpoint_order():
    proofs = [
        proof("x", "y", ["c1"], source="b"), proof("y", "x", ["c2"], source="b"),
        proof("m", "n", ["c3"], source="a", school="S2"), proof("n", "m", ["c4"], source="a", school="S2"),
        proof("c", "d", ["c5"], source="a", school="S1"), proof("d", "c", ["c6"], source="a", school="S1"),
        proof("a", "b", ["c7"], source="a", school="S1"), proof("b", "a", ["c8"], source="a", school="S1"),
    ]
    found = conflicts(proofs)
    assert [(c["forward"]["source_id"], c["forward"]["school"], c["forward"]["subject"]) for c in found] == [
        ("a", "S1", "entity:a"), ("a", "S1", "entity:c"), ("a", "S2", "entity:m"), ("b", "S1", "entity:x")]
    assert all(c["status"] == "potential conflict" and set(c) == {"forward", "reverse", "status"} for c in found)


def test_inputs_are_not_mutated_and_proofs_are_returned_intact():
    proofs = [proof("a", "b", ["c1"]), proof("b", "a", ["c2"])]
    before = copy.deepcopy(proofs)
    found = conflicts(proofs)
    assert proofs == before
    assert found[0]["forward"] == before[0] and found[0]["reverse"] == before[1]
