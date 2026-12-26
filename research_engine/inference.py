"""Derive restricted multi-step proofs from confirmed, school-attributed edges."""

_RELATIONS = {"PRECEDES", "CAUSES", "PART_OF", "DEPENDS_ON", "IS_DISTINCT_FROM"}
_COMPOSITIONS = {
    ("PRECEDES", "PRECEDES"): "PRECEDES",
    ("CAUSES", "PRECEDES"): "CAUSE_THEN_ORDER",
    ("PART_OF", "CAUSES"): "PART_OF_CAUSE",
}


def derive(edges):
    """Return direct and permitted two-step proofs sorted by edge IDs."""
    by_id = {}
    for edge in edges:
        edge_id = edge["id"]
        if edge["relation"] not in _RELATIONS:
            raise ValueError(f"Unknown relation for edge {edge_id!r}: {edge['relation']!r}")
        if edge_id in by_id and by_id[edge_id] != edge:
            raise ValueError(f"Conflicting bodies for edge {edge_id!r}")
        by_id[edge_id] = edge

    confirmed = []
    by_subject = {}
    for edge in by_id.values():
        if edge["review_status"] != "confirmed" or not edge["school"].strip():
            continue
        confirmed.append(edge)
        key = (edge["source_id"], edge["school"], edge["subject"])
        by_subject.setdefault(key, []).append(edge)

    proofs = {}
    for first in confirmed:
        direct = {
            "source_id": first["source_id"],
            "school": first["school"],
            "subject": first["subject"],
            "relation": first["relation"],
            "object": first["object"],
            "steps": [first["id"]],
            "passages": [first["passage_id"]],
        }
        proofs[(first["id"],)] = direct

        key = (first["source_id"], first["school"], first["object"])
        for second in by_subject.get(key, ()):
            relation = _COMPOSITIONS.get((first["relation"], second["relation"]))
            if relation is None or first["passage_id"] == second["passage_id"]:
                continue
            if len({first["subject"], first["object"], second["object"]}) != 3:
                continue
            steps = (first["id"], second["id"])
            proofs[steps] = {
                **direct,
                "relation": relation,
                "object": second["object"],
                "steps": list(steps),
                "passages": [first["passage_id"], second["passage_id"]],
            }

    return [proofs[steps] for steps in sorted(proofs)]
