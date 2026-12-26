"""Normalize Sanskrit term variants to canonical entity IDs."""
import unicodedata

from .entities import entity_id


CANONICAL_MAP = {
    "ātman": "atman",
    "atman": "atman",
    "kṛṣṇa": "krishna",
    "krishna": "krishna",
    "krsna": "krishna",
    "prakṛti": "prakriti",
    "prakriti": "prakriti",
    "puruṣa": "purusha",
    "purusha": "purusha",
    "śiva": "shiva",
    "shiva": "shiva",
}


def resolve(text) -> str:
    """Return a canonical entity ID for a known spelling or the original ID."""
    entity_result = entity_id(text)
    suffix = entity_result.removeprefix("entity:")
    canonical = CANONICAL_MAP.get(unicodedata.normalize("NFC", suffix))
    if canonical is not None:
        return "entity:" + canonical
    return entity_result
