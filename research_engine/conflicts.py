"""Potential conflicts between derived proofs."""
from typing import Any


def conflicts(proofs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find potential conflicts between proofs.

    A conflict occurs when two proofs in the same scope (source_id, school)
    assert opposite relations between the same subject and object.

    Args:
        proofs: List of proof dicts with keys: source_id, school, subject, object,
                rule, premises. Empty school means unknown and is skipped.

    Returns:
        List of dicts with keys: forward, reverse, status='potential conflict'.
        forward is the proof whose subject sorts first alphabetically.
        Returns empty list if no conflicts found.
    """
    if not proofs:
        return []

    # Build dict keyed by (source_id, school, subject, object)
    # Skip proofs with empty school
    index: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for p in proofs:
        school = p.get("school", "")
        if not school:
            continue
        key = (p["source_id"], school, p["subject"], p["object"])
        index[key] = p

    conflicts_list: list[dict[str, Any]] = []

    # Iterate sorted keys
    for key in sorted(index.keys()):
        source_id, school, subject, obj = key
        proof1 = index[key]

        # Only consider if subject < object
        if subject >= obj:
            continue

        # Look for reversed endpoint in same scope
        reverse_key = (source_id, school, obj, subject)
        if reverse_key in index:
            proof2 = index[reverse_key]
            conflicts_list.append({
                "forward": proof1,
                "reverse": proof2,
                "status": "potential conflict"
            })

    return conflicts_list
