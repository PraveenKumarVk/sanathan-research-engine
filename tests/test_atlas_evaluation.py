"""Tests for research_engine.evaluation using literal records and ratings."""
import ast
import copy
from pathlib import Path

import pytest

from research_engine import evaluation

PACKET_KEYS = ["id", "quote", "source_id", "passage_id", "reference", "edition", "attribution",
               "subject", "relation", "object"]


def rec(rid, decision="accept", **extra):
    base = dict(id=rid, quote="Fire causes smoke. " + rid, source_id="s1", passage_id="p-" + rid,
                reference="1.1", edition="Ed", attribution="Tr", subject="Fire", relation="CAUSES",
                object="smoke", decision=decision, polarity="positive", modality="asserted",
                reason="why", checks={"ok": True}, reviews=[], review_status="unreviewed", school="")
    base.update(extra)
    return base


def rating(rid, reviewer, label, note="n"):
    return dict(id=rid, reviewer=reviewer, label=label, note=note)


def both(rid, first, second=None, a="Ann", b="Bob"):
    return [rating(rid, a, first), rating(rid, b, second or first)]


def test_module_has_no_imports():
    tree = ast.parse(Path(evaluation.__file__).read_text(encoding="utf-8"))
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


def test_packet_projects_only_blind_fields_in_heldout_order():
    records = [rec("a"), rec("b", "reject"), rec("c", "defer")]
    out = evaluation.packet(records, ["c", "a"])
    assert [list(item) for item in out] == [PACKET_KEYS, PACKET_KEYS]
    assert [item["id"] for item in out] == ["c", "a"]
    assert out[1] == {key: records[0][key] for key in PACKET_KEYS}
    assert all("decision" not in item and "reason" not in item for item in out)


def test_packet_empty_heldout_and_empty_records():
    assert evaluation.packet([rec("a")], []) == []
    assert evaluation.packet([], []) == []


@pytest.mark.parametrize("heldout", [["zz"], ["a", "zz"], ["a", "a"], "a", None, [1], [["a"]], [None]])
def test_packet_rejects_bad_selection(heldout):
    with pytest.raises(ValueError):
        evaluation.packet([rec("a")], heldout)


def test_packet_rejects_reviewed_records():
    reviewed = rec("a", reviews=[dict(id="a", reviewer="X")], review_status="confirmed")
    with pytest.raises(ValueError):
        evaluation.packet([reviewed, rec("b")], ["a"])
    with pytest.raises(ValueError):
        evaluation.packet([reviewed, rec("b")], ["b", "a"])
    assert [i["id"] for i in evaluation.packet([reviewed, rec("b")], ["b"])] == ["b"]


def test_packet_does_not_mutate_and_returns_fresh_items():
    records = [rec("a")]
    snapshot = copy.deepcopy(records)
    out = evaluation.packet(records, ["a"])
    out[0]["quote"] = "changed"
    assert records == snapshot


def build_cases():
    records = [rec("r1"), rec("r2"), rec("r3", "reject"), rec("r4", "defer"), rec("r5"), rec("r6"),
               rec("r7"), rec("r8", "reject")]
    ratings = []
    ratings += both("r1", "valid")        # positive, accepted   -> tp
    ratings += both("r2", "invalid")      # negative, accepted   -> fp
    ratings += both("r3", "valid")        # positive, rejected   -> fn
    ratings += both("r4", "invalid")      # negative, deferred   -> nothing
    ratings += both("r5", "valid", "invalid")   # disagreement -> excluded
    ratings += both("r6", "unsure")       # agreement but excluded
    ratings += both("r7", "valid")        # tp
    ratings += both("r8", "valid")        # fn
    return records, [r["id"] for r in records], ratings


def test_score_counts_and_ratios():
    records, heldout, ratings = build_cases()
    out = evaluation.score(records, heldout, ratings)
    assert set(out) == {"total", "agreements", "excluded", "tp", "fp", "fn", "precision", "recall"}
    assert (out["total"], out["agreements"], out["excluded"]) == (8, 7, 2)
    assert (out["tp"], out["fp"], out["fn"]) == (2, 1, 2)
    assert out["precision"] == pytest.approx(2 / 3)
    assert out["recall"] == pytest.approx(0.5)


