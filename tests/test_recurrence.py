"""Behavior tests for research_engine.recurrence.patterns using literal snapshots."""
import copy

from research_engine.recurrence import patterns


def claim(cid, subject, obj, work, passage_id):
    return dict(id=cid, subject="entity:" + subject, object="entity:" + obj, relation="PRECEDES",
                source_id="src", school="S1", work=work, passage_id=passage_id, record={"id": cid},
                studies=["study"])


def mention(concept, work, passage_id):
    return dict(concept=concept, work=work, passage_id=passage_id)


def snap(claims=(), mentions=(), history=()):
    return dict(claims=list(claims), history=list(history), mentions=list(mentions), passages={})


def test_empty_and_single_work_snapshots_have_no_patterns():
    assert patterns(snap()) == []
    assert patterns(snap(mentions=[mention("concept:creation", "Rigveda", "r:1"),
                                    mention("concept:creation", "Rigveda", "r:2")],
                         claims=[claim("c1", "a", "b", "Rigveda", "r:1"),
                                 claim("c2", "a", "b", "Rigveda", "r:2")])) == []


def test_concept_recurring_in_two_works_is_reported_with_sorted_unique_values():
    mentions = [mention("concept:creation", "Zed Veda", "a:9"), mention("concept:creation", "Alpha Veda", "z:1"),
                mention("concept:creation", "Alpha Veda", "z:1"), mention("concept:creation", "Alpha Veda", "m:5")]
    assert patterns(snap(mentions=mentions)) == [
        dict(key=["concept", "concept:creation"], works=["Alpha Veda", "Zed Veda"], passages=["a:9", "m:5", "z:1"])]


def test_relation_recurrence_keeps_direction():
    claims = [claim("c1", "a", "b", "W1", "p:1"), claim("c2", "a", "b", "W2", "p:2"),
              claim("c3", "b", "a", "W3", "p:3")]
    assert patterns(snap(claims=claims)) == [
        dict(key=["relation", "entity:a", "PRECEDES", "entity:b"], works=["W1", "W2"], passages=["p:1", "p:2"])]
    reversed_only = [claim("c1", "a", "b", "W1", "p:1"), claim("c2", "b", "a", "W2", "p:2")]
    assert patterns(snap(claims=reversed_only)) == []


def test_keys_are_sorted_and_mixed_kinds_coexist():
    mentions = [mention("concept:time", "W1", "p:1"), mention("concept:time", "W2", "p:2"),
                mention("concept:creation", "W1", "p:1"), mention("concept:creation", "W3", "p:3")]
    claims = [claim("c1", "b", "c", "W1", "p:1"), claim("c2", "b", "c", "W2", "p:2"),
              claim("c3", "a", "b", "W1", "p:1"), claim("c4", "a", "b", "W2", "p:2")]
    found = patterns(snap(claims=claims, mentions=mentions))
    assert [item["key"] for item in found] == [
        ["concept", "concept:creation"], ["concept", "concept:time"],
        ["relation", "entity:a", "PRECEDES", "entity:b"], ["relation", "entity:b", "PRECEDES", "entity:c"]]
    assert all(set(item) == {"key", "works", "passages"} and isinstance(item["key"], list) for item in found)


def test_history_and_unconfirmed_versions_are_ignored():
    history = [claim("c1", "a", "b", "W1", "p:1"), claim("c9", "a", "b", "W2", "p:2")]
    assert patterns(snap(claims=[claim("c1", "a", "b", "W1", "p:1")], history=history)) == []


def test_same_work_twice_is_not_recurrence_but_third_work_makes_it_one():
    mentions = [mention("concept:x", "W1", "p:1"), mention("concept:x", "W1", "p:2")]
    assert patterns(snap(mentions=mentions)) == []
    found = patterns(snap(mentions=mentions + [mention("concept:x", "W2", "p:3")]))
    assert found[0]["works"] == ["W1", "W2"] and found[0]["passages"] == ["p:1", "p:2", "p:3"]


def test_same_passage_from_two_claims_is_one_passage():
    claims = [claim("c1", "a", "b", "W1", "p:1"), claim("c2", "a", "b", "W1", "p:1"),
              claim("c3", "a", "b", "W2", "p:2")]
    assert patterns(snap(claims=claims))[0]["passages"] == ["p:1", "p:2"]


def test_input_is_not_mutated():
    snapshot = snap(claims=[claim("c1", "a", "b", "W1", "p:1"), claim("c2", "a", "b", "W2", "p:2")],
                    mentions=[mention("concept:x", "W1", "p:1"), mention("concept:x", "W2", "p:2")])
    before = copy.deepcopy(snapshot)
    first = patterns(snapshot)
    assert snapshot == before and patterns(snapshot) == first
