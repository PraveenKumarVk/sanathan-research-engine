"""Attributed manual annotations of temporal propositions."""
from .research import fingerprint


def annotate(row, entry, verifier):
    """Build a confirmed proposition record from a manual annotation entry.

    Args:
        row: dict with keys id, text, and other metadata.
        entry: dict with keys passage_id, quote, start, subject, object, school, reviewer,
               version, note, and relation='PRECEDES'.
        verifier: object with check(row, quote) method.

    Returns:
        dict with proposition fields, id, checks, reviews, and review_status.

    Raises:
        ValueError: on any validation failure.
    """
    # Validate entry is a dict
    if not isinstance(entry, dict):
        raise ValueError("Entry must be a dict")

    # Validate required string fields are nonblank
    required_fields = ["passage_id", "quote", "subject", "object", "school", "reviewer", "version", "note"]
    for field in required_fields:
        if field not in entry:
            raise ValueError(f"Missing required field: {field}")
        value = entry[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Field {field} must be a nonblank string")

    # Validate relation is exactly 'PRECEDES'
    if entry.get("relation") != "PRECEDES":
        raise ValueError("Relation must be exactly 'PRECEDES'")

    # Validate row id matches entry passage_id
    if not isinstance(row, dict) or row.get("id") != entry["passage_id"]:
        raise ValueError("Entry passage_id must match row id")

    # Validate start is a nonnegative exact int
    start = entry.get("start")
    if type(start) is not int or start < 0:
        raise ValueError("Start must be a nonnegative exact integer")

    # Validate text slice equals quote
    quote = entry["quote"]
    end = start + len(quote)
    text = row.get("text")
    if not isinstance(text, str) or text[start:end] != quote:
        raise ValueError("Text slice at start must equal quote")

    # Validate both arguments occur verbatim inside quote and are distinct
    if entry["subject"] not in quote or entry["object"] not in quote:
        raise ValueError("Both subject and object must occur verbatim inside quote")
    if entry["subject"] == entry["object"]:
        raise ValueError("Subject and object must be distinct")

    # Build pre-ID record
    pre_id = dict(
        version=1,
        rule_id="manual",
        rule_version=1,
        passage_id=entry["passage_id"],
        reference=row.get("reference"),
        source_id=row.get("source_id"),
        edition=row.get("edition"),
        attribution=row.get("translator"),
        quote=quote,
        start=start,
        end=end,
        subject=entry["subject"],
        relation="PRECEDES",
        object=entry["object"],
        polarity="positive",
        modality="asserted",
        decision="accept",
        reason="Attributed annotation",
    )

    # Compute id
    record_id = fingerprint(pre_id)

    # Attach checks
    checks = verifier.check(row, quote)

    # Build reviews
    reviews = [dict(entry, decision="confirm", proposition_id=record_id)]

    # Build final record
    record = dict(pre_id, id=record_id, checks=checks, reviews=reviews, review_status="confirmed")

    return record
