"""Versioned editorial search aids. Related words are leads, never equivalence claims."""
import re
import unicodedata

from .corpus import digest
from pathlib import Path

VERSION = digest(Path(__file__).read_bytes())

# A query cue selects alternate wording found in the local English editions.
# These lists contain no question IDs, passage IDs, ranks or verse numbers.
VOCABULARY = {
    "purusha": (["purusha", "purusa", "cosmic person"], ["purusa", "purusha"]),
    "transformation": (["transformation", "transformations", "transform", "transformation of nature"],
                       ["transformation", "transfer of powers", "natural creative forces"]),
    "uncertainty": (["uncertain", "uncertainty", "doubt", "unknowable"],
                    ["perhaps", "who knows", "knows not", "doubt"]),
    "cycles": (["recurring", "cycles", "cyclical", "cosmic days", "yuga"],
               ["yuga", "yugas", "day and night", "kalpa"]),
    "creation": (["creation", "origins", "origin", "cosmogony"],
                 ["creation", "origin", "created", "beginning"]),
    "being": (["non being", "manifold", "oneness"], ["non being", "one only", "without a second"]),
    "consciousness": (["consciousness", "conscious", "awareness"], ["consciousness", "awareness", "cognitive"]),
    "matter": (["matter", "material"], ["matter", "material"]),
    "prakriti": (["prakriti", "prakrti"], ["prakriti", "prakrti"]),
    "liberation": (["liberation", "moksha", "moksa", "emancipation"],
                   ["liberation", "moksha", "moksa", "emancipation", "release"]),
    "atman": (["atman", "atma"], ["atman", "atma"]),
    "brahman": (["brahman"], ["brahman"]),
    "sleep": (["dream", "dreams", "sleep", "waking"], ["dream", "sleep", "waking"]),
    "karma": (["karma", "karman"], ["karma", "karman", "fruits of action"]),
    "dharma": (["dharma", "duty"], ["dharma", "duty", "duties"]),
    "time": (["time", "eternity"], ["time", "eternity", "eternal"]),
    "devotion": (["devotion", "bhakti"], ["devotion", "bhakti", "devout"]),
    "sacrifice": (["sacrifice", "yajna"], ["sacrifice", "yajna", "offering"]),
    "mind": (["mind", "manas"], ["mind", "manas"]),
    "evolution": (["evolution", "evolutionary"], ["evolution", "evolutionary"]),
}
WORK_NAMES = {
    "Rigveda": ["rigveda", "rig veda"], "Yoga Sutras": ["yoga sutra", "yoga sutras"],
    "Bhagavad Gita": ["bhagavad gita", "gita"], "Upanishads": ["upanishad", "upanishads"],
    "Valmiki Ramayana": ["ramayana"], "Brahma Sutras": ["brahma sutra", "brahma sutras"],
    "Mahabharata": ["mahabharata"], "Yoga Vasistha": ["yoga vasistha"],
    "Samkhya Karika": ["samkhya karika", "sankhya karika"],
}


def normalize(text):
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                    if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", plain))


def contains(text, word):
    return " " + word + " " in " " + text + " "


def concepts(text):
    normalized = normalize(text)
    return [key for key, (cues, _) in VOCABULARY.items()
            if any(contains(normalized, cue) for cue in cues)]


def focus(query, works):
    text = normalize(query)
    return [work for work in works if any(contains(text, name)
            for name in WORK_NAMES.get(work, [normalize(work)]))]


def expand(query):
    groups = concepts(query)
    # Prefer a specific spelling or idiom over a broad thematic term.
    if any(k in groups for k in ("purusha", "cycles", "transformation")):
        groups = [k for k in groups if k not in ("creation", "time")] or groups
    return {k: VOCABULARY[k][1] for k in groups}
