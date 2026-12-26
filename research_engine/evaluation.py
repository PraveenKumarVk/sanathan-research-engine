_PACKET_FIELDS = (
    "id", "quote", "source_id", "passage_id", "reference", "edition",
    "attribution", "subject", "relation", "object",
)


def packet(records, heldout):
    """Return the blind evaluation packet in held-out order."""
    if not isinstance(heldout, list):
        raise ValueError("Held-out ids must be a list")

    records_by_id = {record["id"]: record for record in records}
    seen = set()
    items = []
    for record_id in heldout:
        if not isinstance(record_id, str) or record_id not in records_by_id:
            raise ValueError(f"Unknown record id {record_id!r}")
        if record_id in seen:
            raise ValueError(f"Duplicate held-out id {record_id!r}")
        record = records_by_id[record_id]
        if record.get("reviews"):
            raise ValueError(f"Record {record_id!r} already has reviews")
        seen.add(record_id)
        items.append({field: record[field] for field in _PACKET_FIELDS})
    return items


def score(records, heldout, ratings):
    """Score accepted records against the two reviewers' judgments."""
    items = packet(records, heldout)
    labels_by_id = {item["id"]: {} for item in items}
    for rating in ratings:
        if not isinstance(rating, dict):
            raise ValueError("Rating must be a dict")

        record_id = rating.get("id")
        reviewer = rating.get("reviewer")
        note = rating.get("note")
        label = rating.get("label")
        if not isinstance(record_id, str) or record_id not in labels_by_id:
            raise ValueError(f"Rating id {record_id!r} is outside the packet")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("Rating reviewer must be a nonblank string")
        if not isinstance(note, str) or not note.strip():
            raise ValueError("Rating note must be a nonblank string")
        if not isinstance(label, str) or label not in ("valid", "invalid", "unsure"):
            raise ValueError("Rating label must be valid, invalid or unsure")

        reviewer = reviewer.strip()
        labels = labels_by_id[record_id]
        if reviewer in labels:
            raise ValueError(f"Duplicate reviewer for record {record_id!r}")
        labels[reviewer] = label

    accepted = {record["id"] for record in records if record["decision"] == "accept"}
    reviewer_pair = None
    agreements = excluded = tp = fp = fn = 0
    for record_id, labels in labels_by_id.items():
        if len(labels) != 2 or (reviewer_pair is not None and labels.keys() != reviewer_pair):
            raise ValueError("The same two reviewers must rate every packet item")
        reviewer_pair = labels.keys()

        first, second = labels.values()
        if first == second:
            agreements += 1

        if first != second or first == "unsure":
            excluded += 1
        elif first == "valid":
            if record_id in accepted:
                tp += 1
            else:
                fn += 1
        elif record_id in accepted:
            fp += 1

    return dict(
        total=len(items),
        agreements=agreements,
        excluded=excluded,
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
    )
