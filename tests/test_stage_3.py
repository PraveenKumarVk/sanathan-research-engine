"""T3: terminology.resolve additions for maya, moksha, dharma and vishnu."""
import unicodedata

import pytest

from research_engine import terminology

VARIANTS = {
    "entity:maya": ["māyā", "maya", "Māyā", "MAYA", "Maya", "  maya \n"],
    "entity:moksha": ["mokṣa", "moksha", "moksa", "Mokṣa", "MOKSHA", "Moksa"],
    "entity:dharma": ["dharma", "dharmaḥ", "Dharma", "DHARMAḤ"],
    "entity:vishnu": ["viṣṇu", "vishnu", "visnu", "Viṣṇu", "VISHNU", "Visnu"],
}


@pytest.mark.parametrize("expected,text", [(e, t) for e, ts in VARIANTS.items() for t in ts])
def test_new_variants_resolve(expected, text):
    assert terminology.resolve(text) == expected


@pytest.mark.parametrize("expected,text", [(e, t) for e, ts in VARIANTS.items() for t in ts[:3]])
@pytest.mark.parametrize("form", ["NFD", "NFC"])
def test_unicode_normalization_forms(expected, text, form):
    assert terminology.resolve(unicodedata.normalize(form, text)) == expected


@pytest.mark.parametrize("text,expected", [
    ("Brahma", "entity:brahma"), ("Brahmā", "entity:brahmā"), ("Brahman", "entity:brahman"),
    ("mayā", "entity:mayā"), ("Mâyâ", "entity:mâyâ"), ("dharmā", "entity:dharmā"),
    ("mokśa", "entity:mokśa"), ("vishṇu", "entity:vishṇu"), ("viṣnu", "entity:viṣnu"),
])
def test_no_arbitrary_accent_stripping_or_collapse(text, expected):
    assert terminology.resolve(text) == expected


def test_brahma_family_stays_distinct():
    assert len({terminology.resolve(t) for t in ("Brahma", "Brahmā", "Brahman")}) == 3


@pytest.mark.parametrize("text", [
    "maya sabha", "the maya", "mayas", "vishnu purana", "Vishnus", "moksha marga", "dharmas", "dharmashastra",
    "visnuism", "amaya", "mokshas", "dharma of kings",
])
def test_only_whole_forms_match_never_substrings(text):
    assert terminology.resolve(text) == "entity:" + " ".join(text.casefold().split())


def test_existing_mappings_are_retained():
    assert terminology.resolve("Kṛṣṇa") == "entity:krishna"
    assert terminology.resolve("Śiva") == "entity:shiva"
    assert terminology.resolve("ātman") == "entity:atman"
    assert terminology.resolve("Puruṣa") == "entity:purusha"
    assert terminology.resolve("Prakṛti") == "entity:prakriti"
    assert terminology.resolve("Fire") == "entity:fire"
    assert terminology.resolve("Śānti") == "entity:śānti"


def test_canonical_map_contains_new_keys():
    for key, value in {"māyā": "maya", "maya": "maya", "mokṣa": "moksha", "moksha": "moksha", "moksa": "moksha",
                       "dharma": "dharma", "dharmaḥ": "dharma", "viṣṇu": "vishnu", "vishnu": "vishnu",
                       "visnu": "vishnu"}.items():
        assert terminology.CANONICAL_MAP[unicodedata.normalize("NFC", key)] == value


@pytest.mark.parametrize("value", [None, 5, b"maya", ["maya"], "", "   ", "\n\t"])
def test_invalid_input_raises_value_error(value):
    with pytest.raises(ValueError):
        terminology.resolve(value)
