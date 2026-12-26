"""Unit tests for research_engine.challenges.search with literal proofs and extract records."""
import copy

import pytest

from research_engine import challenges

SRC = "src"


def proof(subject, relation, obj, passages, school="Advaita", source=SRC, steps=None):
    return dict(source_id=source, school=school, subject=subject, relation=relation, object=obj,
                steps=steps or ["s:" + p for p in passages], passages=list(passages))


FIRE = proof("entity:fire", "CAUSES", "entity:smoke", ["p1"])
FWD = proof("entity:dawn", "PRECEDES", "entity:dusk", ["p2"])
REV = proof("entity:dusk", "PRECEDES", "entity:dawn", ["p3"])
PROOFS = [FIRE, FWD, REV]


def negative(rid, left, right, relation="CAUSES", reverse=False, source=SRC, decision="reject"):
    return dict(id=rid, source_id=source, relation=relation, decision=decision, rule_id="clause-v1",
                polarity="negative", school="", analysis=dict(left=left, right=right, relation=relation,
                                                              reverse=reverse, negative=True, simple=True))


def lead(item):
    q = item["lead"]
    return (q["subject"], q["relation"], q["object"])


def test_no_proofs_gives_empty_list():
    assert challenges.search([], []) == []
    assert challenges.search([], [negative("n1", "Fire", "smoke")]) == []


def test_results_follow_default_question_rank_with_assessments_over_all_proofs():
    result = challenges.search(PROOFS, [])
    assert [lead(i) for i in result] == [
        ("entity:dawn", "PRECEDES", "entity:dusk"), ("entity:dusk", "PRECEDES", "entity:dawn"),
        ("entity:fire", "CAUSES", "entity:smoke")]
    assert all(set(i) == {"lead", "assessment", "negative_leads"} for i in result)
    assert result[0]["lead"] == dict(
        source_id=SRC, school="Advaita", subject="entity:dawn", relation="PRECEDES", object="entity:dusk",
        passages=["p2"], question="What evidence challenges entity:dawn PRECEDES entity:dusk in src (Advaita)?")
    # Reversed temporal paths are alternatives, so both directions are contested.
    assert [i["assessment"]["status"] for i in result] == ["contested", "contested", "supported"]
    assert result[0]["assessment"]["support"] == [FWD] and result[0]["assessment"]["alternatives"] == [REV]
    assert result[1]["assessment"]["support"] == [REV] and result[1]["assessment"]["alternatives"] == [FWD]
    assert result[2]["assessment"] == dict(support=[FIRE], alternatives=[], status="supported")
    assert [i["negative_leads"] for i in result] == [[], [], []]


def test_composed_proof_questions_rank_first_and_use_exact_relation():
    chain = proof("entity:fire", "CAUSE_THEN_ORDER", "entity:ash", ["p1", "p4"], steps=["a", "b"])
    result = challenges.search([FIRE, chain], [negative("n1", "Fire", "ash")])
    assert [lead(i) for i in result] == [("entity:fire", "CAUSE_THEN_ORDER", "entity:ash"),
                                         ("entity:fire", "CAUSES", "entity:smoke")]
    assert result[0]["assessment"]["support"] == [chain] and result[0]["negative_leads"] == []


def test_negative_leads_match_same_source_rejects_with_directed_resolved_arguments():
    records = [
        negative("n2", "Fire", "smoke"),                                  # direct
        negative("n1", "SMOKE", "fire", reverse=True),                    # passive: fire is the producer
        negative("n3", "  Fire ", " smoke", ),                            # entity_id trims whitespace
        negative("n2", "Fire", "smoke"),                                  # duplicate id appears once
    ]
    [fire] = [i for i in challenges.search(PROOFS, records) if lead(i)[0] == "entity:fire"]
    assert fire["negative_leads"] == ["n1", "n2", "n3"]


def test_negative_leads_are_sorted_and_unique():
    records = [negative("z9", "Fire", "smoke"), negative("a1", "Fire", "smoke"), negative("m5", "Fire", "smoke"),
               negative("a1", "Fire", "smoke")]
    result = challenges.search(PROOFS, records)
    assert [i["negative_leads"] for i in result if lead(i)[0] == "entity:fire"] == [["a1", "m5", "z9"]]


