def questions(proofs, limit=10):
    """Return up to limit ranked research questions generated from proofs."""
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a non-negative integer")
    if limit == 0:
        return []

    groups = {}
    for p in proofs:
        key = (p["source_id"], p["school"], p["subject"], p["relation"], p["object"])
        if key not in groups:
            groups[key] = set()
        groups[key].update(p["passages"])

    multi_relations = {"CAUSE_THEN_ORDER", "PART_OF_CAUSE"}

    def sort_key(item):
        key, passages = item
        return (key[3] not in multi_relations, -len(passages), key)

    sorted_groups = sorted(groups.items(), key=sort_key)
    result = []
    for (source_id, school, subject, relation, object_), passages in sorted_groups:
        if len(result) >= limit:
            break
        result.append({
            "source_id": source_id,
            "school": school,
            "subject": subject,
            "relation": relation,
            "object": object_,
            "passages": sorted(passages),
            "question": f"What evidence challenges {subject} {relation} {object_} in {source_id} ({school})?"
        })

    return result
