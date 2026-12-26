"""Apply reviewer votes and corrections to extracted records."""

import json

from . import corpus, judgments, terminology


_TRIPLE_FIELDS = ("subject", "relation", "object")
_CORRECTION_RELATIONS = ("PRECEDES", "CAUSES", "PART_OF", "DEPENDS_ON", "IS_DISTINCT_FROM")


def _corrected_triple(vote):
    correction = vote["correction"]
    if vote["decision"] != "confirm":
        raise ValueError("Only confirmations may include a correction")
    if not isinstance(correction, dict) or correction.keys() != set(_TRIPLE_FIELDS):
        raise ValueError("Correction must contain exactly subject, relation and object")

    subject, relation, obj = (correction[field] for field in _TRIPLE_FIELDS)
    if relation not in _CORRECTION_RELATIONS:
        raise ValueError("Invalid correction relation")
    for argument in (subject, obj):
        if not isinstance(argument, str) or not argument.strip() or argument not in vote["quote"]:
            raise ValueError("Correction arguments must be nonblank verbatim substrings of the quote")
    if subject == obj or terminology.resolve(subject) == terminology.resolve(obj):
        raise ValueError("Correction arguments must identify distinct entities")
    return subject, relation, obj


def apply(records, votes):
    """Return records with reviews, status, school and effective triple."""
    if not isinstance(records, list) or not isinstance(votes, list):
        raise ValueError("Records and votes must be lists")
    for record in records:
        if not isinstance(record, dict) or any(
            not isinstance(record.get(field), str) for field in ("id", "quote", "decision")
        ):
            raise ValueError("Each record must have a string id, quote and decision")
        if record["decision"] == "accept" and any(
            not isinstance(record.get(field), str) for field in _TRIPLE_FIELDS
        ):
            raise ValueError("Accepted records must have a string subject, relation and object")

    result = judgments.reviewed(records, votes)
    for record in result:
        record["effective"] = None
        if not record["reviews"]:
            continue

        original = tuple(record[field] for field in _TRIPLE_FIELDS)
        confirmed_triples = set()
        for vote in record["reviews"]:
            if "correction" in vote:
                confirmed_triples.add(_corrected_triple(vote))
            elif vote["decision"] == "confirm":
                confirmed_triples.add(original)

        if record["review_status"] != "confirmed":
            continue
        if len(confirmed_triples) > 1:
            record["review_status"] = "disputed"
            continue

        (triple,) = confirmed_triples
        effective_id = record["id"]
        if triple != original:
            payload = json.dumps([effective_id, *triple], ensure_ascii=False, separators=(",", ":"))
            effective_id = corpus.digest(payload.encode("utf-8"))
        record["effective"] = dict(zip(_TRIPLE_FIELDS, triple), id=effective_id)

    return result
