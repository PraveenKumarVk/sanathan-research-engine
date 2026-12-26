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
    "māyā": "maya",
    "maya": "maya",
    "mokṣa": "moksha",
    "moksha": "moksha",
    "moksa": "moksha",
    "dharma": "dharma",
    "dharmaḥ": "dharma",
    "viṣṇu": "vishnu",
    "vishnu": "vishnu",
    "visnu": "vishnu",
}


def resolve(text) -> str:
    """Return a canonical entity ID for a known spelling or the original ID."""
    if not isinstance(text, str):
        raise ValueError("resolve requires a string")
    if not text.strip():
        raise ValueError("resolve requires non-empty text")
    entity_result = entity_id(text)
    suffix = entity_result.removeprefix("entity:")
    canonical = CANONICAL_MAP.get(unicodedata.normalize("NFC", suffix))
    if canonical is not None:
        return "entity:" + canonical
    return entity_result
