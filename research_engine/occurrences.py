"""Project verified relation records onto distinct source spans."""

from collections import defaultdict
from copy import deepcopy


_PROVENANCE = ("source_id", "edition", "work", "translator")
_DECISION_FIELDS = ("decision", "subject", "relation", "object", "speaker", "modality")
_OCCURRENCE_FIELDS = ("id", "passage_id", "start", "end")


def _position(source, first_line, offset):
    line = first_line + source.count("\n", 0, offset)
    column = offset - source.rfind("\n", 0, offset) - 1
    return line, column


def _source_key(record, passages, verifier):
    row = passages.get(record.get("passage_id"))
    if row is None or not isinstance(row.get("text"), str):
        return None

    text = row["text"]
    quote = record.get("quote")
    start, end = record.get("start"), record.get("end")
    if (type(start) is not int or type(end) is not int
            or not 0 <= start <= end <= len(text) or text[start:end] != quote):
        raise ValueError(f"Quotation offsets do not match passage {record['passage_id']}")

    provenance = tuple(row.get(field) for field in _PROVENANCE)
    first, last = row.get("line_start"), row.get("line_end")
    checks = record.get("checks") or {}
    digest = checks.get("source_sha256")
    if (not all(isinstance(value, str) and value.strip() for value in (*provenance, digest))
            or type(first) is not int or type(last) is not int or not 1 <= first <= last
            or checks.get("transcription_match") is not True or not quote.strip()):
        return None

    source_id = provenance[0]
    try:
        verified = verifier.check(row, quote)
    except FileNotFoundError:
        return None
    except ValueError:
        # The verifier can load a source before rejecting an out-of-range passage.
        lines = verifier.sources.get(source_id)
        if lines is not None and last > len(lines):
            return None
        raise

    lines = verifier.sources.get(source_id)
    if (lines is None or last > len(lines) or verified.get("transcription_match") is not True
            or verified.get("source_sha256") != digest):
        return None
    source = "\n".join(lines[first - 1:last])
    if source.strip() != text:
        return None
    leading = len(source) - len(source.lstrip())
    return (*provenance, digest, _position(source, first, leading + start),
            _position(source, first, leading + end))


def _conflicts(records, aliases):
    decision = tuple(records[0].get(field) for field in _DECISION_FIELDS)
    if any(tuple(record.get(field) for field in _DECISION_FIELDS) != decision for record in records[1:]):
        return True

    antecedents = set()
    for record in records:
        previous_id = (record.get("link") or {}).get("previous_id")
        if previous_id is not None:
            antecedents.add(aliases.get(previous_id, previous_id))
    return len(antecedents) > 1


def collapse(records, passages, verifier):
    """Collapse matching source spans while retaining each passage's evidence offsets."""
    groups = defaultdict(list)
    for index, record in enumerate(records):
        key = _source_key(record, passages, verifier)
        if key is not None:
            groups[key].append(index)

    aliases = {}
    duplicates = {}
    removed = set()
    for indices in groups.values():
        if len(indices) < 2:
            continue
        indices.sort(key=lambda index: (records[index]["passage_id"], records[index]["id"]))
        representative, *others = indices
        duplicates[representative] = [records[index] for index in indices]
        removed.update(others)
        aliases.update((records[index]["id"], records[representative]["id"]) for index in others)

    result = []
    for index, record in enumerate(records):
        if index in removed:
            continue
        projected = deepcopy(record)
        members = duplicates.get(index)
        if members:
            projected["occurrences"] = [
                {field: member[field] for field in _OCCURRENCE_FIELDS} for member in members
            ]
            if _conflicts(members, aliases):
                projected.update(
                    decision="defer", subject=None, object=None, polarity="unknown",
                    reason="Overlapping passages give conflicting interpretations of this source span.",
                )
                projected.pop("link", None)

        link = projected.get("link")
        if link and link.get("previous_id") in aliases:
            link["previous_id"] = aliases[link["previous_id"]]
        result.append(projected)
    return result
