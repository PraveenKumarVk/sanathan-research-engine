"""Extract auditable sentence-level temporal candidates from Griffith's Rigveda.

'X is later than Y' is stored as 'Y PRECEDES X'.
"""

import json
import re

from .corpus import digest


RULE_ID = "later-than"
RULE_VERSION = 1
_SOURCE_ID = "rigveda_griffith_rayudu"

_LEADING = re.compile(r"\s*(?:\d+[.)]\s+)*")
_SENTENCE_END = re.compile(r"[.!?]+[\"'”’»\)\]\}]*(?=\s|$)")
_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|cf|mr|mrs|dr|st)\.$", re.IGNORECASE)
_MARK = re.compile(r"[\"“”‘«»()\[\]{}]|(?<!\w)['’]|['’](?!\w)")
_QUOTE_PAIRS = {'"': '"', "'": "'", "“": "”", "‘": "’", "«": "»"}
_GROUP_PAIRS = {"(": ")", "[": "]", "{": "}"}

_CUE = re.compile(r"\blater\s+than\b", re.IGNORECASE)
_UNCERTAIN_PHRASE = re.compile(r"\bor\s+perhaps\s+he\s+knows\s+not\b", re.IGNORECASE)
_HEDGE = re.compile(
    r"\b(?:perhaps|perchance|maybe|possibly|probably|presumably|apparently|seemingly|"
    r"whether|seems?|appears?|might|may|could|supposedly|conceivably|allegedly)\b",
    re.IGNORECASE,
)
_REPORTED = re.compile(
    r"\b(?:say|says|said|saying|tell|tells|told|claim(?:s|ed)?|declare(?:s|d)?|"
    r"assert(?:s|ed)?|report(?:s|ed|edly)?|argue(?:s|d)?|hold[s]?\s+that|"
    r"believe(?:s|d)?|think(?:s)?|deny|denies|denied|dispute(?:s|d)?|disagree(?:s|d)?|"
    r"according\s+to|on\s+the\s+other\s+hand)\b",
    re.IGNORECASE,
)
_CONDITIONAL = re.compile(r"\b(?:if|unless|provided\s+that|assuming\s+that|suppose)\b", re.IGNORECASE)
_COMPARISON = re.compile(
    r"(?P<subject>.+?)\s+(?:(?:is|are|was|were)(?:\s+(?P<negation>not|never|no))?"
    r"|(?P<contraction>(?:is|are|was|were)n['’]t))\s+later\s+than\s+(?P<object>.+?)\.?",
    re.IGNORECASE | re.DOTALL,
)

# Restrict arguments to unpunctuated noun phrases with word-level modifiers.
_WORD = r"[^\W\d_]+(?:[-‐‑'’][^\W\d_]+)*(?:(?<=[sS])['’])?"
_PHRASE = re.compile(rf"{_WORD}(?:\s+{_WORD})*")
_CLAUSE_WORDS = frozenset("""
    and or nor but yet although though because while whereas when where which who
    whom whose how why since than is are was were be been being has have had do
    does did will would shall should must can cannot not never only then also
    neither either rose rises rise arose arises arise came comes come began begins
    begin ended ends appeared appears happened happens occurred occurs
""".split())
_DETERMINERS = frozenset("a an the this that these those my thy his her its our their your no".split())
_PREPOSITIONS = frozenset("of in on at for from to by with within after before under over between beyond".split())
_PRONOUNS = frozenset("i me you he him she it we us they them thou thee somebody something nothing".split())


def _sentence_spans(text):
    """Walk the original text and yield half-open spans in passage order."""
    cursor = 0
    while cursor < len(text):
        start = _LEADING.match(text, cursor).end()
        if start == len(text):
            break
        for boundary in _SENTENCE_END.finditer(text, start):
            ending = boundary.group()
            if ending.startswith("..") and "?" not in ending and "!" not in ending:
                continue
            if ending == "." and _ABBREVIATION.search(text, start, boundary.end()):
                continue
            end = boundary.end()
            break
        else:
            end = len(text.rstrip())
        yield start, end
        cursor = end


def _context(quote, scopes):
    """Carry open quotations and brackets across sentence boundaries."""
    quoted = any(closer in _QUOTE_PAIRS.values() for closer in scopes)
    grouped = any(closer in _GROUP_PAIRS.values() for closer in scopes)
    for mark in _MARK.finditer(quote):
        token = mark.group()
        if token in _GROUP_PAIRS or token in _GROUP_PAIRS.values():
            grouped = True
        else:
            # An apostrophe after a plural noun can be part of a possessive.
            if (token in "'’" and mark.start() and quote[mark.start() - 1] in "sS"
                    and (not scopes or scopes[-1] != token)):
                continue
            quoted = True
        if scopes and token == scopes[-1]:
            scopes.pop()
        elif token in _QUOTE_PAIRS:
            scopes.append(_QUOTE_PAIRS[token])
        elif token in _GROUP_PAIRS:
            scopes.append(_GROUP_PAIRS[token])
    return quoted, grouped


