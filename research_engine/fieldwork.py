"""Extract verified clause-level relations and link adjacent sentence evidence."""

import json
from collections import defaultdict
from string import whitespace

from . import continuity, coordination, editorial, propositions as p, speech
from .clause import _EDITORIAL, _OBJECTION, _coordinated_origins, _parse_versioned, parse
from .corpus import digest
from .relations import _record
from .terminology import resolve


_PROVENANCE = ("source_id", "work", "edition", "translator")
_QUOTE_MARKS = "".join(p._QUOTE_PAIRS) + "".join(p._QUOTE_PAIRS.values())
_GROUP_MARKS = "".join(p._GROUP_PAIRS) + "".join(p._GROUP_PAIRS.values())


def _analysis_body(context):
    body = context["body"].strip()
    marks = (_QUOTE_MARKS if context["quoted"] else "") + (_GROUP_MARKS if context["grouped"] else "")
    if not marks:
        return body

    body = body.lstrip(marks + whitespace)
    # Retain sentence punctuation for parse(), especially the question guard.
    core = body.rstrip(marks + whitespace + ".!?")
    ending = "".join(char for char in body[len(core):] if char in ".!?")
    return core + ending


def _relation_contexts(text):
    for context in speech.contexts(text):
        start, quote = context["start"], context["quote"]
        context["editorial"] = editorial.is_note(quote)
        context["objection"] = bool(_OBJECTION.search(quote))
        spans = []
        coordinated = False
        if not (context["quoted"] or context["grouped"] or context["editorial"]
                or context["objection"] or _EDITORIAL.search(quote)):
            spans = _coordinated_origins(quote)
            if not spans:
                spans = coordination.spans(quote)
                coordinated = bool(spans)
        if not spans:
            yield context, start, context["end"], _analysis_body(context), False
        for left, right in spans:
            yield context, start + left, start + right, quote[left:right], coordinated


def _classify(context, analysis, material_issue):
    quote = context["quote"]
    left, right = analysis["left"], analysis["right"]
    subject, obj = (right, left) if analysis["reverse"] else (left, right)

    modality = "asserted"
    if "?" in quote:
        modality, reason = "questioned", "The relation occurs in a question."
    elif context["quoted"] or context["objection"] or p._REPORTED.search(quote):
        modality, reason = "reported", "The relation occurs in quoted or reported speech."
    elif p._HEDGE.search(quote) or p._CONDITIONAL.search(quote):
        modality, reason = "uncertain", "The sentence qualifies the relation with a condition or hedge."
    elif context["grouped"]:
        reason = "Brackets make the relation's scope unclear."
    elif material_issue:
        reason = material_issue
    elif not analysis["simple"] or left.casefold() in speech._PRONOUNS or right.casefold() in speech._PRONOUNS:
        reason = "The sentence lacks a single simple relation between distinct arguments."
    elif resolve(subject) == resolve(obj):
        reason = "The arguments resolve to the same entity."
    elif analysis["negative"]:
        return None, None, "reject", "negative", modality, "The sentence directly negates the relation."
    elif analysis.get("kind") == "emanation":
        return subject, obj, "defer", "unknown", modality, "The clause describes an emanation and needs review."
    else:
        return subject, obj, "accept", "positive", modality, "The sentence directly affirms the relation."

    if context["editorial"]:
        reason = "Translator commentary requires separate review."
    return None, None, "defer", "unknown", modality, reason


