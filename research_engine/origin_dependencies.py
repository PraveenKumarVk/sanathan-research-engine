"""Deterministic English dependency grammar for one origin clause.

parse(body) returns {body, tokens} or None. Each token has text, start, end, head and dep. Heads are zero-based
token indices and the sole root points to itself. relation(tree) follows the labelled arcs of such a tree and
returns None or {kind, origin, predicate, result, negative}. Arguments are exact slices of the original body.
"""
import re

GRAMMAR_VERSION = "origin-dependencies/1"

_TOKEN = re.compile(r"\w+(?=n't)|n't|\w+|[^\w\s]")

_DETERMINERS = frozenset({"the", "a", "an", "this", "that", "these", "those"})
_BE = frozenset({"is", "are", "was", "were"})
_DO = frozenset({"do", "does", "did"})
_NEGATIONS = frozenset({"not", "never", "n't"})
_PREPOSITIONS = {"from": "obl:from", "by": "obl:agent"}
_ADVERBS = frozenset({"always", "often", "ever", "still", "thus", "then", "once", "soon", "again", "forth", "now",
                      "also"})
_CLOSED = _DETERMINERS | _BE | _DO | _NEGATIONS | set(_PREPOSITIONS) | _ADVERBS | {
    "and", "or", "but", "nor", "be", "been", "being", "am", "has", "have", "had", "who", "which", "whom"}
_PUNCT = frozenset({",", ";", ".", "!", ":"})

# form -> (lemma, set of inflection roles)
_VERBS = {}


def _add(lemma, base, third, past, participle):
    for form, role in ((base, "base"), (third, "third"), (past, "past"), (participle, "part")):
        if form:
            _VERBS.setdefault(form, (lemma, set()))[1].add(role)


_add("produce", "produce", "produces", "produced", "produced")
_add("spring", "spring", "springs", "sprang", "sprung")
_add("flow", "flow", "flows", "flowed", "flowed")
_add("arise", "arise", "arises", "arose", "arisen")
_add("proceed", "proceed", "proceeds", "proceeded", "proceeded")
_add("emerge", "emerge", "emerges", "emerged", "emerged")
_add("bear", None, None, None, "born")

_KINDS = {"produce": "production", "bear": "origin", "spring": "origin", "flow": "origin", "arise": "origin",
          "proceed": "origin", "emerge": "origin"}
_INTRANSITIVE = frozenset({"spring", "flow", "arise", "proceed", "emerge"})


def _fold(text):
    return text.casefold()


def _is_word(text):
    return bool(re.fullmatch(r"\w+", text))


def _is_adverb(text, first):
    folded = _fold(text)
    if folded in _ADVERBS:
        return True
    if folded in _CLOSED or folded in _VERBS or not folded.endswith("ly") or len(folded) < 5:
        return False
    # A title-case -ly word inside the clause reads as a name, not as an adverb.
    return first or not (text[:1].isupper() and text[1:].islower())


def _is_noun(text):
    return _is_word(text) and _fold(text) not in _CLOSED


def _participle_like(text):
    folded = _fold(text)
    return _is_noun(text) and len(folded) > 4 and folded.endswith("ed") and folded not in _VERBS


class _Fail(Exception):
    pass


def _noun_phrase(texts, items, position, stop):
    """Parse DET? NOUN+ (acl)? from items[position:stop]. Return (phrase, next position)."""
    phrase = {"det": None, "words": [], "acl": None}
    if position < stop and _fold(texts[items[position]]) in _DETERMINERS:
        phrase["det"] = items[position]
        position += 1
    while position < stop and _is_noun(texts[items[position]]):
        here = items[position]
        if (phrase["words"] and _participle_like(texts[here]) and position + 1 < stop
                and _fold(texts[items[position + 1]]) == "by"):
            agent, after = _noun_phrase(texts, items, position + 2, stop)
            phrase["acl"] = {"verb": here, "case": items[position + 1], "agent": agent}
            position = after
            break
        phrase["words"].append(here)
        position += 1
    if not phrase["words"]:
        raise _Fail
    return phrase, position


def _constituents(texts, items):
    """Split a region (token indices without punctuation) into noun phrases and prepositional phrases."""
    found, position = [], 0
    while position < len(items):
        folded = _fold(texts[items[position]])
        if folded in _PREPOSITIONS:
            case = items[position]
            phrase, position = _noun_phrase(texts, items, position + 1, len(items))
            found.append(("pp", case, phrase, folded))
        else:
            phrase, position = _noun_phrase(texts, items, position, len(items))
            found.append(("np", None, phrase, None))
    return found


