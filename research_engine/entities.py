"""Stable entity identifiers and graph edges for proposition records."""
import copy


def entity_id(text):
    """Convert text to a stable entity ID.

    Returns 'entity:' plus whitespace-normalized lowercase text.
    Rejects non-strings or empty results with ValueError.
    Preserves punctuation and accents.
    """
    if not isinstance(text, str):
        raise ValueError("entity_id requires a string")
    normalized = text.casefold().split()
    if not normalized:
        raise ValueError("entity_id requires non-empty text")
    return "entity:" + " ".join(normalized)


def edge(record, passage, study_id):
    """Create a convention edge from a validated proposition and matching passage.

    Returns None unless decision is 'accept' and relation is 'PRECEDES'.
    Requires matching passage_id and source_id, else raises ValueError.
    """
    # Validate record is a dict
    if not isinstance(record, dict):
        raise ValueError("record must be a dict")

    # Validate passage is a dict
    if not isinstance(passage, dict):
        raise ValueError("passage must be a dict")

    # Validate study_id is a string
    if not isinstance(study_id, str):
        raise ValueError("study_id must be a string")

    # Check decision and relation
    decision = record.get("decision")
    if decision != "accept":
        return None

    relation = record.get("relation")
    if relation != "PRECEDES":
        return None

    # Validate required fields exist
    required_record_fields = ("id", "subject", "object", "relation", "source_id")
    for field in required_record_fields:
        if field not in record:
            raise ValueError(f"record missing required field: {field}")

    required_passage_fields = ("id", "source_id")
    for field in required_passage_fields:
        if field not in passage:
            raise ValueError(f"passage missing required field: {field}")

    # Check matching passage_id
    if record.get("passage_id") != passage["id"]:
        raise ValueError("record passage_id does not match passage id")

    # Check matching source_id
    if record.get("source_id") != passage["source_id"]:
        raise ValueError("record source_id does not match passage source_id")

    # Extract and normalize subject/object
    subject = record.get("subject")
    object_val = record.get("object")

    if not isinstance(subject, str):
        raise ValueError("record subject must be a string")
    if not isinstance(object_val, str):
        raise ValueError("record object must be a string")

    subject_id = entity_id(subject)
    object_id = entity_id(object_val)

    # Extract school from reviews
    reviews = record.get("reviews", [])
    school = _extract_school(reviews)

    # Build the edge dict
    edge_dict = dict(
        id=record["id"],
        subject=subject_id,
        object=object_id,
        relation="PRECEDES",
        source_id=record["source_id"],
        school=school,
        work=passage.get("work", ""),
        passage_id=passage["id"],
        record=copy.deepcopy(record),
        studies=[study_id]
    )

    return edge_dict


def _extract_school(reviews):
    """Extract school from reviews.

    Returns stripped nonblank school values.
    Missing/blank means unspecified (default '').
    Raises ValueError on nonstring school or multiple distinct nonblank schools.
    """
    schools = []
    for review in reviews:
        if not isinstance(review, dict):
            raise ValueError("Each review must be a dict")
        school = review.get("school")
        if school is None:
            continue
        if not isinstance(school, str):
            raise ValueError("school must be a string")
        stripped = school.strip()
        if stripped:
            schools.append(stripped)

    if len(schools) == 0:
        return ""

    if len(schools) == 1:
        return schools[0]

    # Multiple distinct nonblank schools
    if len(set(schools)) != 1:
        raise ValueError("multiple distinct nonblank schools found")

    return schools[0]
