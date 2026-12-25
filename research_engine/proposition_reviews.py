"""Apply attributed reviews to proposition candidates."""


def apply_reviews(entries, question, propositions):
    """Return updated copies of propositions with matching reviews applied."""
    records = []
    by_id = {}
    for proposition in propositions:
        record = dict(proposition, checks=dict(proposition["checks"]),
                      review_status="unreviewed", reviews=[])
        records.append(record)
        by_id[record["id"]] = record

    required_fields = ("proposition_id", "passage_id", "quote", "decision",
                       "reviewer", "version", "note")
    statuses = {"confirm": "confirmed", "reject": "rejected"}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each review entry must be a dict")
        if entry.get("kind") != "proposition":
            raise ValueError("Review kind must be 'proposition'")
        entry_question = entry.get("question")
        if not isinstance(entry_question, str) or not entry_question.strip():
            raise ValueError("Review question must be a nonblank string")
        if entry_question != question:
            continue

        for field in required_fields:
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Review {field} must be a nonblank string")

        decision = entry["decision"]
        if decision not in statuses:
            raise ValueError(f"Review decision must be 'confirm' or 'reject', got {decision!r}")
        proposition_id = entry["proposition_id"]
        record = by_id.get(proposition_id)
        if record is None:
            raise ValueError(f"Unknown proposition_id {proposition_id!r}")
        if record["decision"] != "accept":
            raise ValueError(f"Proposition {proposition_id!r} must have decision 'accept' to be reviewed")
        for field in ("passage_id", "quote"):
            if entry[field] != record[field]:
                raise ValueError(f"Review {field} does not match proposition {proposition_id!r}")

        record["reviews"].append(dict(entry))
        status = statuses[decision]
        record["review_status"] = (
            status if record["review_status"] in ("unreviewed", status) else "disputed"
        )

    return records