def test_reversed_temporal_negatives_are_directed_by_the_question():
    records = [
        negative("t1", "Dusk", "dawn", relation="PRECEDES", reverse=True),   # "dusk is not later than dawn"
        negative("t2", "Dawn", "dusk", relation="PRECEDES", reverse=True),   # "dawn is not later than dusk"
        negative("t3", "Dawn", "dusk", relation="PRECEDES", reverse=False),  # hypothetical active form
    ]
    result = {lead(i): i["negative_leads"] for i in challenges.search(PROOFS, records)}
    assert result[("entity:dawn", "PRECEDES", "entity:dusk")] == ["t1", "t3"]
    assert result[("entity:dusk", "PRECEDES", "entity:dawn")] == ["t2"]
    assert result[("entity:fire", "CAUSES", "entity:smoke")] == []


def test_opposite_direction_is_not_a_negative_lead():
    result = challenges.search([FIRE], [negative("n1", "smoke", "fire")])
    assert result[0]["negative_leads"] == []
    assert challenges.search([FIRE], [negative("n1", "smoke", "fire", reverse=True)])[0]["negative_leads"] == ["n1"]


@pytest.mark.parametrize("record", [
    negative("x", "Fire", "smoke", source="other"),
    negative("x", "Fire", "smoke", relation="PART_OF"),
    negative("x", "Fire", "smoke", relation="PRECEDES"),
    negative("x", "Fire", "smoke", decision="accept"),
    negative("x", "Fire", "smoke", decision="defer"),
    negative("x", "Fire", "ember"),
    negative("x", "Wood", "smoke"),
])
def test_non_matching_records_are_excluded(record):
    assert challenges.search([FIRE], [record])[0]["negative_leads"] == []


def test_aliases_are_resolved_before_comparison():
    krishna = proof("entity:krishna", "PRECEDES", "entity:shiva", ["p1"])
    records = [negative("a", "Kṛṣṇa", "Śiva", relation="PRECEDES"),
               negative("b", "Krsna", "Shiva", relation="PRECEDES"),
               negative("c", "Krishna", "Brahmā", relation="PRECEDES"),
               negative("d", "Krishna Dvaipayana", "Shiva", relation="PRECEDES")]
    assert challenges.search([krishna], records)[0]["negative_leads"] == ["a", "b"]


def test_leads_never_change_assessments_or_statuses():
    records = [negative("n1", "Fire", "smoke"), negative("n2", "Dusk", "dawn", relation="PRECEDES", reverse=True)]
    plain = challenges.search(PROOFS, [])
    with_leads = challenges.search(PROOFS, records)
    assert [i["assessment"] for i in with_leads] == [i["assessment"] for i in plain]
    assert [i["lead"] for i in with_leads] == [i["lead"] for i in plain]
    assert [i["negative_leads"] for i in with_leads] != [i["negative_leads"] for i in plain]


def test_other_schools_and_sources_in_proofs_do_not_leak_into_assessment_but_are_all_assessed():
    other = proof("entity:smoke", "CAUSES", "entity:fire", ["p9"], school="Madhva")
    foreign = proof("entity:fire", "CAUSES", "entity:smoke", ["p8"], source="other")
    result = challenges.search([FIRE, other, foreign], [])
    keys = [(i["lead"]["source_id"], i["lead"]["school"], lead(i)) for i in result]
    assert len(keys) == 3 and len(set(keys)) == 3
    for item in result:
        assert item["assessment"]["support"] == [p for p in (FIRE, other, foreign)
                                                  if (p["source_id"], p["school"], p["subject"], p["object"]) == (
                                                      item["lead"]["source_id"], item["lead"]["school"],
                                                      item["lead"]["subject"], item["lead"]["object"])]


def test_foreign_source_records_only_lead_their_own_source():
    foreign = proof("entity:fire", "CAUSES", "entity:smoke", ["p8"], source="other")
    result = challenges.search([FIRE, foreign], [negative("n1", "Fire", "smoke", source="other")])
    assert {i["lead"]["source_id"]: i["negative_leads"] for i in result} == {SRC: [], "other": ["n1"]}


def test_inputs_are_not_mutated():
    proofs, records = copy.deepcopy(PROOFS), [negative("n1", "Fire", "smoke")]
    before = copy.deepcopy((proofs, records))
    first = challenges.search(proofs, records)
    assert (proofs, records) == before
    first[0]["lead"]["subject"] = "changed"
    assert challenges.search(proofs, records)[0]["lead"]["subject"] == "entity:dawn"
