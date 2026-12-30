"""Supplemental search probes for origin questions."""
import re

from .rules import normalize, WORK_NAMES
from .retrieval import STOP_WORDS

FILLER = {"texts", "text", "according", "discuss", "relate", "relationship", "between", "lasts", "long",
          "also", "while"}
DIRECTED_CUES = ("flows", "springs", "emerges", "born", "produced", "proceed", "arise")
BROAD_CUES = ("flows", "springs", "proceeds", "produces", "unmanifest", "prakriti")
ALIASES = sorted({normalize(name) for names in WORK_NAMES.values() for name in names},
                 key=lambda a: (-len(a), a))


def _words(question):
    text = " " + normalize(question) + " "
    for alias in ALIASES:
        if alias:
            text = re.sub(r"(?<= )" + re.escape(alias) + r"(?= )", " ", text)
    skip = STOP_WORDS | FILLER
    return [w for w in dict.fromkeys(text.split()) if w not in skip]


def probes(question, intent):
    if not isinstance(question, str) or not question.strip():
        return []
    if isinstance(intent, dict):
        if intent.get("target"):
            return [{"anchors": [intent["target"]], "cues": list(DIRECTED_CUES)}]
        probe = intent.get("probe") or {}
        return [{"anchors": list(probe.get("anchors") or []), "cues": list(BROAD_CUES)}]
    words = _words(question)[:6]
    if len(words) < 2:
        return []
    result = [{"anchors": [words[0]], "cues": [words[-1]]}]
    if len(words) >= 3:
        result.append({"anchors": [words[1]], "cues": [words[-1]]})
    return result
