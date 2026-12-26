"""Search for counterevidence leads to generated research questions."""
from copy import deepcopy

from .discovery import questions
from .hypotheses import assess
from .terminology import resolve


def search(proofs, records) -> list:
    """Return ranked questions, proof assessments and matching textual leads."""
    if not isinstance(proofs, list):
        raise ValueError("proofs must be a list")
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        raise ValueError("records must be a list of dicts")

    try:
        ranked_questions = questions(proofs)
    except (KeyError, TypeError) as exc:
        raise ValueError("proofs must contain valid proof dicts") from exc

    result = []
    for question in ranked_questions:
        source_id = question["source_id"]
        school = question["school"]
        subject = question["subject"]
        relation = question["relation"]
        object_ = question["object"]
        assessment = assess(proofs, source_id, school, subject, relation, object_)

        negative_leads = set()
        for record in records:
            if (record.get("source_id") != source_id
                    or record.get("decision") != "reject"
                    or record.get("relation") != relation):
                continue
            if "analysis" not in record:
                continue

            analysis = record["analysis"]
            if not isinstance(analysis, dict) or type(analysis.get("reverse")) is not bool:
                raise ValueError("record analysis must contain a boolean reverse field")
            left, right = analysis.get("left"), analysis.get("right")
            if analysis["reverse"]:
                left, right = right, left

            if (resolve(left), resolve(right)) == (subject, object_):
                record_id = record.get("id")
                if not isinstance(record_id, str) or not record_id.strip():
                    raise ValueError("record id must be a nonblank string")
                negative_leads.add(record_id)

        result.append({
            "lead": question,
            "assessment": deepcopy(assessment),
            "negative_leads": sorted(negative_leads),
        })

    return result
