"""Attach reviewer votes to extracted relation records."""
from copy import deepcopy


def reviewed(records, votes):
    """Return deep-copied records with reviews, school and review status."""
    result = deepcopy(list(records))
    record_map = {record["id"]: record for record in result}
    reviews_by_id = {}
    schools_by_id = {}
    seen_reviewers = set()

    for vote in votes:
        if not isinstance(vote, dict):
            raise ValueError("Vote must be a dict")

        for field in ("id", "quote", "reviewer", "school", "decision"):
            value = vote.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Vote field {field} must be a nonblank string")

        record_id = vote["id"]
        record = record_map.get(record_id)
        if record is None or record["decision"] != "accept":
            raise ValueError(f"No accepted record with id {record_id!r}")
        if vote["quote"] != record["quote"]:
            raise ValueError("Vote quote does not match record quote")
        if vote["decision"] not in ("confirm", "reject"):
            raise ValueError(f"Invalid decision: {vote['decision']!r}")

        reviewer_key = (record_id, vote["reviewer"].strip())
        if reviewer_key in seen_reviewers:
            raise ValueError(f"Duplicate reviewer for record {record_id}")
        seen_reviewers.add(reviewer_key)

        school = vote["school"].strip()
        if schools_by_id.setdefault(record_id, school) != school:
            raise ValueError(f"Conflicting schools for record {record_id}")
        reviews_by_id.setdefault(record_id, []).append(deepcopy(vote))

    status_by_decisions = {
        frozenset(): "unreviewed",
        frozenset({"confirm"}): "confirmed",
        frozenset({"reject"}): "rejected",
        frozenset({"confirm", "reject"}): "disputed",
    }
    for record in result:
        record_id = record["id"]
        reviews = sorted(reviews_by_id.get(record_id, []), key=lambda vote: vote["reviewer"])
        record["reviews"] = reviews
        record["school"] = schools_by_id.get(record_id, "")
        record["review_status"] = status_by_decisions[frozenset(vote["decision"] for vote in reviews)]

    return result
