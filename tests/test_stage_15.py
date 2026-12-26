"""T15: benchmark_metrics.score against hand calculations."""
import copy

import pytest

from research_engine import benchmark_metrics

KEYS = {"tp", "fp", "fn", "precision", "recall", "f1"}


def test_hand_calculated_multiset_example():
    expected = [("a", 1), ("b", 2), ("b", 2), ("c", 3)]
    predicted = [("b", 2), ("b", 2), ("d", 4), ("a", 1), ("a", 1)]
    # intersection: a x1, b x2 -> tp 3; extras: d, extra a -> fp 2; missing: c -> fn 1
    result = benchmark_metrics.score(expected, predicted)
    assert set(result) == KEYS
    assert (result["tp"], result["fp"], result["fn"]) == (3, 2, 1)
    assert result["precision"] == 3 / 5 and result["recall"] == 3 / 4
    assert result["f1"] == 2 * 3 / (2 * 3 + 2 + 1)


def test_perfect_prediction():
    items = [("x", 0, 5), ("y", 1, 2)]
    assert benchmark_metrics.score(items, list(reversed(items))) == dict(
        tp=2, fp=0, fn=0, precision=1.0, recall=1.0, f1=1.0)


def test_disjoint_prediction():
    result = benchmark_metrics.score([("a",)], [("b",)])
    assert result == dict(tp=0, fp=1, fn=1, precision=0.0, recall=0.0, f1=0.0)


def test_both_empty_gives_none_metrics():
    assert benchmark_metrics.score([], []) == dict(tp=0, fp=0, fn=0, precision=None, recall=None, f1=None)


def test_empty_prediction_only_precision_is_none():
    result = benchmark_metrics.score([("a",), ("b",)], [])
    assert result == dict(tp=0, fp=0, fn=2, precision=None, recall=0.0, f1=0.0)


def test_empty_expected_only_recall_is_none():
    result = benchmark_metrics.score([], [("a",), ("a",), ("b",)])
    assert result == dict(tp=0, fp=3, fn=0, precision=0.0, recall=None, f1=0.0)


def test_repeated_tuples_count_by_multiplicity():
    assert benchmark_metrics.score([("a",)] * 3, [("a",)]) == dict(
        tp=1, fp=0, fn=2, precision=1.0, recall=1 / 3, f1=2 / 4)
    assert benchmark_metrics.score([("a",)], [("a",)] * 3) == dict(
        tp=1, fp=2, fn=0, precision=1 / 3, recall=1.0, f1=2 / 4)


def test_values_are_unrounded_and_typed():
    result = benchmark_metrics.score([("a",)] * 3, [("a",)] * 2 + [("b",)] * 5)
    assert (result["tp"], result["fp"], result["fn"]) == (2, 5, 1)
    assert result["precision"] == 2 / 7 and result["recall"] == 2 / 3
    assert result["f1"] == 4 / (4 + 5 + 1)
    assert 0.2857142857142857 == result["precision"]
    assert all(type(result[k]) is int for k in ("tp", "fp", "fn"))


def test_order_independent_and_mixed_tuple_types():
    expected = [("c", 1, "x", 2, 3), ("c", 1, "x", 2, 4), ("d", 1, "x", 2, ("s1", "s2"))]
    predicted = [("d", 1, "x", 2, ("s1", "s2")), ("c", 1, "x", 2, 3)]
    assert benchmark_metrics.score(expected, predicted) == benchmark_metrics.score(
        list(reversed(expected)), list(reversed(predicted)))
    assert benchmark_metrics.score(expected, predicted)["tp"] == 2


def test_perturbed_label_lowers_scores_exactly():
    base = [("c1", "p1", 0, 5, "Fire", "CAUSES", "smoke"), ("c1", "p2", 0, 7, "Dawn", "PRECEDES", "noon")]
    perturbed = [base[0], base[1][:2] + (1,) + base[1][3:]]
    result = benchmark_metrics.score(base, perturbed)
    assert (result["tp"], result["fp"], result["fn"]) == (1, 1, 1)
    assert result["precision"] == 0.5 and result["recall"] == 0.5 and result["f1"] == 0.5


def test_inputs_are_not_mutated():
    expected, predicted = [("a",), ("b",), ("a",)], [("b",), ("c",)]
    before = copy.deepcopy((expected, predicted))
    benchmark_metrics.score(expected, predicted)
    assert (expected, predicted) == before
