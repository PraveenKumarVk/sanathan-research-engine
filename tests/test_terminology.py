"""Unit tests for research_engine.terminology.resolve using literal terms."""
import unicodedata

import pytest

from research_engine import terminology

VARIANTS = {
    "entity:atman": ["ātman", "atman", "Ātman", "ATMAN", "Atman"],
    "entity:krishna": ["kṛṣṇa", "krishna", "krsna", "Krishna", "KRSNA", "Kṛṣṇa"],
    "entity:prakriti": ["prakṛti", "prakriti", "Prakriti"],
    "entity:purusha": ["puruṣa", "purusha", "Puruṣa"],
    "entity:shiva": ["śiva", "shiva", "Śiva", "Shiva"],
}


@pytest.mark.parametrize("expected,text", [(e, t) for e, ts in VARIANTS.items() for t in ts])
def test_known_variants_resolve_to_canonical_spelling(expected, text):
    assert terminology.resolve(text) == expected


@pytest.mark.parametrize("expected,text", [(e, t) for e, ts in VARIANTS.items() for t in ts[:2]])
def test_decomposed_unicode_is_normalized_for_lookup(expected, text):
    assert terminology.resolve(unicodedata.normalize("NFD", text)) == expected


def test_surrounding_and_inner_whitespace_follow_entity_id():
    assert terminology.resolve("  Atman \n") == "entity:atman"
    assert terminology.resolve("\tKrsna ") == "entity:krishna"


def test_unknown_terms_return_entity_id_result():
    assert terminology.resolve("Fire") == "entity:fire"
    assert terminology.resolve("  The   Great  Fire ") == "entity:the great fire"
    assert terminology.resolve("Śānti") == "entity:śānti"


def test_only_whole_normalized_forms_match():
    assert terminology.resolve("Krishna Dvaipayana") == "entity:krishna dvaipayana"
    assert terminology.resolve("the atman") == "entity:the atman"
    assert terminology.resolve("atmanic") == "entity:atmanic"
    assert terminology.resolve("Shivaji") == "entity:shivaji"
    assert terminology.resolve("Krishnas") == "entity:krishnas"
    assert terminology.resolve("Purushas") == "entity:purushas"


def test_brahma_and_brahman_are_never_conflated():
    assert terminology.resolve("Brahmā") == "entity:brahmā"
    assert terminology.resolve("Brahma") == "entity:brahma"
    assert terminology.resolve("Brahman") == "entity:brahman"
    assert len({terminology.resolve(t) for t in ("Brahmā", "Brahma", "Brahman")}) == 3


@pytest.mark.parametrize("value", [None, 5, b"atman", ["atman"], "", "   ", "\n\t"])
def test_invalid_input_raises_value_error(value):
    with pytest.raises(ValueError):
        terminology.resolve(value)


def test_result_is_a_string_and_deterministic():
    result = terminology.resolve("Krsna")
    assert type(result) is str and terminology.resolve("Krsna") == result
