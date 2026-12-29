"""Summarize field evaluation metrics by work and relation."""

from .evaluation import score


def summarize(records, heldout, ratings, missed):
    """Score held-out records and count agreed omissions as false negatives."""
    score(records, heldout, ratings)

    records_by_id = {record["id"]: record for record in records}
    selected = [records_by_id[record_id] for record_id in heldout]

    if not isinstance(missed, list):
        raise ValueError("Missed items must be a list")

    seen_missed_ids = set()
    for row in missed:
        if not isinstance(row, dict) or row.keys() != {"id", "work", "relation"}:
            raise ValueError("Each missed item must be a dict with exactly id, work and relation")
        if not all(isinstance(value, str) and value.strip() for value in row.values()):
            raise ValueError("Missed id, work and relation must be nonblank strings")
        record_id = row["id"]
        if record_id in seen_missed_ids:
            raise ValueError(f"Duplicate missed id {record_id!r}")
        if record_id in records_by_id:
            raise ValueError(f"Missed id {record_id!r} already exists in records")
        seen_missed_ids.add(record_id)

    def tally(group_records, group_misses):
        group_ids = [record["id"] for record in group_records]
        group_id_set = set(group_ids)
        group_ratings = [rating for rating in ratings if rating["id"] in group_id_set]
        result = score(group_records, group_ids, group_ratings)
        result["abstentions"] = sum(record["decision"] == "defer" for record in group_records)
        result["unsure"] = len({rating["id"] for rating in group_ratings if rating["label"] == "unsure"})
        result["missed"] = len(group_misses)
        result["fn"] += result["missed"]
        valid_count = result["tp"] + result["fn"]
        result["recall"] = result["tp"] / valid_count if valid_count else None
        return result

    def group_by(field):
        values = {row[field] for row in selected} | {row[field] for row in missed}
        return {
            value: tally(
                [record for record in selected if record[field] == value],
                [row for row in missed if row[field] == value],
            )
            for value in sorted(values)
        }

    return dict(overall=tally(selected, missed), by_relation=group_by("relation"), by_work=group_by("work"))