def _region(texts, indices):
    """Parse a region split at punctuation. Return (constituents, punctuation indices)."""
    found, punct, segment = [], [], []
    for index in indices + [None]:
        if index is None or texts[index] in _PUNCT:
            if segment:
                found.extend(_constituents(texts, segment))
            segment = []
            if index is not None:
                punct.append(index)
        elif _is_word(texts[index]):
            segment.append(index)
        else:
            raise _Fail
    return found, punct


def _main_verb(texts):
    candidates = [i for i, text in enumerate(texts) if _fold(text) in _VERBS
                  and not (i and _fold(texts[i - 1]) in _DETERMINERS)]
    if candidates:
        return candidates
    generic = []
    for i, text in enumerate(texts):
        if not _participle_like(text):
            continue
        j = i - 1
        while j >= 0 and (_fold(texts[j]) in _NEGATIONS or _is_adverb(texts[j], j == 0)):
            j -= 1
        if j >= 0 and _fold(texts[j]) in _BE:
            generic.append(i)
    return generic


def _build(body, spans):
    texts = [text for text, _, _ in spans]
    candidates = _main_verb(texts)
    if len(candidates) != 1:
        raise _Fail
    verb = candidates[0]
    deps = [None] * len(texts)
    heads = [None] * len(texts)

    def attach(index, head, dep):
        if deps[index] is not None:
            raise _Fail
        heads[index], deps[index] = head, dep

    attach(verb, verb, "root")
    # Verb group: auxiliaries, negation, adverbs and punctuation on either side of the lexical verb.
    left = verb
    while left > 0:
        text = texts[left - 1]
        folded = _fold(text)
        if folded in _BE or folded in _DO or folded in _NEGATIONS or text in _PUNCT or _is_adverb(text, left == 1):
            left -= 1
        else:
            break
    right = verb + 1
    while right < len(texts) and (_is_adverb(texts[right], False) or texts[right] in _PUNCT):
        right += 1
    group = [i for i in range(left, right) if i != verb]
    be = [i for i in group if _fold(texts[i]) in _BE]
    do = [i for i in group if _fold(texts[i]) in _DO]
    negations = [i for i in group if _fold(texts[i]) in _NEGATIONS]
    if len(be) > 1 or len(do) > 1 or (be and do) or len(negations) > 1:
        raise _Fail
    if any(i > verb for i in be + do + negations):
        raise _Fail
    roles = _VERBS.get(_fold(texts[verb]), (None, {"part"}))[1]
    passive = bool(be)
    if passive and "part" not in roles:
        raise _Fail
    if do and "base" not in roles:
        raise _Fail
    if not passive and not do and not roles & {"base", "third", "past"}:
        raise _Fail
    for i in group:
        if i in be:
            attach(i, verb, "aux:pass")
        elif i in do:
            attach(i, verb, "aux")
        elif i in negations:
            attach(i, verb, "neg")
        elif texts[i] in _PUNCT:
            attach(i, verb, "punct")
        else:
            attach(i, verb, "advmod")

    before, before_punct = _region(texts, list(range(0, left)))
    after, after_punct = _region(texts, list(range(right, len(texts))))
    for i in before_punct + after_punct:
        attach(i, verb, "punct")

    # "From A B verb": one leading from-phrase of exactly two bare words holds both the origin and the subject.
    if (not passive and not after and len(before) == 1 and before[0][0] == "pp" and before[0][3] == "from"):
        phrase = before[0][2]
        if phrase["acl"] is None and len(phrase["words"]) == 2:
            first, second = phrase["words"]
            before = [("pp", before[0][1], {"det": phrase["det"], "words": [first], "acl": None}, "from"),
                      ("np", None, {"det": None, "words": [second], "acl": None}, None)]
        elif phrase["words"]:
            raise _Fail

    nps_before = [c for c in before if c[0] == "np"]
    nps_after = [c for c in after if c[0] == "np"]
    pps = [c for c in before + after if c[0] == "pp"]
    if len(pps) > 1 or len(nps_before) > 1 or len(nps_after) > 1:
        raise _Fail
    if passive:
        if nps_before and nps_after:
            raise _Fail
        for c in nps_before + nps_after:
            _place(texts, c[2], verb, "nsubj:pass", attach)
    else:
        if pps and pps[0][3] != "from":
            raise _Fail
        if nps_before:
            _place(texts, nps_before[0][2], verb, "nsubj", attach)
            if nps_after:
                _place(texts, nps_after[0][2], verb, "obj", attach)
        elif nps_after:
            _place(texts, nps_after[0][2], verb, "nsubj", attach)
    for _, case, phrase, preposition in pps:
        head = _place(texts, phrase, verb, _PREPOSITIONS[preposition], attach)
        attach(case, head, "case")

    if any(dep is None for dep in deps):
        raise _Fail
    return [{"text": text, "start": start, "end": end, "head": heads[i], "dep": deps[i]}
            for i, (text, start, end) in enumerate(spans)]


