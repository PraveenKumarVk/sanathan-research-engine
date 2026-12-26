"""Blind evaluation packet and scoring by relation."""

from .evaluation import packet, score


def report(records, heldout, ratings=None) -> dict:
    """Return the blind packet and optional overall and per-relation scores."""
    items = packet(records, heldout)
    selected_passages = {item["passage_id"] for item in items}
    for record in records:
        if record.get("reviews") and record["passage_id"] in selected_passages:
            raise ValueError(f"Record {record['id']!r} already has reviews")

    if ratings is None:
        return dict(packet=items, overall=None, by_relation=None)

    overall = score(records, heldout, ratings)
    ids_by_relation = {}
    for item in items:
        ids_by_relation.setdefault(item["relation"], []).append(item["id"])

    by_relation = {}
    for relation, relation_ids in sorted(ids_by_relation.items()):
        selected_ids = set(relation_ids)
        relation_ratings = [rating for rating in ratings if rating["id"] in selected_ids]
        by_relation[relation] = score(records, relation_ids, relation_ratings)

    return dict(packet=items, overall=overall, by_relation=by_relation)
