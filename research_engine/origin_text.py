"""Extract verified production and origin wording from one passage.

'A produces B' is a production. 'From A proceeds B', 'From A arises B', 'B proceeds from A' and
'B arises from A' are origins. Neither is translated into CAUSES or DEPENDS_ON.
"""

import re

from . import clause, editorial, origin_dependencies as d, propositions as p, relations as r, speech


_FLAGS = ("question", "objection", "negative", "uncertain", "ambiguous", "ineligible")
_OPTIONS = re.IGNORECASE | re.DOTALL
_ARG = r"\S(?:.*?\S)?"
_PATTERNS = (
    ("origin", re.compile(rf"does\s+(?P<b>{_ARG})\s+(?:(?P<neg>not)\s+)?(?P<verb>arise|proceed)\s+from\s+(?P<a>{_ARG})", _OPTIONS)),
    ("production", re.compile(rf"does\s+(?P<a>{_ARG})\s+(?:(?P<neg>not)\s+)?(?P<verb>produce)\s+(?P<b>{_ARG})", _OPTIONS)),
    ("origin", re.compile(rf"from\s+(?P<a>{_ARG})\s+(?P<verb>proceeds|arises)\s+(?P<b>{_ARG})", _OPTIONS)),
)
_FREE_PATTERNS = (
    ("production", re.compile(rf"(?P<a>{_ARG})\s+(?P<verb>produces)\s+(?P<b>{_ARG})", _OPTIONS)),
    ("production", re.compile(rf"(?P<a>{_ARG})\s+(?P<neg>does\s+not)\s+(?P<verb>produce)\s+(?P<b>{_ARG})", _OPTIONS)),
    ("origin", re.compile(rf"(?P<b>{_ARG})\s+(?P<verb>arises|proceeds)\s+from\s+(?P<a>{_ARG})", _OPTIONS)),
    ("origin", re.compile(rf"(?P<b>{_ARG})\s+(?P<neg>does\s+not)\s+(?P<verb>arise|proceed)\s+from\s+(?P<a>{_ARG})", _OPTIONS)),
)
_VERBS = re.compile(r"\b(?:produces?|proceeds?|arises?)\b", re.IGNORECASE)
_LEXICON = re.compile(r"\b(?:%s)\b" % "|".join(sorted(map(re.escape, d._VERBS), key=len, reverse=True)),
                      re.IGNORECASE)
_SEPARATOR = re.compile(r"(?:;\s*(?:and\b\s+)?|,\s*and\b\s+)", re.IGNORECASE)
_QUALIFIER = re.compile(r"(?:perhaps|if)\b,?\s+", re.IGNORECASE)
_NAME = r"(?P<name>\b[Tt]he\s+[^\W\d_]+|\b[^\W\d_]+(?:[-‐‑'’][^\W\d_]+)*)"
_VERB = r"(?P<verb>(?i:said|replied|asked|objected))"
_CUE = re.compile(rf"(?P<cue>{_NAME}\s+{_VERB})\s*[,:]?\s*$")
_LEAD_CUE = re.compile(rf"{_NAME}\s+{_VERB}\s*[,:]?\s*(?=[\"'“‘«])")
_INDIRECT = re.compile(rf"{_NAME}\s+{_VERB}\s+that\s+")
_HEADING = re.compile(r"^\s*(?:SECTION|BOOK|CHAPTER|CANTO|PARVA|HYMN|PART|ADHYAYA)\b[^a-z]*$")
_OPENERS = {'"': '"', "'": "'", "“": "”", "‘": "’", "«": "»"}
_MARKS = "\"'“”‘’«»"
_TRAIL = _MARKS + ".!?" + " \t\r\n"


def _speaker(name):
    if re.match(r"the\s", name, re.IGNORECASE):
        return name
    return speech._speaker(name)


