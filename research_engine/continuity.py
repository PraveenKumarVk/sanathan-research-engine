"""Link consecutive sentences through a shared or pronoun subject."""

from .terminology import resolve


def link(previous, current, across):
    """Return a continuity link dict from previous to current, or None."""
    if (
        previous is None
        or previous.get("decision") != "accept"
        or previous.get("polarity") != "positive"
        or previous.get("modality") != "asserted"
        or previous.get("speaker") is not None
        or current.get("modality") != "asserted"
        or current.get("speaker") is not None
        or current.get("polarity") == "negative"
        or previous.get("source_id") != current.get("source_id")
        or previous.get("edition") != current.get("edition")
    ):
        return None

    antecedent = previous.get("object")
    if not isinstance(antecedent, str) or not antecedent.strip():
        return None

    decision = current.get("decision")
    if decision == "accept":
        subject = current.get("subject")
        if isinstance(subject, str) and subject.strip() and resolve(subject) == resolve(antecedent):
            return dict(previous_id=previous["id"], subject=subject, kind="shared", across=across)
    elif decision == "defer":
        analysis = current.get("analysis") or {}
        left = analysis.get("left")
        right = analysis.get("right")
        if (
            analysis.get("reverse") is False
            and not analysis.get("negative")
            and isinstance(left, str)
            and left.casefold() == "it"
            and isinstance(right, str)
            and right.strip()
            and resolve(right) != resolve(antecedent)
        ):
            return dict(previous_id=previous["id"], subject=antecedent, kind="pronoun", across=across)

    return None
