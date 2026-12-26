"""Tests for research_engine.judgments using literal data only."""
import copy
from copy import deepcopy

import pytest

from research_engine import judgments


def record(rid, quote="Fire causes smoke.", decision="accept", **extra):
    base = dict(id=rid, quote=quote, decision=decision, subject="Fire", object="smoke",
                relation="CAUSES", reviews=[], review_status="unreviewed", checks={"ok": True})
    base.update(extra)
    return base


def vote(rid, reviewer="Amy", decision="confirm", school="Advaita", quote="Fire causes smoke.", **extra):
    return dict(id=rid, quote=quote, reviewer=reviewer, school=school, decision=decision, **extra)


def test_imports_deepcopy():
    assert judgments.deepcopy is copy.deepcopy


def test_empty_inputs():
    assert judgments.reviewed([], []) == []
    assert judgments.reviewed([], ()) == []


def test_no_votes_marks_unreviewed_and_returns_fresh_copies():
    records = [record("a"), record("b", decision="defer")]
    original = deepcopy(records)
    out = judgments.reviewed(records, [])
    assert isinstance(out, list) and out is not records
    assert [r["id"] for r in out] == ["a", "b"]
    assert all(r["review_status"] == "unreviewed" and r["reviews"] == [] and r["school"] == "" for r in out)
    out[0]["checks"]["ok"] = False
    out[0]["reviews"].append("x")
    assert records == original


def test_confirm_reject_disputed_statuses_and_order():
    records = [record("a"), record("b"), record("c"), record("d")]
    votes = [
        vote("c", "Zed", "confirm"), vote("c", "Amy", "reject"),
        vote("a", "Zed", "confirm"), vote("a", "Amy", "confirm"),
        vote("b", "Amy", "reject"),
    ]
    snapshot = deepcopy(votes)
    out = judgments.reviewed(records, votes)
    assert [r["id"] for r in out] == ["a", "b", "c", "d"]
    assert [r["review_status"] for r in out] == ["confirmed", "rejected", "disputed", "unreviewed"]
    assert [r["reviewer"] for r in out[0]["reviews"]] == ["Amy", "Zed"]
    assert [r["reviewer"] for r in out[2]["reviews"]] == ["Amy", "Zed"]
    assert out[0]["reviews"][0] == vote("a", "Amy", "confirm")
    assert out[3]["reviews"] == []
    assert out[0]["school"] == "Advaita" and out[3]["school"] == ""
    assert votes == snapshot


def test_votes_keep_original_unstripped_values_and_school_is_stripped():
    out = judgments.reviewed([record("a")], [vote("a", "  Amy ", school="  Samkhya ")])
    assert out[0]["school"] == "Samkhya"
    assert out[0]["reviews"][0]["reviewer"] == "  Amy "
    assert out[0]["reviews"][0]["school"] == "  Samkhya "


def test_same_school_after_stripping_is_not_a_conflict():
    out = judgments.reviewed([record("a")], [vote("a", "Amy", school="Advaita"),
                                             vote("a", "Bo", school=" Advaita ")])
    assert out[0]["school"] == "Advaita"


def test_reviews_do_not_alias_input_votes():
    votes = [vote("a")]
    out = judgments.reviewed([record("a")], votes)
    out[0]["reviews"][0]["decision"] = "reject"
    assert votes[0]["decision"] == "confirm"


def test_other_record_fields_are_preserved():
    rec = record("a", extra={"n": [1, 2]})
    out = judgments.reviewed([rec], [vote("a")])[0]
    for key in ("quote", "decision", "subject", "object", "relation", "checks", "extra"):
        assert out[key] == rec[key]


@pytest.mark.parametrize("bad", [
    "not a dict", None, 3, ["id"],
    vote("zzz"),                                  # unknown record id
    vote("a", quote="Fire causes smoke"),         # quote not exact
    vote("a", quote=" Fire causes smoke."),
    vote("d"),                                    # record is not accepted
    vote("a", decision="Confirm"), vote("a", decision="accept"), vote("a", decision=""),
    vote("a", reviewer=""), vote("a", reviewer="   "), vote("a", reviewer=7),
    vote("a", school=""), vote("a", school="  "), vote("a", school=None),
    vote("", quote="Fire causes smoke."), vote(" ", quote="Fire causes smoke."),
    vote(5), vote("a", quote=""), vote("a", quote=None),
])
def test_invalid_votes_raise(bad):
    records = [record("a"), record("d", decision="defer")]
    with pytest.raises(ValueError):
        judgments.reviewed(records, [bad])


@pytest.mark.parametrize("missing", ["id", "quote", "reviewer", "school", "decision"])
def test_missing_fields_raise(missing):
    bad = vote("a")
    del bad[missing]
    with pytest.raises(ValueError):
        judgments.reviewed([record("a")], [bad])


def test_duplicate_reviewer_for_same_id_raises_even_after_stripping():
    with pytest.raises(ValueError):
        judgments.reviewed([record("a")], [vote("a", "Amy"), vote("a", "Amy", "reject")])
    with pytest.raises(ValueError):
        judgments.reviewed([record("a")], [vote("a", "Amy"), vote("a", " Amy ")])


def test_same_reviewer_on_different_ids_is_fine():
    out = judgments.reviewed([record("a"), record("b")], [vote("a"), vote("b")])
    assert [r["review_status"] for r in out] == ["confirmed", "confirmed"]


def test_conflicting_schools_on_one_id_raise_but_differ_across_ids():
    with pytest.raises(ValueError):
        judgments.reviewed([record("a")], [vote("a", "Amy", school="Advaita"),
                                           vote("a", "Bo", school="Samkhya")])
    out = judgments.reviewed([record("a"), record("b")],
                             [vote("a", school="Advaita"), vote("b", school="Samkhya")])
    assert [r["school"] for r in out] == ["Advaita", "Samkhya"]


def test_one_invalid_vote_rejects_the_whole_batch_without_mutation():
    records = [record("a")]
    snapshot = deepcopy(records)
    with pytest.raises(ValueError):
        judgments.reviewed(records, [vote("a"), vote("nope")])
    assert records == snapshot