def _clear(phrase):
    if r._clear_argument(phrase):
        return True
    plain = re.sub(r"(?<=[sS])['’](?=\s|$)", "", phrase)
    return plain != phrase and p._clear_argument(phrase) and r._clear_argument(plain)


def _pronoun(phrase):
    return phrase.casefold() in speech._PRONOUNS or phrase.casefold() in p._PRONOUNS


# --- speech regions in the verified source ---------------------------------------------------------------------

def _section(lines, first, last):
    """Return zero-based line indexes bounding the passage's section."""
    start = 0
    for index in range(first - 2, -1, -1):
        if _HEADING.match(lines[index]):
            start = index + 1
            break
    end = len(lines)
    for index in range(last, len(lines)):
        if _HEADING.match(lines[index]):
            end = index
            break
    return start, end


def _letter(char):
    return char.isalpha()


def _regions(source, lines, line_offsets, start_line, end_line):
    """Scan quotation marks and return speech regions with their cues."""
    regions = []
    stack = []
    last_mark = line_offsets[start_line] if start_line < len(line_offsets) else len(source)
    previous_blank = True

    def close_all(limit):
        for region in stack:
            region["limit"] = limit
        stack.clear()

    def open_region(index, char):
        segment = source[max(last_mark, 0):index]
        cue = _CUE.search(segment)
        region = dict(open=index, close=None, limit=None, closer=_OPENERS[char], opener=char,
                      cue=None, line=None, speaker=None, verb=None)
        if cue:
            absolute = last_mark + cue.start("cue")
            region.update(cue=cue["cue"], line=source.count("\n", 0, absolute) + 1,
                          speaker=_speaker(cue["name"]), verb=cue["verb"].casefold())
        regions.append(region)
        stack.append(region)

    def close_region(index, position):
        for region in stack[position + 1:]:
            region["limit"] = index
        region = stack[position]
        region["close"] = index + 1
        del stack[position:]

    for line_index in range(start_line, end_line):
        line = lines[line_index]
        base = line_offsets[line_index]
        if _HEADING.match(line):
            close_all(base)
            last_mark = base + len(line)
            previous_blank = True
            continue
        if not line.strip():
            previous_blank = True
            continue
        column = len(line) - len(line.lstrip())
        if previous_blank and stack:
            # Ganguli repeats the open quotation marks at the start of each paragraph.
            run = column
            while run < len(line) and line[run] in _MARKS:
                run += 1
            marks = line[column:run]
            if marks and len(marks) <= len(stack) and all(
                    mark == region["opener"] for mark, region in zip(marks, stack)):
                column = run
                last_mark = base + run
        previous_blank = False
        for offset in range(column, len(line)):
            char = line[offset]
            if char not in _MARKS:
                continue
            index = base + offset
            before = line[offset - 1] if offset else " "
            after = line[offset + 1] if offset + 1 < len(line) else " "
            top = stack[-1]["closer"] if stack else None
            closers = [region["closer"] for region in stack]
            if char in "'’":
                if _letter(before) and _letter(after):
                    continue
                possessive = before in "sS" and after.isspace() and line[offset + 2:offset + 3].islower()
                if top == char and not before.isspace() and not possessive:
                    close_region(index, len(stack) - 1)
                elif char == "'" and not _letter(before) and not after.isspace():
                    open_region(index, char)
                else:
                    continue
            elif char in "“‘«":
                open_region(index, char)
            elif char in "”»":
                if char not in closers:
                    continue
                close_region(index, len(closers) - 1 - closers[::-1].index(char))
            else:
                if top == '"':
                    close_region(index, len(stack) - 1)
                elif '"' in closers and (after.isspace() or not after.isalnum()) and not before.isspace():
                    close_region(index, len(closers) - 1 - closers[::-1].index('"'))
                elif not after.isspace():
                    open_region(index, char)
                else:
                    continue
            last_mark = index + 1
    limit = line_offsets[end_line] - 1 if end_line < len(line_offsets) else len(source)
    close_all(limit)
    return regions


