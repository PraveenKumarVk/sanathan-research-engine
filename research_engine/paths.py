"""Derive three-step temporal and causal paths from confirmed graph edges."""

from collections import defaultdict

_PATH_RELATIONS = {"PRECEDES": "PRECEDES", "CAUSES": "CAUSAL_PATH"}


def three(edges):
    """Return deduplicated three-step proofs sorted by steps."""
    by_subject = defaultdict(list)
    for edge in edges:
        school = edge["school"]
        relation = edge["relation"]
        if edge["review_status"] != "confirmed" or not school.strip() or relation not in _PATH_RELATIONS:
            continue
        key = (edge["source_id"], school, relation, edge["subject"])
        by_subject[key].append(edge)

    proofs = {}
    for (source_id, school, relation, subject), starters in by_subject.items():
        scope = (source_id, school, relation)
        for first in starters:
            first_object = first["object"]
            for second in by_subject.get((*scope, first_object), ()):
                second_object = second["object"]
                for third in by_subject.get((*scope, second_object), ()):
                    end = third["object"]
                    if len({subject, first_object, second_object, end}) != 4:
                        continue
                    passages = [first["passage_id"], second["passage_id"], third["passage_id"]]
                    if len(set(passages)) != 3:
                        continue
                    steps = (first["id"], second["id"], third["id"])
                    proofs[steps] = {
                        "source_id": source_id,
                        "school": school,
                        "subject": subject,
                        "relation": _PATH_RELATIONS[relation],
                        "object": end,
                        "steps": list(steps),
                        "passages": passages,
                    }

    return [proofs[steps] for steps in sorted(proofs)]
