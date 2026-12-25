"""Recurring concepts and relations across works."""


def patterns(snapshot):
    """Build a dict from tuple keys to sets of (work, passage_id) and return recurring patterns.

    Args:
        snapshot: dict with keys 'claims', 'mentions', 'history', 'passages'.
                  claims: list of dicts with id, subject, object, relation, work, passage_id, ...
                  mentions: list of dicts with concept, work, passage_id, ...
                  history: list of edge versions (ignored).
                  passages: dict mapping passage_id to full passage (ignored).

    Returns:
        list of dicts with keys 'key', 'works', 'passages' for patterns appearing in >=2 works.
        Each pattern key is a list:
          - for mentions: ["concept", concept_value]
          - for claims: ["relation", subject, relation, object]
        'works' is sorted list of unique works.
        'passages' is sorted list of unique passage IDs.
        Returns [] if no recurrence found.
    """
    # Build mapping from key -> set of (work, passage_id)
    key_to_entries = {}

    # Process claims
    for claim in snapshot.get("claims", []):
        subject = claim.get("subject")
        obj = claim.get("object")
        relation = claim.get("relation")
        work = claim.get("work")
        passage_id = claim.get("passage_id")

        if subject is None or obj is None or relation is None or work is None or passage_id is None:
            continue

        key = ("relation", subject, relation, obj)
        entry = (work, passage_id)
        key_to_entries.setdefault(key, set()).add(entry)

    # Process mentions
    for mention in snapshot.get("mentions", []):
        concept = mention.get("concept")
        work = mention.get("work")
        passage_id = mention.get("passage_id")

        if concept is None or work is None or passage_id is None:
            continue

        key = ("concept", concept)
        entry = (work, passage_id)
        key_to_entries.setdefault(key, set()).add(entry)

    # Ignore history and passages as per spec

    # Filter keys with >=2 works
    result = []
    for key, entries in key_to_entries.items():
        works = set()
        passages = set()
        for work, passage_id in entries:
            works.add(work)
            passages.add(passage_id)

        if len(works) >= 2:
            result.append({
                "key": list(key),
                "works": sorted(works),
                "passages": sorted(passages)
            })

    # Sort result by key for deterministic output
    result.sort(key=lambda x: x["key"])
    return result