def _innermost(regions, position):
    found = None
    for region in regions:
        end = region["close"] if region["close"] is not None else region["limit"]
        if region["open"] < position < end and (found is None or region["open"] > found["open"]):
            found = region
    return found


def _crosses(regions, start, end):
    for region in regions:
        bounds = [region["open"], region["close"] if region["close"] is not None else region["limit"]]
        if any(start < bound < end for bound in bounds):
            return True
    return False


# --- clause analysis -------------------------------------------------------------------------------------------

def _body(text, start, end):
    """Strip cues, marks and qualifiers. Return body bounds, qualifier and indirect speaker."""
    qualifier = False
    indirect = None
    while end > start and text[end - 1] in _TRAIL:
        end -= 1
    changed = True
    while changed and start < end:
        changed = False
        while start < end and (text[start] in _MARKS or text[start].isspace()):
            start += 1
            changed = True
        segment = text[start:end]
        for pattern in (_LEAD_CUE, _INDIRECT, _QUALIFIER):
            match = pattern.match(segment)
            if match is None:
                continue
            if pattern is _INDIRECT:
                if indirect is not None:
                    continue
                indirect = (_speaker(match["name"]), match["verb"].casefold())
            elif pattern is _QUALIFIER:
                qualifier = True
            start += match.end()
            changed = True
            break
    return start, end, qualifier, indirect


def _match(body):
    for kind, pattern in _PATTERNS:
        match = pattern.fullmatch(body)
        if match:
            return kind, match
    best = None
    for kind, pattern in _FREE_PATTERNS:
        match = pattern.fullmatch(body)
        if match and (best is None or match.start("verb") < best[1].start("verb")):
            best = kind, match
    return best


def _tree(body):
    """Return (relation, by_passive) from the dependency grammar, or None."""
    tree = d.parse(body)
    found = d.relation(tree) if tree is not None else None
    if found is None:
        return None
    tokens = tree["tokens"]
    root = next(i for i, token in enumerate(tokens) if token["head"] == i)
    agent = any(token["dep"] == "obl:agent" and token["head"] == root for token in tokens)
    return found, agent


def _either(body):
    return _match(body) is not None or _tree(body) is not None


def _resolve(body, include_agents):
    """Combine both parsers. Return (kind, origin, predicate, result, negative, disagree, predicates) or None."""
    old = _match(body)
    new = _tree(body)
    if new is not None and new[1] and not include_agents:
        new = None
    if old is not None:
        kind, match = old
        values = (kind, match["a"], match["verb"], match["b"], bool(match.groupdict().get("neg")))
        disagree = False
        if new is not None:
            tree = new[0]
            disagree = values != (tree["kind"], tree["origin"], tree["predicate"], tree["result"], tree["negative"])
        return values + (disagree, len(_VERBS.findall(body)))
    if new is None:
        return None
    tree = new[0]
    # The grammar admits one lexical predicate; modifiers and auxiliaries are never counted.
    return (tree["kind"], tree["origin"], tree["predicate"], tree["result"], tree["negative"], False, 1)


def _clauses(text, start, end):
    """Return (clause_start, clause_end, unsafe) triples for one sentence."""
    sentence = text[start:end]
    separators = list(_SEPARATOR.finditer(sentence))
    if len(separators) == 1:
        separator = separators[0]
        parts = [(start, start + separator.start()), (start + separator.end(), end)]
        bodies = [_body(text, *part)[:2] for part in parts]
        found = [_either(text[a:b]) for a, b in bodies]
        recognised = [ok or clause.parse(text[a:b]) is not None for ok, (a, b) in zip(found, bodies)]
        if all(recognised) and any(found):
            first_end = start + len(sentence[:separator.start()].rstrip())
            return [(start, first_end, False), (parts[1][0], end, False)]
    return [(start, end, len(separators) > 1)]