def _clear_argument(phrase):
    if not _PHRASE.fullmatch(phrase):
        return False
    words = phrase.casefold().split()
    if _CLAUSE_WORDS.intersection(words) or words[0] in _PREPOSITIONS | _PRONOUNS:
        return False
    if words[-1] in _PREPOSITIONS | _DETERMINERS | _PRONOUNS:
        return False
    # An internal determiner needs a preposition introducing its modifier.
    return all(previous in _PREPOSITIONS or word not in _DETERMINERS
               for previous, word in zip(words, words[1:])) and words[0] != "no"


def _material_issue(row):
    flags = set(row.get("quality_flags", ()))
    if "duplicate_reference" in flags:
        return "The passage is flagged as a duplicate reference."
    if "mixed_or_secondary_content" in flags or row.get("content_type") != "translation":
        return "The passage has mixed or secondary content or lacks translation metadata."
    if ("ocr_needs_scan_verification" in flags or row.get("partition") == "chunks_ocr.jsonl"
            or row.get("quality") == "ocr_unverified"):
        return "The OCR passage requires scan verification."
    if row.get("partition") != "chunks_text.jsonl" or row.get("quality") != "digital_transcription":
        return "The passage lacks eligible digital transcription provenance."
    return None


def _classify(quote, cue_count, quoted, grouped, material_issue):
    subject = obj = None
    decision, polarity, modality = "defer", "unknown", "asserted"
    if _UNCERTAIN_PHRASE.search(quote):
        modality, reason = "uncertain", "The sentence explicitly leaves the account uncertain."
    elif "?" in quote:
        modality, reason = "questioned", "The comparison occurs in a question."
    elif quoted:
        modality, reason = "reported", "The comparison occurs in quoted speech."
    elif _CONDITIONAL.search(quote):
        modality, reason = "uncertain", "The comparison is conditional."
    elif _HEDGE.search(quote):
        modality, reason = "uncertain", "The sentence hedges the comparison."
    elif _REPORTED.search(quote):
        modality, reason = "reported", "The sentence reports or disputes the comparison."
    elif cue_count > 1:
        reason = "The sentence contains multiple temporal comparisons."
    elif grouped:
        reason = "Brackets make the comparison's scope unclear."
    else:
        match = _COMPARISON.fullmatch(quote)
        if not match:
            reason = "The sentence lacks a simple copular comparison with two arguments."
        elif not (_clear_argument(match["subject"]) and _clear_argument(match["object"])):
            reason = "The comparison has unclear argument or clause boundaries."
        elif match["negation"] or match["contraction"]:
            decision, polarity, modality = "reject", "negative", "asserted"
            reason = "The sentence directly negates the temporal comparison."
        else:
            decision, polarity, modality = "accept", "positive", "asserted"
            subject, obj = match["object"], match["subject"]
            reason = "The sentence directly affirms a temporal comparison between two noun phrases."

    if material_issue:
        return None, None, "defer", "unknown", modality, material_issue
    return subject, obj, decision, polarity, modality, reason


def extract_propositions(row, verifier):
    """Return verified candidate and abstention records for one passage."""
    if row.get("source_id") != _SOURCE_ID:
        return []

    records = []
    scopes = []
    text = row["text"]
    material_issue = _material_issue(row)
    for start, end in _sentence_spans(text):
        quote = text[start:end]
        quoted, grouped = _context(quote, scopes)
        cue_count = len(_CUE.findall(quote))
        if not cue_count and not _UNCERTAIN_PHRASE.search(quote):
            continue
        subject, obj, decision, polarity, modality, reason = _classify(
            quote, cue_count, quoted, grouped, material_issue,
        )
        record = dict(
            version=1, rule_id=RULE_ID, rule_version=RULE_VERSION, passage_id=row["id"], reference=row["reference"],
            source_id=row["source_id"], edition=row["edition"], attribution=row["translator"],
            quote=quote, start=start, end=end, subject=subject, relation="PRECEDES",
            object=obj, polarity=polarity, modality=modality, decision=decision, reason=reason,
        )
        identity = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        record["id"] = digest(identity.encode("utf-8"))
        if row["text"][start:end] != quote:
            raise ValueError(f"Quotation offsets do not match passage {row['id']}")
        record["checks"] = verifier.check(row, quote)
        record["reviews"] = []
        record["review_status"] = "unreviewed"
        records.append(record)
    return records
