"""Unit tests for research_engine.traces.trace with literal edges and adjudicated records."""
import copy

import pytest

from research_engine import traces

VOTE_1 = dict(id="r1", quote="Dawn is earlier than noon.", reviewer="Amy", school="Advaita", decision="confirm")
VOTE_2 = dict(id="r2", quote="Noon is earlier than dusk.", reviewer="Amy", school="Advaita", decision="confirm",
              correction=dict(subject="Noon", relation="PRECEDES", object="dusk"))


def make_record(rid, eid, subject, obj, quote, reference, speaker, votes, status="confirmed", effective_id=None):
    effective = None if status != "confirmed" else dict(
        id=effective_id or eid, subject=subject, relation="PRECEDES", object=obj)
    return dict(id=rid, quote=quote, reference=reference, speaker=speaker, reviews=list(votes),
                review_status=status, effective=effective, school="Advaita", decision="accept",
                subject=subject, object=obj, relation="PRECEDES", passage_id="p:" + rid)


def make_edge(eid, rid, passage, subject, obj, status="confirmed", relation="PRECEDES"):
    return dict(id=eid, original_id=rid, source_id="src", passage_id=passage, relation=relation,
                review_status=status, school="Advaita", subject=subject, object=obj)


RECORDS = [
    make_record("r1", "e1", "Dawn", "Noon", "Noon is later than dawn.", "1.1", None, [VOTE_1]),
    make_record("r2", "e2", "Noon", "Dusk", "Dusk is later than noon.", "1.2", "Arjuna", [VOTE_2],
                effective_id="e2"),
    make_record("r3", "e3", "Ash", "Smoke", "Smoke is later than ash.", "1.3", None, [], status="unreviewed"),
]
EDGES = [
    make_edge("e2", "r2", "p2", "entity:noon", "entity:dusk"),
    make_edge("e1", "r1", "p1", "entity:dawn", "entity:noon"),
    make_edge("e3", "r3", "p3", "entity:ash", "entity:smoke", status="unreviewed"),
]


def evidence(record):
    return dict(original_id=record["id"], quote=record["quote"], reference=record["reference"],
                speaker=record["speaker"], reviews=record["reviews"], effective=record["effective"])


def test_every_derived_proof_gains_ordered_evidence_and_nothing_else_changes():
    result = traces.trace(EDGES, RECORDS)
    base = dict(source_id="src", school="Advaita", relation="PRECEDES")
    assert result == [
        dict(base, subject="entity:dawn", object="entity:noon", steps=["e1"], passages=["p1"],
             evidence=[evidence(RECORDS[0])]),
        dict(base, subject="entity:dawn", object="entity:dusk", steps=["e1", "e2"], passages=["p1", "p2"],
             evidence=[evidence(RECORDS[0]), evidence(RECORDS[1])]),
        dict(base, subject="entity:noon", object="entity:dusk", steps=["e2"], passages=["p2"],
             evidence=[evidence(RECORDS[1])]),
    ]
    assert result[1]["evidence"][1]["speaker"] == "Arjuna"
    assert result[1]["evidence"][1]["reviews"][0]["correction"]["object"] == "dusk"
    assert all(set(item) == {"original_id", "quote", "reference", "speaker", "reviews", "effective"}
               for proof in result for item in proof["evidence"])


def test_evidence_is_looked_up_through_original_id_when_edge_and_record_ids_differ():
    edges = [make_edge("new-id", "orig", "p1", "entity:smoke", "entity:fire", relation="CAUSES")]
    record = make_record("orig", "new-id", "smoke", "Fire", "Fire causes smoke.", "9.9", None, [VOTE_1])
    record["effective"]["relation"] = "CAUSES"
    [proof] = traces.trace(edges, [record])
    assert proof["steps"] == ["new-id"]
    assert proof["evidence"] == [evidence(record)] and proof["evidence"][0]["original_id"] == "orig"


def test_evidence_is_deeply_copied():
    records, edges = copy.deepcopy(RECORDS), copy.deepcopy(EDGES)
    result = traces.trace(edges, records)
    result[0]["evidence"][0]["reviews"][0]["reviewer"] = "changed"
    result[1]["evidence"][1]["reviews"][0]["correction"]["object"] = "changed"
    result[0]["evidence"][0]["effective"]["subject"] = "changed"
    assert (records, edges) == (RECORDS, EDGES)
    again = traces.trace(edges, records)
    assert again[0]["evidence"][0]["reviews"][0]["reviewer"] == "Amy"
    assert again[1]["evidence"][1]["reviews"][0] is not records[1]["reviews"][0]


def test_order_matches_derive_and_is_independent_of_input_order():
    forward = traces.trace(EDGES, RECORDS)
    assert traces.trace(list(reversed(EDGES)), list(reversed(RECORDS))) == forward
    assert [p["steps"] for p in forward] == [["e1"], ["e1", "e2"], ["e2"]]


def test_empty_edges_or_no_confirmed_edges_give_empty_result():
    assert traces.trace([], []) == []
    assert traces.trace([], RECORDS) == []
    assert traces.trace([EDGES[2]], []) == []                       # unconfirmed edges need no record


def test_unused_records_are_ignored():
    assert len(traces.trace(EDGES[:1], RECORDS)) == 1


def test_missing_record_is_an_error():
    with pytest.raises(ValueError):
        traces.trace(EDGES, RECORDS[:1])
    with pytest.raises(ValueError):
        traces.trace([make_edge("e1", "gone", "p1", "entity:dawn", "entity:noon")], RECORDS)


def test_effective_id_must_match_the_step_edge():
    records = copy.deepcopy(RECORDS)
    records[0]["effective"]["id"] = "other"
    with pytest.raises(ValueError):
        traces.trace(EDGES, records)
    records = copy.deepcopy(RECORDS)
    records[0]["effective"] = None
    with pytest.raises(ValueError):
        traces.trace(EDGES, records)


@pytest.mark.parametrize("status", ["unreviewed", "disputed", "rejected"])
def test_record_must_be_confirmed(status):
    records = copy.deepcopy(RECORDS)
    records[1]["review_status"] = status
    with pytest.raises(ValueError):
        traces.trace(EDGES, records)


def test_derive_errors_are_preserved():
    with pytest.raises(ValueError):
        traces.trace([make_edge("e1", "r1", "p1", "entity:a", "entity:b", relation="LIKES")], RECORDS)
    with pytest.raises(ValueError):
        traces.trace([EDGES[1], dict(EDGES[1], subject="entity:other")], RECORDS)
