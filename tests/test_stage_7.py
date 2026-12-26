"""T7: adjudication accepts DEPENDS_ON and IS_DISTINCT_FROM corrections (literal records)."""
import copy
import hashlib
import json

import pytest

from research_engine import adjudication

QUOTE = "Fruit depends on seed, and the seed is distinct from the soil."


def make_record(rid="r1", quote=QUOTE, subject="Fruit", relation="CAUSES", obj="seed", decision="accept", **extra):
    record = dict(id=rid, passage_id="p:" + rid, source_id="src", reference="1.1", quote=quote, start=0,
                  end=len(quote), subject=subject if decision == "accept" else None, relation=relation,
                  object=obj if decision == "accept" else None, decision=decision, modality="asserted",
                  polarity="positive", reviews=[], review_status="unreviewed", analysis={"left": "Fruit"},
                  speaker=None)
    record.update(extra)
    return record


def corrected(subject, relation, obj, rid="r1", reviewer="Amy", school="Advaita", quote=QUOTE, decision="confirm"):
    return dict(id=rid, quote=quote, reviewer=reviewer, school=school, decision=decision,
                correction=dict(subject=subject, relation=relation, object=obj))


def effective_id(rid, subject, relation, obj):
    payload = json.dumps([rid, subject, relation, obj], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_one(votes, record=None):
    [result] = adjudication.apply([record or make_record()], votes)
    return result


@pytest.mark.parametrize("relation", ["DEPENDS_ON", "IS_DISTINCT_FROM"])
def test_new_relations_are_valid_corrections(relation):
    result = apply_one([corrected("Fruit", relation, "seed")])
    assert result["review_status"] == "confirmed" and result["school"] == "Advaita"
    assert result["effective"] == dict(
        id=effective_id("r1", "Fruit", relation, "seed"), subject="Fruit", relation=relation, object="seed")
    assert (result["subject"], result["relation"], result["object"]) == ("Fruit", "CAUSES", "seed")


def test_new_relation_with_original_triple_keeps_original_id():
    record = make_record(relation="DEPENDS_ON")
    result = apply_one([corrected("Fruit", "DEPENDS_ON", "seed")], record)
    assert result["effective"]["id"] == "r1"


def test_legacy_relations_still_valid():
    for relation in ("PRECEDES", "CAUSES", "PART_OF"):
        assert apply_one([corrected("seed", relation, "soil")])["effective"]["relation"] == relation


@pytest.mark.parametrize("relation", ["CAUSAL_PATH", "causes", "depends_on", "DEPENDS ON", "IS_DISTINCT", "", None])
def test_other_relations_are_rejected(relation):
    with pytest.raises(ValueError):
        apply_one([corrected("Fruit", relation, "seed")])


def test_arguments_must_be_verbatim_quote_substrings():
    for subject, obj in (("Fruits", "seed"), ("Fruit", "root"), ("fruit", "seed"), ("", "seed"), ("Fruit", "  ")):
        with pytest.raises(ValueError):
            apply_one([corrected(subject, "DEPENDS_ON", obj)])


def test_arguments_must_be_distinct_entities():
    with pytest.raises(ValueError):
        apply_one([corrected("seed", "IS_DISTINCT_FROM", "seed")])
    quote = "Krishna is distinct from Kṛṣṇa."
    record = make_record(quote=quote, subject="Krishna", obj="Kṛṣṇa")
    with pytest.raises(ValueError):
        apply_one([corrected("Krishna", "IS_DISTINCT_FROM", "Kṛṣṇa", quote=quote)], record)


def test_only_confirmations_may_correct():
    with pytest.raises(ValueError):
        apply_one([corrected("Fruit", "DEPENDS_ON", "seed", decision="reject")])


def test_correction_shape_is_validated():
    bad = corrected("Fruit", "DEPENDS_ON", "seed")
    bad["correction"]["extra"] = "x"
    with pytest.raises(ValueError):
        apply_one([bad])
    bad = corrected("Fruit", "DEPENDS_ON", "seed")
    del bad["correction"]["object"]
    with pytest.raises(ValueError):
        apply_one([bad])
    bad = corrected("Fruit", "DEPENDS_ON", "seed")
    bad["correction"] = ["Fruit", "DEPENDS_ON", "seed"]
    with pytest.raises(ValueError):
        apply_one([bad])


def test_consensus_and_dispute_with_new_relations():
    same = [corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Amy"),
            corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Bob")]
    result = apply_one(same)
    assert result["review_status"] == "confirmed" and len(result["reviews"]) == 2
    assert result["effective"]["id"] == effective_id("r1", "Fruit", "DEPENDS_ON", "seed")
    differ = [corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Amy"),
              corrected("Fruit", "IS_DISTINCT_FROM", "seed", reviewer="Bob")]
    result = apply_one(differ)
    assert result["review_status"] == "disputed" and result["effective"] is None
    plain = [corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Amy"),
             dict(id="r1", quote=QUOTE, reviewer="Bob", school="Advaita", decision="confirm")]
    assert apply_one(plain)["review_status"] == "disputed"


def test_reject_and_confirm_dispute_has_no_effective():
    votes = [corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Amy"),
             dict(id="r1", quote=QUOTE, reviewer="Bob", school="Advaita", decision="reject")]
    result = apply_one(votes)
    assert result["review_status"] == "disputed" and result["effective"] is None


def test_school_conflict_and_duplicate_reviewer_still_fail():
    with pytest.raises(ValueError):
        apply_one([corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Amy"),
                   corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Bob", school="Nyaya")])
    with pytest.raises(ValueError):
        apply_one([corrected("Fruit", "DEPENDS_ON", "seed", reviewer="Amy"),
                   corrected("Fruit", "DEPENDS_ON", "seed", reviewer=" Amy ")])


def test_quote_mismatch_and_unknown_record_still_fail():
    with pytest.raises(ValueError):
        apply_one([corrected("Fruit", "DEPENDS_ON", "seed", quote="Other.")])
    with pytest.raises(ValueError):
        apply_one([corrected("Fruit", "DEPENDS_ON", "seed", rid="nope")])


def test_empty_lists_and_validation():
    assert adjudication.apply([], []) == []
    with pytest.raises(ValueError):
        adjudication.apply((), [])
    with pytest.raises(ValueError):
        adjudication.apply([], ())
    with pytest.raises(ValueError):
        adjudication.apply([make_record()], [{"id": "r1"}])
    with pytest.raises(ValueError):
        adjudication.apply([make_record(subject=None)], [])


def test_inputs_are_not_mutated():
    records, votes = [make_record(), make_record("r2", decision="reject")], [corrected("Fruit", "DEPENDS_ON", "seed")]
    before = copy.deepcopy((records, votes))
    result = adjudication.apply(records, votes)
    assert (records, votes) == before
    result[0]["reviews"][0]["school"] = "changed"
    assert votes[0]["school"] == "Advaita"
