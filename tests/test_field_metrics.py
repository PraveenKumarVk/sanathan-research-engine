"""field_metrics.summarize: evaluation.score plus abstentions, unsure and agreed misses, grouped by work and relation."""
import copy

import pytest

from research_engine import evaluation


def record(rid, work="Work A", relation="CAUSES", decision="accept", reviews=()):
    return dict(
        id=rid, quote="Quote " + rid, source_id="src-" + work, passage_id="p-" + rid, reference="1." + rid,
        edition="Ed", attribution="Tr", subject="S" + rid, relation=relation, object="O" + rid,
        decision=decision, reviews=list(reviews), work=work,
    )


def rate(rid, first, second, reviewers=("Ann", "Ben")):
    return [dict(id=rid, reviewer=name, label=label, note="note " + rid) for name, label in zip(reviewers, (first, second))]


def summarize(records, heldout, ratings, missed):
    from research_engine import field_metrics

    return field_metrics.summarize(records, heldout, ratings, missed)


def tally(**changes):
    base = dict(total=0, agreements=0, excluded=0, tp=0, fp=0, fn=0, precision=None, recall=None,
                abstentions=0, unsure=0, missed=0)
    base.update(changes)
    return base


def test_empty_everything_has_zero_counts_null_ratios_and_empty_groups():
    result = summarize([], [], [], [])
    assert result == dict(overall=tally(), by_relation={}, by_work={})


def test_overall_equals_evaluation_score_plus_extra_counters_when_nothing_is_missed():
    records = [record("a"), record("b"), record("c", decision="defer"), record("d", decision="reject")]
    ratings = rate("a", "valid", "valid") + rate("b", "invalid", "invalid") + rate("c", "valid", "valid") \
        + rate("d", "invalid", "invalid")
    heldout = ["a", "b", "c", "d"]
    result = summarize(records, heldout, ratings, [])
    expected = evaluation.score(records, heldout, ratings)
    overall = result["overall"]
    assert {key: overall[key] for key in expected} == expected
    assert overall["abstentions"] == 1 and overall["unsure"] == 0 and overall["missed"] == 0
    assert (overall["tp"], overall["fp"], overall["fn"]) == (1, 1, 1)
    assert overall["total"] == 4
    assert overall["precision"] == 0.5 and overall["recall"] == 0.5


def test_unsure_counts_distinct_items_where_either_reviewer_is_unsure():
    records = [record("a"), record("b"), record("c"), record("d")]
    ratings = (rate("a", "unsure", "unsure") + rate("b", "unsure", "valid") + rate("c", "valid", "unsure")
               + rate("d", "valid", "valid"))
    overall = summarize(records, ["a", "b", "c", "d"], ratings, [])["overall"]
    assert overall["unsure"] == 3
    assert overall["agreements"] == 2 and overall["excluded"] == 3
    assert (overall["tp"], overall["fp"], overall["fn"]) == (1, 0, 0)


def test_disagreements_are_excluded_but_counted_in_total_not_in_unsure():
    records = [record("a"), record("b")]
    ratings = rate("a", "valid", "invalid") + rate("b", "valid", "valid")
    overall = summarize(records, ["a", "b"], ratings, [])["overall"]
    assert overall["total"] == 2 and overall["agreements"] == 1 and overall["excluded"] == 1
    assert overall["unsure"] == 0 and overall["tp"] == 1


def test_missed_omissions_increase_fn_and_recompute_recall_but_not_total_or_precision():
    records = [record("a"), record("b", decision="defer")]
    ratings = rate("a", "valid", "valid") + rate("b", "invalid", "invalid")
    missed = [dict(id="m1", work="Work A", relation="CAUSES"), dict(id="m2", work="Work B", relation="PART_OF")]
    overall = summarize(records, ["a", "b"], ratings, missed)["overall"]
    assert (overall["tp"], overall["fp"], overall["fn"], overall["missed"]) == (1, 0, 2, 2)
    assert overall["total"] == 2
    assert overall["precision"] == 1.0
    assert overall["recall"] == pytest.approx(1 / 3)
    assert overall["abstentions"] == 1


def test_null_denominators_stay_null_even_with_misses_only_for_precision():
    missed = [dict(id="m1", work="Work A", relation="CAUSES")]
    result = summarize([], [], [], missed)
    overall = result["overall"]
    assert overall["precision"] is None
    assert overall["recall"] == 0.0 and overall["fn"] == 1 and overall["missed"] == 1 and overall["total"] == 0
    assert result["by_work"] == {"Work A": dict(overall, missed=1)}
    assert result["by_relation"] == {"CAUSES": dict(overall, missed=1)}


def test_null_recall_when_no_valid_item_and_no_miss():
    records = [record("a")]
    overall = summarize(records, ["a"], rate("a", "invalid", "invalid"), [])["overall"]
    assert overall["recall"] is None and overall["precision"] == 0.0 and overall["fp"] == 1


