"""Attributed human reviews of extracted origin meanings."""
import hashlib
import json
import re
from copy import deepcopy


def apply(entries, question, records):
    """Apply origin reviews to records and return aligned rows.

    Args:
        entries: List of review dicts. Each must be a dict with kind='origin',
                 a nonblank string question, and required string fields:
                 meaning_id, passage_id, quote, reviewer, version, note, decision.
                 decision must be 'confirm' or 'reject'.
        question: The question string to match against entries.
        records: List of record dicts. Each must have a 'meaning_id' field.

    Returns:
        List of dicts with keys: meaning_id, review_status, reviews.
        review_status is 'unreviewed', 'confirmed', 'rejected', or 'disputed'.
        reviews is a list of deep copies of matching entries.

    Raises:
        ValueError: If any entry is invalid.
    """
    # Create aligned rows for all records first; entries are still validated
    # when there are no records, so a review for this question is invalid.
    aligned = []
    for record in records:
        # Compute meaning_id from the documented field order
        fields = [
            record.get("passage_id"),
            record.get("start"),
            record.get("end"),
            record.get("quote"),
            record.get("kind"),
            record.get("origin"),
            record.get("predicate"),
            record.get("result"),
            record.get("speaker"),
            record.get("flags")
        ]
        meaning_id = hashlib.sha256(
            json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        aligned.append({
            "meaning_id": meaning_id,
            "review_status": "unreviewed",
            "reviews": []
        })

    # Index records by meaning_id for quick lookup
    record_index = {}
    for i, record in enumerate(records):
        fields = [
            record.get("passage_id"),
            record.get("start"),
            record.get("end"),
            record.get("quote"),
            record.get("kind"),
            record.get("origin"),
            record.get("predicate"),
            record.get("result"),
            record.get("speaker"),
            record.get("flags")
        ]
        meaning_id = hashlib.sha256(
            json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        record_index[meaning_id] = i

    # Process each entry
    for entry in entries:
        # Validate entry is a dict
        if not isinstance(entry, dict):
            raise ValueError("Invalid origin review")

        # Check kind first
        if entry.get("kind") != "origin":
            raise ValueError("Invalid origin review")

        # Check question first - if it doesn't match, skip validation
        if not isinstance(entry.get("question"), str) or not entry["question"].strip():
            raise ValueError("Invalid origin review")
        
        if entry["question"] != question:
            continue

        # Check required string fields
        required_fields = ["meaning_id", "passage_id", "quote", "reviewer", "version", "note", "decision"]
        for field in required_fields:
            if field not in entry:
                raise ValueError("Invalid origin review")
            value = entry[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Invalid origin review")

        # Validate decision
        if entry["decision"] not in ("confirm", "reject"):
            raise ValueError("Invalid origin review")

        # Validate meaning_id format (lowercase hex)
        if not isinstance(entry["meaning_id"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["meaning_id"]):
            raise ValueError("Invalid origin review")

        # Find matching record
        record_idx = record_index.get(entry["meaning_id"])
        if record_idx is None:
            raise ValueError("Invalid origin review")

        # Check exact passage_id and quote match
        if entry["passage_id"] != records[record_idx]["passage_id"]:
            raise ValueError("Invalid origin review")
        if entry["quote"] != records[record_idx]["quote"]:
            raise ValueError("Invalid origin review")

        # Check for duplicate (meaning_id, reviewer, version) within this question
        key = (entry["meaning_id"], entry["reviewer"], entry["version"])
        for review in aligned[record_idx]["reviews"]:
            if (review["meaning_id"] == entry["meaning_id"] and
                review["reviewer"] == entry["reviewer"] and
                review["version"] == entry["version"]):
                raise ValueError("Invalid origin review")

        # Append deep copy of entry
        review_copy = deepcopy(entry)
        aligned[record_idx]["reviews"].append(review_copy)

        # Update review status
        decisions = [r["decision"] for r in aligned[record_idx]["reviews"]]
        if "confirm" in decisions and "reject" in decisions:
            aligned[record_idx]["review_status"] = "disputed"
        elif "confirm" in decisions:
            aligned[record_idx]["review_status"] = "confirmed"
        elif "reject" in decisions:
            aligned[record_idx]["review_status"] = "rejected"

    return aligned