def _link_record(previous, record, across, context, body, material_issue):
    connection = continuity.link(previous, record, across)
    if connection is None:
        return
    if connection["kind"] == "shared":
        record["link"] = connection
        return

    analysis = record["analysis"]
    resolved = parse(connection["subject"] + body[len(analysis["left"]):])
    if resolved is None or resolved["predicate"] != analysis["predicate"] or resolved["reverse"]:
        return
    subject, obj, decision, polarity, modality, _ = _classify(context, resolved, material_issue)
    if decision != "accept":
        return

    identity = json.dumps(
        dict(previous_id=connection["previous_id"], current_id=record["id"],
             subject=subject, relation=record["relation"], object=obj),
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    record.update(
        subject=subject, object=obj, decision=decision, polarity=polarity, modality=modality,
        reason="The sentence affirms the relation with the preceding sentence's object as its subject.",
        id=digest(identity.encode("utf-8")), link=connection,
    )


def _record_key(record):
    subject, obj = record["subject"], record["object"]
    return (
        record["passage_id"], record["start"], record["end"], record["relation"], record["analysis"]["reverse"],
        resolve(subject) if subject is not None else None, resolve(obj) if obj is not None else None,
        record["polarity"],
    )


def extract_passage(row, verifier, previous=None):
    """Return verified records and the accepted record for the final sentence, if any."""
    if not isinstance(row, dict) or not isinstance(row.get("text"), str):
        raise ValueError("row must be a passage dict with text")

    material_issue = p._material_issue(row)
    records = {}
    for index, (context, start, end, body, coordinated) in enumerate(_relation_contexts(row["text"])):
        parsed = _parse_versioned(body)
        if parsed is None:
            previous = None
            continue

        analysis, version = parsed
        if context["editorial"]:
            analysis["simple"] = False
        if coordinated or context["objection"] or context["editorial"]:
            version = 4
        classification = _classify(context, analysis, material_issue)
        record = _record(row, verifier, start, end, row["text"][start:end],
                         analysis["relation"], f"clause-v{version}", classification)
        if version != record["rule_version"]:
            record["rule_version"] = version
            identity = {key: value for key, value in record.items()
                        if key not in {"id", "checks", "reviews", "review_status"}}
            record["id"] = digest(json.dumps(
                identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            ).encode("utf-8"))
        record["analysis"] = analysis
        record["speaker"] = context["speaker"]
        if not context["editorial"]:
            _link_record(previous, record, index == 0, context, body, material_issue)

        record = records.setdefault(_record_key(record), record)
        previous = record if record["decision"] == "accept" else None

    return list(records.values()), previous if records else None


def extract(row, verifier):
    """Return verified clause records in passage order."""
    records, _ = extract_passage(row, verifier)
    return records


def _line_range(row):
    start, end = row.get("line_start"), row.get("line_end")
    if type(start) is int and type(end) is int and 1 <= start <= end:
        return start, end
    return None


def predecessor_ids(passages):
    """Map each passage to its preceding passage at an unambiguous contiguous boundary."""
    if not isinstance(passages, dict):
        raise ValueError("passages must be a dict of passage IDs to rows")

    predecessors = dict.fromkeys(passages)
    groups = defaultdict(list)
    for pid, row in passages.items():
        if not isinstance(pid, str) or not isinstance(row, dict) or row.get("id") != pid:
            raise ValueError("each passage must be a row keyed by its ID")
        location = _line_range(row)
        provenance = tuple(row.get(field) for field in _PROVENANCE)
        if location and all(isinstance(value, str) and value.strip() for value in provenance):
            groups[provenance].append((*location, pid))

    for ranges in groups.values():
        ranges.sort()
        max_end = 0
        previous = None
        for index, (start, end, pid) in enumerate(ranges):
            # Check both sides, including ranges nested inside an earlier range.
            overlaps_next = index + 1 < len(ranges) and ranges[index + 1][0] <= end
            unambiguous = start > max_end and not overlaps_next
            if unambiguous and not p._material_issue(passages[pid]):
                if previous is not None and start == max_end + 1:
                    predecessors[pid] = previous
                previous = pid
            else:
                previous = None
            max_end = max(max_end, end)
    return predecessors


def extract_all(passages, verifier):
    """Extract in source order for continuity and return records in passage ID order."""
    predecessors = predecessor_ids(passages)
    tails = {}
    records_by_passage = {}
    for pid in sorted(passages, key=lambda pid: (_line_range(passages[pid]) or (0, 0), pid)):
        records_by_passage[pid], tails[pid] = extract_passage(
            passages[pid], verifier, tails.get(predecessors[pid]),
        )
    return [record for pid in sorted(records_by_passage) for record in records_by_passage[pid]]