def test_groups_by_record_work_and_relation_sorted_with_per_group_tallies():
    records = [
        record("a", "Work B", "CAUSES"), record("b", "Work A", "PRECEDES"), record("c", "Work A", "CAUSES"),
        record("d", "Work A", "CAUSES", decision="defer"), record("e", "Work B", "PRECEDES", decision="reject"),
    ]
    ratings = (rate("a", "valid", "valid") + rate("b", "invalid", "invalid") + rate("c", "valid", "valid")
               + rate("d", "valid", "unsure") + rate("e", "invalid", "invalid"))
    missed = [dict(id="m1", work="Work B", relation="PRECEDES"), dict(id="m2", work="Work C", relation="PART_OF")]
    heldout = ["a", "b", "c", "d", "e"]
    result = summarize(records, heldout, ratings, missed)

    assert list(result["by_work"]) == ["Work A", "Work B", "Work C"]
    assert list(result["by_relation"]) == ["CAUSES", "PART_OF", "PRECEDES"]
    work_a, work_b, work_c = (result["by_work"][name] for name in ("Work A", "Work B", "Work C"))
    assert work_a == tally(total=3, agreements=2, excluded=1, tp=1, fp=1, fn=0, precision=0.5, recall=1.0,
                           abstentions=1, unsure=1, missed=0)
    assert work_b == tally(total=2, agreements=2, excluded=0, tp=1, fp=0, fn=1, precision=1.0, recall=0.5,
                           abstentions=0, unsure=0, missed=1)
    assert work_c == tally(fn=1, recall=0.0, missed=1)
    causes, part_of, precedes = (result["by_relation"][name] for name in ("CAUSES", "PART_OF", "PRECEDES"))
    assert causes == tally(total=3, agreements=2, excluded=1, tp=2, fp=0, fn=0, precision=1.0, recall=1.0,
                           abstentions=1, unsure=1)
    assert part_of == tally(fn=1, recall=0.0, missed=1)
    assert precedes == tally(total=2, agreements=2, tp=0, fp=1, fn=1, precision=0.0, recall=0.0, missed=1)
    overall = result["overall"]
    assert overall["total"] == 5 and overall["missed"] == 2 and overall["fn"] == 2
    assert overall["abstentions"] == 1 and overall["unsure"] == 1


def test_unselected_records_are_ignored_for_every_counter():
    records = [record("a"), record("outside", decision="defer", work="Other")]
    result = summarize(records, ["a"], rate("a", "valid", "valid"), [])
    assert result["overall"]["abstentions"] == 0 and result["overall"]["total"] == 1
    assert list(result["by_work"]) == ["Work A"]


def test_score_errors_propagate_before_missed_validation():
    records = [record("a")]
    with pytest.raises(ValueError):
        summarize(records, ["unknown"], [], [])
    with pytest.raises(ValueError):
        summarize(records, ["a"], rate("a", "valid", "valid") + rate("zzz", "valid", "valid"), [])
    with pytest.raises(ValueError):
        summarize(records, ["a"], rate("a", "valid", "valid")[:1], [])


def test_reviewed_selected_record_is_rejected_by_score():
    records = [record("a", reviews=[dict(reviewer="X")])]
    with pytest.raises(ValueError):
        summarize(records, ["a"], rate("a", "valid", "valid"), [])


@pytest.mark.parametrize("missed", [
    None, "x", {}, [None], ["m1"], [dict(id="m1", work="W")], [dict(id="m1", relation="CAUSES")],
    [dict(work="W", relation="CAUSES")],
    [dict(id="m1", work="W", relation="CAUSES", extra="x")],
    [dict(id="", work="W", relation="CAUSES")], [dict(id="  ", work="W", relation="CAUSES")],
    [dict(id="m1", work="", relation="CAUSES")], [dict(id="m1", work=" ", relation="CAUSES")],
    [dict(id="m1", work="W", relation="")], [dict(id="m1", work="W", relation=" \n")],
    [dict(id=1, work="W", relation="CAUSES")], [dict(id="m1", work=None, relation="CAUSES")],
    [dict(id="m1", work="W", relation=["CAUSES"])],
    [dict(id="m1", work="W", relation="CAUSES"), dict(id="m1", work="X", relation="PART_OF")],
    [dict(id="a", work="W", relation="CAUSES")],
    [dict(id="outside", work="W", relation="CAUSES")],
])
def test_invalid_missed_rows_raise_value_error(missed):
    records = [record("a"), record("outside")]
    with pytest.raises(ValueError):
        summarize(records, ["a"], rate("a", "valid", "valid"), missed)


def test_inputs_are_not_mutated():
    records = [record("a"), record("b", decision="defer")]
    ratings = rate("a", "valid", "unsure") + rate("b", "invalid", "invalid")
    missed = [dict(id="m1", work="Work A", relation="CAUSES")]
    heldout = ["a", "b"]
    snapshot = copy.deepcopy((records, heldout, ratings, missed))
    summarize(records, heldout, ratings, missed)
    assert (records, heldout, ratings, missed) == snapshot