def _place(texts, phrase, head, dep, attach):
    noun = phrase["words"][-1]
    attach(noun, head, dep)
    if phrase["det"] is not None:
        attach(phrase["det"], noun, "det")
    for word in phrase["words"][:-1]:
        attach(word, noun, "amod" if texts[word][:1].islower() else "compound")
    acl = phrase["acl"]
    if acl is not None:
        attach(acl["verb"], noun, "acl")
        agent = _place(texts, acl["agent"], acl["verb"], "obl:agent", attach)
        attach(acl["case"], agent, "case")
    return noun


def parse(body):
    """Return the dependency tree of one clause body, or None for unsupported input."""
    if not isinstance(body, str) or not body.strip():
        return None
    spans = [(m.group(), m.start(), m.end()) for m in _TOKEN.finditer(body)]
    try:
        tokens = _build(body, spans)
    except _Fail:
        return None
    return {"body": body, "tokens": tokens}


def _valid(tree):
    if not isinstance(tree, dict) or not isinstance(tree.get("body"), str):
        return None
    tokens = tree.get("tokens")
    if not isinstance(tokens, list) or not tokens:
        return None
    for token in tokens:
        if not isinstance(token, dict) or type(token.get("head")) is not int or not 0 <= token["head"] < len(tokens):
            return None
        if type(token.get("start")) is not int or type(token.get("end")) is not int:
            return None
        if not isinstance(token.get("dep"), str):
            return None
    roots = [i for i, token in enumerate(tokens) if token["head"] == i]
    if len(roots) != 1 or tokens[roots[0]]["dep"] != "root":
        return None
    for index in range(len(tokens)):
        seen, here = set(), index
        while tokens[here]["head"] != here:
            if here in seen:
                return None
            seen.add(here)
            here = tokens[here]["head"]
    return roots[0]


def _children(tokens, head):
    return [i for i, token in enumerate(tokens) if token["head"] == head and i != head]


def _phrase(tree, head):
    tokens = tree["tokens"]
    keep, stack = [], [head]
    while stack:
        here = stack.pop()
        keep.append(here)
        stack.extend(i for i in _children(tokens, here) if tokens[i]["dep"] not in ("case", "acl", "punct"))
    keep.sort()
    if keep != list(range(keep[0], keep[-1] + 1)):
        return None
    start, end = tokens[keep[0]]["start"], tokens[keep[-1]]["end"]
    if not 0 <= start < end <= len(tree["body"]):
        return None
    return tree["body"][start:end]


def relation(tree):
    """Follow the labelled arcs of a tree. Return {kind, origin, predicate, result, negative} or None."""
    root = _valid(tree)
    if root is None:
        return None
    tokens = tree["tokens"]
    body = tree["body"]
    verb = tokens[root]
    if not 0 <= verb["start"] < verb["end"] <= len(body):
        return None
    predicate = body[verb["start"]:verb["end"]]
    lemma, roles = _VERBS.get(_fold(predicate), (None, set()))
    if lemma is None:
        return None
    arcs = {}
    for i in _children(tokens, root):
        arcs.setdefault(tokens[i]["dep"], []).append(i)
    if set(arcs) - {"nsubj", "obj", "nsubj:pass", "aux:pass", "obl:agent", "obl:from", "aux", "neg", "advmod",
                    "punct"}:
        return None
    if any(len(v) > 1 for k, v in arcs.items() if k not in ("advmod", "punct")):
        return None
    one = {k: v[0] for k, v in arcs.items()}
    passive = "aux:pass" in one or "nsubj:pass" in one
    if passive:
        if "nsubj" in one or "obj" in one or "nsubj:pass" not in one:
            return None
        sources = [one[k] for k in ("obl:agent", "obl:from") if k in one]
        if len(sources) != 1 or "part" not in roles:
            return None
        if lemma == "bear" and "obl:from" not in one:
            return None
        if lemma != "produce" and lemma != "bear":
            return None
        origin, result = sources[0], one["nsubj:pass"]
    else:
        if "nsubj" not in one or "obl:agent" in one or lemma == "bear":
            return None
        if lemma in _INTRANSITIVE:
            if "obj" in one or "obl:from" not in one:
                return None
            origin, result = one["obl:from"], one["nsubj"]
        else:
            if "obj" not in one or "obl:from" in one:
                return None
            origin, result = one["nsubj"], one["obj"]
    origin_text, result_text = _phrase(tree, origin), _phrase(tree, result)
    if origin_text is None or result_text is None:
        return None
    return {"kind": _KINDS[lemma], "origin": origin_text, "predicate": predicate, "result": result_text,
            "negative": "neg" in one}
