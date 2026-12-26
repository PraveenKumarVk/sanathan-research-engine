def assess(proofs, source_id, school, subject, relation, object):
    """Return support, alternatives and status for one directed hypothesis."""
    valid_relations = {"PRECEDES", "CAUSES", "PART_OF", "CAUSE_THEN_ORDER", "PART_OF_CAUSE", "DEPENDS_ON", "IS_DISTINCT_FROM", "CAUSAL_PATH"}

    if not isinstance(source_id, str) or source_id.strip() == "":
        raise ValueError("source_id must be a nonblank string")
    if not isinstance(school, str) or school.strip() == "":
        raise ValueError("school must be a nonblank string")
    if not isinstance(subject, str) or subject.strip() == "":
        raise ValueError("subject must be a nonblank string")
    if not isinstance(object, str) or object.strip() == "":
        raise ValueError("object must be a nonblank string")
    if not isinstance(relation, str) or relation.strip() == "":
        raise ValueError("relation must be a nonblank string")
    if relation not in valid_relations:
        raise ValueError(f"relation must be one of {valid_relations}")

    if subject == object:
        raise ValueError("subject and object must be distinct")

    support = []
    alternatives = []

    for p in proofs:
        if (p.get("source_id") == source_id and
            p.get("school") == school and
            p.get("subject") == subject and
            p.get("relation") == relation and
            p.get("object") == object):
            support.append(p)
        elif (p.get("source_id") == source_id and
              p.get("school") == school and
              p.get("subject") == object and
              p.get("relation") == relation and
              p.get("object") == subject):
            alternatives.append(p)

    if relation == "PRECEDES":
        if support and alternatives:
            status = "contested"
        elif alternatives:
            status = "counterevidence"
        elif support:
            status = "supported"
        else:
            status = "unresolved"
    else:
        if support:
            status = "supported"
        else:
            status = "unresolved"

    return {"support": support, "alternatives": alternatives, "status": status}