def test_score_ignores_rating_and_heldout_order_and_stripped_reviewers():
    records, heldout, ratings = build_cases()
    shuffled = list(reversed(ratings))
    for item in shuffled:
        item["reviewer"] = " " + item["reviewer"] + " "
    assert evaluation.score(records, list(reversed(heldout)), shuffled) == evaluation.score(
        records, heldout, ratings)


def test_score_ratios_null_on_zero_denominators():
    only_negative = evaluation.score([rec("a", "reject")], ["a"], both("a", "invalid"))
    assert only_negative == dict(total=1, agreements=1, excluded=0, tp=0, fp=0, fn=0,
                                 precision=None, recall=None)
    false_positive = evaluation.score([rec("a")], ["a"], both("a", "invalid"))
    assert false_positive["precision"] == 0.0 and false_positive["recall"] is None
    missed = evaluation.score([rec("a", "defer")], ["a"], both("a", "valid"))
    assert missed["precision"] is None and missed["recall"] == 0.0 and missed["fn"] == 1
    excluded = evaluation.score([rec("a")], ["a"], both("a", "unsure", "valid"))
    assert excluded == dict(total=1, agreements=0, excluded=1, tp=0, fp=0, fn=0,
                            precision=None, recall=None)


def test_empty_selection_and_ratings_yield_zero_counts():
    assert evaluation.score([rec("a")], [], []) == dict(total=0, agreements=0, excluded=0, tp=0, fp=0,
                                                         fn=0, precision=None, recall=None)
    assert evaluation.score([], [], [])["total"] == 0


def test_empty_selection_rejects_ratings_for_unselected_ids():
    with pytest.raises(ValueError):
        evaluation.score([rec("a")], [], both("a", "valid"))


def test_score_validates_through_packet():
    ratings = both("a", "valid")
    with pytest.raises(ValueError):
        evaluation.score([rec("a")], ["zz"], ratings)
    with pytest.raises(ValueError):
        evaluation.score([rec("a")], ["a", "a"], ratings)
    with pytest.raises(ValueError):
        evaluation.score([rec("a", reviews=[{"x": 1}])], ["a"], ratings)


def bad(**override):
    item = rating("a", "Ann", "valid")
    item.update(override)
    return item


@pytest.mark.parametrize("broken", [
    bad(id="zz"), bad(id=None), bad(reviewer=""), bad(reviewer="  "), bad(reviewer=None),
    bad(note=""), bad(note="  "), bad(note=None), bad(note=4),
    bad(label="Valid"), bad(label="yes"), bad(label=""), bad(label=None), "text", None, 5,
])
def test_invalid_rating_rows_raise(broken):
    ratings = [broken, rating("a", "Bob", "valid")]
    with pytest.raises(ValueError):
        evaluation.score([rec("a")], ["a"], ratings)


def test_missing_rating_field_raises():
    for field in ("id", "reviewer", "note", "label"):
        item = bad()
        del item[field]
        with pytest.raises(ValueError):
            evaluation.score([rec("a")], ["a"], [item, rating("a", "Bob", "valid")])


def test_duplicate_stripped_reviewer_on_one_item_raises():
    with pytest.raises(ValueError):
        evaluation.score([rec("a")], ["a"], [rating("a", "Ann", "valid"), rating("a", " Ann ", "invalid")])
    with pytest.raises(ValueError):
        evaluation.score([rec("a")], ["a"], both("a", "valid") + [rating("a", "Ann ", "valid")])


@pytest.mark.parametrize("ratings", [
    [],                                                              # nonempty packet, no ratings
    [rating("a", "Ann", "valid")],                                   # one reviewer only
    [rating("a", "Ann", "valid"), rating("a", "Ann", "valid")],      # same reviewer twice
    both("a", "valid") + [rating("a", "Cy", "valid")],               # three reviewers
    both("a", "valid") + both("b", "valid", a="Ann", b="Cy"),        # reviewers differ across items
    both("a", "valid") + [rating("b", "Ann", "valid")],              # item b missing a reviewer
    both("a", "valid"),                                              # item b unrated
])
def test_reviewer_pair_must_cover_every_packet_item(ratings):
    with pytest.raises(ValueError):
        evaluation.score([rec("a"), rec("b")], ["a", "b"], ratings)


def test_score_does_not_mutate_inputs():
    records, heldout, ratings = build_cases()
    snapshot = copy.deepcopy((records, heldout, ratings))
    evaluation.score(records, heldout, ratings)
    assert (records, heldout, ratings) == snapshot
