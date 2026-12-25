"""Behavior tests for research_engine.proofs.derive using literal claim edges."""
import copy
import itertools

from research_engine.proofs import derive


def claim(cid, subject, obj, source="src", school="S1", **over):
    base = dict(id=cid, subject="entity:" + subject, object="entity:" + obj, relation="PRECEDES",
                source_id=source, school=school, work="Rigveda", passage_id="p:" + cid,
                record={"id": cid}, studies=["study"])
    base.update(over)
    return base


def proof(subject, obj, premises, rule=None, source="src", school="S1"):
    rule = rule or ("given" if len(premises) == 1 else "precedes-transitive-v1")
    return dict(source_id=source, school=school, subject="entity:" + subject, object="entity:" + obj,
                rule=rule, premises=list(premises))


def pairs(result):
    return [(p["subject"][7:], p["object"][7:]) for p in result]


def test_empty_input_gives_empty_list():
    assert derive([]) == []


def test_single_edge_is_given():
    assert derive([claim("c1", "a", "b")]) == [proof("a", "b", ["c1"], "given")]


def test_chain_derives_every_forward_pair_in_sorted_order():
    claims = [claim("c1", "a", "b"), claim("c2", "b", "c"), claim("c3", "c", "d")]
    assert derive(claims) == [
        proof("a", "b", ["c1"]), proof("a", "c", ["c1", "c2"]), proof("a", "d", ["c1", "c2", "c3"]),
        proof("b", "c", ["c2"]), proof("b", "d", ["c2", "c3"]), proof("c", "d", ["c3"]),
    ]


def test_premises_follow_path_order_not_claim_id_order():
    claims = [claim("z9", "a", "b"), claim("a1", "b", "c")]
    result = derive(claims)
    assert proof("a", "c", ["z9", "a1"]) in result
    assert next(p for p in result if p["object"] == "entity:c" and p["subject"] == "entity:a")["rule"] == \
        "precedes-transitive-v1"


def test_shortest_path_wins_over_longer_alternatives():
    claims = [claim("c1", "a", "b"), claim("c2", "b", "c"), claim("c3", "c", "d"), claim("c9", "a", "d")]
    result = derive(claims)
    assert proof("a", "d", ["c9"], "given") in result
    assert not [p for p in result if pairs([p]) == [("a", "d")] and len(p["premises"]) > 1]


def test_equal_length_paths_break_ties_by_smallest_premise_tuple():
    claims = [claim("c1", "a", "b"), claim("c4", "b", "d"), claim("c2", "a", "c"), claim("c3", "c", "d")]
    assert proof("a", "d", ["c1", "c4"]) in derive(claims)
    # The winner is the lexicographically smallest tuple, not the smallest last or first-found by node name.
    claims = [claim("c2", "a", "b"), claim("c1", "b", "d"), claim("c3", "a", "c"), claim("c0", "c", "d")]
    assert proof("a", "d", ["c2", "c1"]) in derive(claims)
    claims = [claim("m1", "a", "x"), claim("z1", "x", "t"), claim("m1b", "a", "y"), claim("a1", "y", "t")]
    assert proof("a", "t", ["m1", "z1"]) in derive(claims)


def test_parallel_claims_use_the_smallest_claim_id():
    claims = [claim("z", "a", "b", work="Other"), claim("y", "a", "b")]
    assert derive(claims) == [proof("a", "b", ["y"])]
    claims += [claim("k", "b", "c")]
    assert proof("a", "c", ["y", "k"]) in derive(claims)


def test_derivation_is_independent_of_input_order():
    claims = [claim("c1", "a", "b"), claim("c2", "b", "c"), claim("c3", "a", "c2"), claim("c4", "c2", "c"),
              claim("c5", "c", "a")]
    expected = derive(claims)
    for order in itertools.permutations(claims):
        assert derive(list(order)) == expected


def test_cycles_terminate_and_never_loop_back_to_start():
    result = derive([claim("c1", "a", "b"), claim("c2", "b", "a")])
    assert result == [proof("a", "b", ["c1"]), proof("b", "a", ["c2"])]
    ring = derive([claim("c1", "a", "b"), claim("c2", "b", "c"), claim("c3", "c", "a")])
    assert pairs(ring) == [("a", "b"), ("a", "c"), ("b", "a"), ("b", "c"), ("c", "a"), ("c", "b")]
    assert proof("a", "c", ["c1", "c2"]) in ring and proof("c", "b", ["c3", "c1"]) in ring
    assert all(p["subject"] != p["object"] for p in ring)
    assert all(len(set(p["premises"])) == len(p["premises"]) for p in ring)


def test_self_loop_claims_produce_no_proof():
    assert derive([claim("c1", "a", "a")]) == []
    assert derive([claim("c1", "a", "a"), claim("c2", "a", "b")]) == [proof("a", "b", ["c2"])]


def test_opposite_directions_are_both_retained():
    claims = [claim("c1", "a", "b"), claim("c2", "b", "a"), claim("c3", "b", "c"), claim("c4", "c", "b")]
    result = derive(claims)
    assert proof("a", "b", ["c1"]) in result and proof("b", "a", ["c2"]) in result
    assert proof("a", "c", ["c1", "c3"]) in result and proof("c", "a", ["c4", "c2"]) in result


def test_scopes_never_chain_across_sources_or_schools():
    assert derive([claim("c1", "a", "b", school="S1"), claim("c2", "b", "c", school="S2")]) == [
        proof("a", "b", ["c1"], school="S1"), proof("b", "c", ["c2"], school="S2")]
    assert derive([claim("c1", "a", "b", source="x"), claim("c2", "b", "c", source="y")]) == [
        proof("a", "b", ["c1"], source="x"), proof("b", "c", ["c2"], source="y")]


def test_claims_with_unknown_school_are_not_proved():
    assert derive([claim("c1", "a", "b", school=""), claim("c2", "b", "c", school="")]) == []
    result = derive([claim("c1", "a", "b", school=""), claim("c2", "b", "c"), claim("c3", "x", "y")])
    assert result == [proof("b", "c", ["c2"]), proof("x", "y", ["c3"])]


def test_output_sorted_by_scope_then_endpoints():
    claims = [claim("c1", "y", "z", source="b", school="S1"), claim("c2", "m", "n", source="a", school="S2"),
              claim("c3", "q", "r", source="a", school="S1"), claim("c4", "b", "c", source="a", school="S2")]
    result = derive(claims)
    keys = [(p["source_id"], p["school"], p["subject"], p["object"]) for p in result]
    assert keys == sorted(keys)
    assert [(p["source_id"], p["school"]) for p in result] == [("a", "S1"), ("a", "S2"), ("a", "S2"), ("b", "S1")]


def test_inputs_not_mutated_and_proofs_have_exact_keys():
    claims = [claim("c1", "a", "b"), claim("c2", "b", "c")]
    before = copy.deepcopy(claims)
    result = derive(claims)
    assert claims == before
    assert all(set(p) == {"source_id", "school", "subject", "object", "rule", "premises"} for p in result)
    assert all(isinstance(p["premises"], list) for p in result)
    result[0]["premises"].append("junk")
    assert derive(claims)[0]["premises"] == ["c1"]


def test_unrelated_components_do_not_join_and_no_causal_rule_appears():
    result = derive([claim("c1", "a", "b"), claim("c2", "x", "y")])
    assert pairs(result) == [("a", "b"), ("x", "y")]
    assert {p["rule"] for p in derive([claim("c1", "a", "b"), claim("c2", "b", "c")])} == \
        {"given", "precedes-transitive-v1"}
