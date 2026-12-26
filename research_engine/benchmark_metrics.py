"""Multiset precision, recall and F1 scoring."""

from collections import Counter


def score(expected, predicted):
    """Return tp, fp, fn, precision, recall and f1 for two tuple lists."""
    expected_counter = Counter(expected)
    predicted_counter = Counter(predicted)

    # True positives: multiset intersection
    tp = sum((expected_counter & predicted_counter).values())

    # False positives: items in predicted but not enough in expected
    # = len(predicted) - tp
    fp = len(predicted) - tp

    # False negatives: items in expected but not enough in predicted
    # = len(expected) - tp
    fn = len(expected) - tp

    # Calculate metrics with None for zero denominators
    precision = tp / (tp + fp) if (tp + fp) > 0 else None
    recall = tp / (tp + fn) if (tp + fn) > 0 else None
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else None

    return dict(tp=tp, fp=fp, fn=fn, precision=precision, recall=recall, f1=f1)
