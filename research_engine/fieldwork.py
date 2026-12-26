"""Extract clause-level relation records from population passage rows."""

from . import propositions as p
from .clause import parse
from .relations import _record
from .speech import contexts
from .terminology import resolve


def extract(row, verifier):
    """Return verified clause-v1 records in passage order."""
    if not isinstance(row, dict) or "text" not in row:
        raise ValueError("row must be a passage dict with text")

    material_issue = p._material_issue(row)
    records = []
    for context in contexts(row["text"]):
        analysis = parse(context["body"])
        if analysis is None:
            continue

        left, right = analysis["left"], analysis["right"]
        subject, obj = (right, left) if analysis["reverse"] else (left, right)
        quote = context["quote"]

        decision, polarity, modality = "defer", "unknown", "asserted"
        if "?" in quote:
            modality, reason = "questioned", "The relation occurs in a question."
        elif context["quoted"] or p._REPORTED.search(quote):
            modality, reason = "reported", "The relation occurs in quoted or reported speech."
        elif p._HEDGE.search(quote) or p._CONDITIONAL.search(quote):
            modality, reason = "uncertain", "The sentence qualifies the relation with a condition or hedge."
        elif context["grouped"]:
            reason = "Brackets make the relation's scope unclear."
        elif material_issue:
            reason = material_issue
        elif not analysis["simple"]:
            reason = "The sentence lacks a single simple relation between distinct arguments."
        elif resolve(subject) == resolve(obj):
            reason = "The arguments resolve to the same entity."
        elif analysis["negative"]:
            decision, polarity = "reject", "negative"
            reason = "The sentence directly negates the relation."
        else:
            decision, polarity = "accept", "positive"
            reason = "The sentence directly affirms the relation."

        if decision != "accept":
            subject = obj = None
        classification = (subject, obj, decision, polarity, modality, reason)
        record = _record(row, verifier, context["start"], context["end"], quote,
                         analysis["relation"], "clause-v1", classification)
        record["analysis"] = analysis
        record["speaker"] = context["speaker"]
        records.append(record)

    return records
