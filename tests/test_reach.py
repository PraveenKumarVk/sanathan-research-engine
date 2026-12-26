"""Unit tests for research_engine.reach.measure with literal passages and adjudicated records."""
import copy

import pytest

from research_engine import reach

BLANK = dict(eligible=0, matched=0, accepted=0, reviewed=0, confirmed=0, fraction=None, relations={})


def passage(pid, source):
    return dict(id=pid, source_id=source, text="text")


def record(rid, pid, source, decision="accept", status="unreviewed", reviews=(), effective=None, school="",
           relation="CAUSES"):
    return dict(id=rid, passage_id=pid, source_id=source, decision=decision, relation=relation,
                review_status=status, reviews=list(reviews), school=school, effective=effective)


def effective(eid, subject, relation, obj):
    return dict(id=eid, subject=subject, relation=relation, object=obj)


VOTE = dict(id="x", quote="q", reviewer="Amy", school="Advaita", decision="confirm")
PASSAGES = {"a1": passage("a1", "A"), "a2": passage("a2", "A"), "b1": passage("b1", "B"),
            "c1": passage("c1", "C")}
RECORDS = [
    record("r1", "a1", "A", status="confirmed", reviews=[VOTE], school="Advaita",
           effective=effective("e1", "Fire", "CAUSES", "smoke")),
    record("r2", "a1", "A"),                                              # second accepted claim, same passage
    record("r3", "a2", "A", decision="reject"),
    record("r4", "b1", "B", decision="defer"),
    record("r5", "b1", "B", status="disputed", reviews=[VOTE, dict(VOTE, reviewer="Bo", decision="reject")],
           school="Advaita"),
    record("r6", "a1", "A", relation="PRECEDES", status="confirmed", reviews=[VOTE], school="Advaita",
           effective=effective("e6", "Krsna", "PRECEDES", "Śiva")),
]


def test_edges_follow_record_order_with_resolved_entities():
    result = reach.measure(PASSAGES, RECORDS, 10)
    assert set(result) == {"edges", "coverage"}
    assert result["edges"] == [
        dict(id="e1", relation="CAUSES", original_id="r1", source_id="A", passage_id="a1", school="Advaita",
             review_status="confirmed", subject="entity:fire", object="entity:smoke"),
        dict(id="e6", relation="PRECEDES", original_id="r6", source_id="A", passage_id="a1", school="Advaita",
             review_status="confirmed", subject="entity:krishna", object="entity:shiva"),
    ]


def test_coverage_counts_distinct_passages_per_source_and_total():
    coverage = reach.measure(PASSAGES, RECORDS, 10)["coverage"]
    assert set(coverage) == {"scanned", "skipped", "total", "by_source"}
    assert (coverage["scanned"], coverage["skipped"]) == (10, 6)
    assert set(coverage["by_source"]) == {"A", "B", "C"}
    assert coverage["by_source"]["A"] == dict(eligible=2, matched=2, accepted=1, reviewed=1, confirmed=1,
                                              fraction=0.5, relations={"CAUSES": 1, "PRECEDES": 1})
    assert coverage["by_source"]["B"] == dict(eligible=1, matched=1, accepted=1, reviewed=1, confirmed=0,
                                              fraction=0.0, relations={})
    assert coverage["by_source"]["C"] == dict(eligible=1, matched=0, accepted=0, reviewed=0, confirmed=0,
                                              fraction=0.0, relations={})
    assert coverage["total"] == dict(eligible=4, matched=3, accepted=2, reviewed=2, confirmed=1,
                                     fraction=0.25, relations={"CAUSES": 1, "PRECEDES": 1})


def test_relations_count_edges_not_passages_and_only_observed_relations():
    records = [
        record("r1", "a1", "A", status="confirmed", reviews=[VOTE], school="S",
               effective=effective("e1", "Fire", "CAUSES", "smoke")),
        record("r2", "a1", "A", status="confirmed", reviews=[VOTE], school="S",
               effective=effective("e2", "Rain", "CAUSES", "floods")),
        record("r3", "a2", "A", status="confirmed", reviews=[VOTE], school="S",
               effective=effective("e3", "Ash", "PART_OF", "dust")),
    ]
    coverage = reach.measure(PASSAGES, records, 4)["coverage"]
    assert coverage["by_source"]["A"]["relations"] == {"CAUSES": 2, "PART_OF": 1}
    assert coverage["by_source"]["A"]["confirmed"] == 2 and coverage["by_source"]["A"]["fraction"] == 1.0
    assert coverage["total"]["relations"] == {"CAUSES": 2, "PART_OF": 1}
    assert coverage["skipped"] == 0 and set(coverage["by_source"]) == {"A", "B", "C"}


def test_edge_relation_comes_from_effective_not_the_original_record():
    records = [record("r1", "a1", "A", relation="CAUSES", status="confirmed", reviews=[VOTE], school="S",
                      effective=effective("e-new", "smoke", "PART_OF", "Fire"))]
    [edge] = reach.measure(PASSAGES, records, 4)["edges"]
    assert (edge["id"], edge["original_id"], edge["relation"]) == ("e-new", "r1", "PART_OF")
    assert (edge["subject"], edge["object"]) == ("entity:smoke", "entity:fire")


def test_unreviewed_rejected_and_disputed_records_never_make_edges():
    records = [record("r1", "a1", "A"), record("r2", "a2", "A", status="rejected", reviews=[VOTE], school="S"),
               record("r3", "b1", "B", status="disputed", reviews=[VOTE], school="S")]
    result = reach.measure(PASSAGES, records, 4)
    assert result["edges"] == []
    total = result["coverage"]["total"]
    assert (total["matched"], total["accepted"], total["reviewed"], total["confirmed"]) == (3, 3, 2, 0)
    assert total["relations"] == {}


def test_empty_input_gives_empty_edges_and_zero_counts():
    assert reach.measure({}, [], 0) == dict(edges=[], coverage=dict(scanned=0, skipped=0, total=BLANK,
                                                                   by_source={}))
    result = reach.measure({}, [], 7)
    assert result["coverage"]["skipped"] == 7 and result["coverage"]["total"] == BLANK


def test_eligible_sources_without_records_are_listed_with_zero_fraction():
    coverage = reach.measure(PASSAGES, [], 4)["coverage"]
    assert coverage["by_source"]["A"] == dict(eligible=2, matched=0, accepted=0, reviewed=0, confirmed=0,
                                              fraction=0.0, relations={})
    assert coverage["total"]["eligible"] == 4 and coverage["total"]["fraction"] == 0.0


@pytest.mark.parametrize("scanned", [3, 0, -1, None, "4", 4.0, 4.5, [4], {"n": 4}])
def test_invalid_scanned_is_rejected(scanned):
    with pytest.raises(ValueError):
        reach.measure(PASSAGES, RECORDS, scanned)


def test_scanned_equal_to_eligible_count_is_allowed():
    assert reach.measure(PASSAGES, RECORDS, 4)["coverage"]["skipped"] == 0


def test_inputs_are_not_mutated_and_results_are_deterministic():
    passages, records = copy.deepcopy(PASSAGES), copy.deepcopy(RECORDS)
    first = reach.measure(passages, records, 10)
    assert (passages, records) == (PASSAGES, RECORDS)
    assert reach.measure(passages, records, 10) == first
    first["edges"][0]["subject"] = "changed"
    assert reach.measure(passages, records, 10)["edges"][0]["subject"] == "entity:fire"
