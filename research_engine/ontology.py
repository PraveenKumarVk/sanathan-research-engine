"""Provisional, school-specific senses for key concepts. Glosses are editorial aids."""
from .rules import normalize, contains


# Aliases for concepts
CONCEPT_ALIASES = {
    "atman": ["atman", "atma"],
    "brahman": ["brahman"],
    "prakriti": ["prakriti", "prakrti"],
    "purusha": ["purusha", "purusa"],
}

# School-specific glosses
GLOSSES = {
    "advaita": {
        "atman": "self ultimately identical with Brahman, nondual ultimate reality",
        "brahman": "nondual ultimate reality",
    },
    "vishishtadvaita": {
        "atman": "distinct dependent self",
        "brahman": "supreme reality qualified by selves and matter",
    },
    "samkhya": {
        "prakriti": "material nature",
        "purusha": "conscious witness",
    },
}

# Mapping from concept to schools that define it
CONCEPT_SCHOOLS = {
    "atman": ["advaita", "vishishtadvaita"],
    "brahman": ["advaita", "vishishtadvaita"],
    "prakriti": ["samkhya"],
    "purusha": ["samkhya"],
}


def senses(text, school=""):
    """Return possible senses of concepts found in text, optionally for one school."""
    if not isinstance(text, str):
        raise ValueError("text must be a string")
    if not isinstance(school, str):
        raise ValueError("school must be a string")

    normalized_text = normalize(text)
    normalized_school = normalize(school) if school else ""

    # Track which concept:normalized_school pairs we've already added
    added = set()
    results = []

    for concept, aliases in CONCEPT_ALIASES.items():
        for alias in aliases:
            if contains(normalized_text, alias):
                # Determine which schools to add for this concept
                schools_to_add = []
                if normalized_school:
                    # Filter by exact normalized school name
                    if normalized_school in CONCEPT_SCHOOLS.get(concept, []):
                        schools_to_add = [normalized_school]
                else:
                    # Add all schools for this concept
                    schools_to_add = CONCEPT_SCHOOLS.get(concept, [])

                for school_name in schools_to_add:
                    key = f"{concept}:{school_name}"
                    if key not in added:
                        added.add(key)
                        gloss = GLOSSES[school_name].get(concept, "")
                        results.append({
                            "id": f"concept:{concept}:{school_name}",
                            "concept": concept,
                            "school": school_name.capitalize(),
                            "gloss": gloss,
                        })

    # Always return sorted by id
    return sorted(results, key=lambda x: x["id"])
