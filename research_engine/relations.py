"""Extract verified temporal, causal, and part-whole relations from a passage."""

import json
import re

from . import propositions as pilot
from .corpus import digest


_NEW_RULES = (
    ("CAUSES", "causes", re.compile(r"\b(?:(?P<negative>does\s+not\s+cause)|causes)\b", re.IGNORECASE)),
    ("PART_OF", "part-of", re.compile(r"\bis\s+(?:(?P<negative>not)\s+)?part\s+of\b", re.IGNORECASE)),
)
_CLAUSE_MARKERS = frozenset("as so lest until whenever wherever whoever whatever".split())
_JOINERS = "-‐‑'’"


def _clear_argument(phrase):
    words = phrase.casefold().split()
    return (
        1 <= len(words) <= 6
        and pilot._clear_argument(phrase)
        and not _CLAUSE_MARKERS.intersection(words)
        and all(word[0].isalpha() and word[-1].isalpha()
                and all(char.isalpha() or char in _JOINERS for char in word)
                for word in words)
    )


def _classify_new(quote, cues, cue_count, quoted, grouped, material_issue):
    modality = "asserted"
    if "?" in quote:
        modality, reason = "questioned", "The relation occurs in a question."
    elif quoted:
        modality, reason = "reported", "The relation occurs in quoted speech."
    elif pilot._CONDITIONAL.search(quote) or pilot._HEDGE.search(quote):
        modality, reason = "uncertain", "The sentence qualifies the relation with a condition or hedge."
    elif pilot._REPORTED.search(quote):
        modality, reason = "reported", "The sentence reports or disputes the relation."
    elif material_issue:
        reason = material_issue
    elif cue_count != 1:
        reason = "The sentence contains multiple relation cues."
    elif grouped:
        reason = "Brackets make the relation's scope unclear."
    else:
        cue = cues[0]
        left = quote[:cue.start()]
        right = quote[cue.end():].removesuffix(".")
        subject, obj = left.strip(), right.strip()
        if (not left or not right or not left[-1].isspace() or not right[0].isspace()
                or not _clear_argument(subject) or not _clear_argument(obj)):
            reason = "The relation lacks two simple noun phrases."
        elif subject.casefold().split() == obj.casefold().split():
            reason = "The subject and object are the same noun phrase."
        elif cue["negative"]:
            return None, None, "reject", "negative", modality, "The sentence directly negates the relation."
        else:
            return subject, obj, "accept", "positive", modality, "The sentence directly affirms the relation."

    return None, None, "defer", "unknown", modality, material_issue or reason


def _record(row, verifier, start, end, quote, relation, rule_id, classification):
    subject, obj, decision, polarity, modality, reason = classification
    record = dict(
        version=1, rule_id=rule_id, rule_version=1, passage_id=row["id"], reference=row["reference"],
        source_id=row["source_id"], edition=row["edition"], attribution=row["translator"],
        quote=quote, start=start, end=end, subject=subject, relation=relation,
        object=obj, polarity=polarity, modality=modality, decision=decision, reason=reason,
    )
    identity = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    record["id"] = digest(identity.encode("utf-8"))
    if row["text"][start:end] != quote:
        raise ValueError(f"Quotation offsets do not match passage {row['id']}")
    record["checks"] = verifier.check(row, quote)
    record["reviews"] = []
    record["review_status"] = "unreviewed"
    return record


def extract(row, verifier):
    """Return verified candidate and abstention records for one passage row."""
    is_rigveda = row.get("source_id") == pilot._SOURCE_ID
    records = pilot.extract_propositions(row, verifier) if is_rigveda else []
    material_issue = pilot._material_issue(row)
    scopes = []
    text = row["text"]
    for start, end in pilot._sentence_spans(text):
        quote = text[start:end]
        quoted, grouped = pilot._context(quote, scopes)
        temporal_count = len(pilot._CUE.findall(quote))
        new_cues = [list(pattern.finditer(quote)) for _, _, pattern in _NEW_RULES]
        cue_count = temporal_count + sum(map(len, new_cues))

        for (relation, rule_id, _), cues in zip(_NEW_RULES, new_cues):
            if cues:
                classification = _classify_new(quote, cues, cue_count, quoted, grouped, material_issue)
                records.append(_record(row, verifier, start, end, quote, relation, rule_id, classification))

        if not is_rigveda and (temporal_count or pilot._UNCERTAIN_PHRASE.search(quote)):
            classification = pilot._classify(quote, temporal_count, quoted, grouped, material_issue)
            if cue_count > temporal_count and classification[2] != "defer":
                classification = (None, None, "defer", "unknown", classification[4],
                                  "The sentence contains multiple relation cues.")
            records.append(_record(row, verifier, start, end, quote, "PRECEDES", pilot.RULE_ID, classification))

    return sorted(records, key=lambda record: (record["start"], record["relation"]))
