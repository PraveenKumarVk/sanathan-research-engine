"""Measure knowledge graph edges and coverage."""
from collections import Counter

from .terminology import resolve


def _coverage(eligible, records):
    matched = set()
    accepted = set()
    reviewed = set()
    confirmed = set()
    relations = Counter()
    for record in records:
        passage_id = record["passage_id"]
        matched.add(passage_id)
        if record["decision"] == "accept":
            accepted.add(passage_id)
        if record["reviews"]:
            reviewed.add(passage_id)
        effective = record["effective"]
        if effective is not None:
            confirmed.add(passage_id)
            relations[effective["relation"]] += 1

    return dict(
        eligible=eligible,
        matched=len(matched),
        accepted=len(accepted),
        reviewed=len(reviewed),
        confirmed=len(confirmed),
        fraction=len(confirmed) / eligible if eligible else None,
        relations=dict(relations),
    )


def measure(passages, records, scanned):
    """Return resolved edges and passage coverage for adjudicated records."""
    if type(scanned) is not int or scanned < len(passages):
        raise ValueError("scanned must be an integer at least as large as the eligible passage count")

    eligible_by_source = Counter(passage["source_id"] for passage in passages.values())
    records_by_source = {source_id: [] for source_id in eligible_by_source}
    edges = []
    for record in records:
        source_id = record["source_id"]
        records_by_source[source_id].append(record)
        effective = record["effective"]
        if effective is not None:
            edges.append(dict(
                id=effective["id"],
                relation=effective["relation"],
                original_id=record["id"],
                source_id=source_id,
                passage_id=record["passage_id"],
                school=record["school"],
                review_status=record["review_status"],
                subject=resolve(effective["subject"]),
                object=resolve(effective["object"]),
            ))

    return dict(edges=edges, coverage=dict(
        scanned=scanned,
        skipped=scanned - len(passages),
        total=_coverage(len(passages), records),
        by_source={
            source_id: _coverage(eligible, records_by_source[source_id])
            for source_id, eligible in eligible_by_source.items()
        },
    ))