def extract(row, verifier, *, include_agents=False):
    """Return verified production and origin records in clause order."""
    if not isinstance(row, dict) or not isinstance(row.get("text"), str):
        raise ValueError("row must be a passage dict with text")
    text = row["text"]
    if not text.strip():
        return []

    verifier.check(row, text)
    lines = verifier.sources[row["source_id"]]
    first, last = row["line_start"], row["line_end"]
    line_offsets = []
    cursor = 0
    for line in lines:
        line_offsets.append(cursor)
        cursor += len(line) + 1
    source = "\n".join(lines)
    original = "\n".join(lines[first - 1:last])
    lead = len(original) - len(original.lstrip())
    base = line_offsets[first - 1] + lead
    if source[base:base + len(text)] != text:
        raise ValueError(f"Unverified quotation for {row['id']}")

    material_issue = p._material_issue(row)
    regions = None
    records = []
    for sentence_start, sentence_end in p._sentence_spans(text):
        sentence = text[sentence_start:sentence_end]
        if not _LEXICON.search(sentence):
            continue
        sentence_flags = set()
        if "?" in sentence:
            sentence_flags.add("question")
        if clause._OBJECTION.search(sentence):
            sentence_flags.add("objection")
        if p._HEDGE.search(sentence) or p._CONDITIONAL.search(sentence):
            sentence_flags.add("uncertain")
        if editorial.is_note(sentence):
            sentence_flags.add("ambiguous")

        clauses = _clauses(text, sentence_start, sentence_end)
        for clause_start, clause_end, unsafe in clauses:
            body_start, body_end, qualifier, indirect = _body(text, clause_start, clause_end)
            if qualifier:
                sentence_flags.add("uncertain")
            found = _resolve(text[body_start:body_end], include_agents)
            if found is None:
                continue
            kind, origin, predicate, result, negative, disagree, predicates = found
            flags = set(sentence_flags)
            if negative:
                flags.add("negative")
            if (unsafe or disagree or not _clear(origin) or not _clear(result) or _pronoun(origin)
                    or _pronoun(result) or predicates > 1
                    or len(clause._CUE.findall(text[body_start:body_end])) > 1):
                flags.add("ambiguous")

            if regions is None:
                start_line, end_line = _section(lines, first, last)
                regions = _regions(source, lines, line_offsets, start_line, end_line)
            absolute_start, absolute_end = base + body_start, base + body_end
            region = _innermost(regions, absolute_start)
            speaker = speech_record = None
            if region is not None:
                speaker = region["speaker"]
                speech_record = dict(start=region["open"], end=region["close"], cue=region["cue"],
                                     line=region["line"])
                if region["cue"] is None or speaker is None or region["close"] is None:
                    flags.add("ambiguous")
                if region["verb"] == "objected":
                    flags.add("objection")
                if region["verb"] == "asked":
                    flags.add("question")
            if _crosses(regions, absolute_start, absolute_end):
                flags.add("ambiguous")
            if indirect is not None:
                speaker, speech_record = indirect[0], None
                flags.add("ambiguous")
                if indirect[1] == "objected":
                    flags.add("objection")
            if material_issue:
                flags.add("ineligible")

            quote = text[clause_start:clause_end]
            verified = dict(verifier.check(row, quote))
            first_line = first + original[:lead + clause_start].count("\n")
            verified.update(quote_start=first_line, quote_end=first_line + quote.count("\n"))
            records.append(dict(
                passage_id=row["id"], source_id=row["source_id"], work=row["work"],
                reference=row["reference"], edition=row["edition"], translator=row["translator"],
                quote=quote, start=clause_start, end=clause_end, sentence=sentence,
                predicate=predicate, origin=origin, result=result, kind=kind,
                speaker=speaker, speech=speech_record,
                flags=[flag for flag in _FLAGS if flag in flags], checks=verified,
            ))
    return records
