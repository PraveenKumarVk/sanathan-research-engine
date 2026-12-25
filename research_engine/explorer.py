"""Standalone HTML explorer for a knowledge-graph study."""
from html import escape

from .report import STYLE
from .research import fingerprint

_NONE = "<p>None</p>"
_SECTIONS = {
    "graph": "Claim graph",
    "history": "Review history",
    "proofs": "Derived conclusions",
    "conflicts": "Potential conflicts",
    "patterns": "Recurrence across works",
    "comparisons": "Comparison reviews",
    "passages": "Passages",
}
_EXPLORER_STYLE = """
nav{display:flex;flex-wrap:wrap;gap:8px 20px}
dt{font-weight:600}dd{margin:0 0 8px}
:target{scroll-margin:16px;outline:2px solid #246455;outline-offset:4px}
"""


def _text(value):
    if not isinstance(value, str):
        raise ValueError("Expected text in explorer record")
    return escape(value)


def _items(value):
    if not isinstance(value, list):
        raise ValueError("Expected a list in explorer record")
    return value


def _anchor(kind, key):
    return f"{kind}-{fingerprint(key)}"


def _link(target, label):
    return f'<a href="#{target}">{_text(label)}</a>'


def _list(items, tag="ul"):
    content = "".join(f"<li>{item}</li>" for item in items)
    return f"<{tag}>{content}</{tag}>" if content else _NONE


def _fields(*pairs):
    return "<dl>" + "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in pairs) + "</dl>"


def _label(entity_id):
    return entity_id.removeprefix("entity:")


def _overview(study, question):
    queue = _list(
        f'<strong>{_text(item["question"])}</strong><p>{_text(item["reason"])}</p>'
        for item in _items(study["queue"])
    )
    followups = _list(
        _text(child["request"]["question"]) for child in _items(study["followups"])
    )
    nav = "".join(_link(key, title) for key, title in _SECTIONS.items())
    return (
        f'<header><h1>{question}</h1><nav aria-label="Explorer sections">{nav}</nav></header>'
        f'<h2>Follow-up queue</h2>{queue}<h2>Follow-up questions</h2>{followups}'
        f'<h2>Stop reason</h2><p>{_text(study["stop"])}</p>'
    )


def _claim_details(edge, passage_targets):
    record = edge["record"]
    metadata = _fields(
        ("Claim ID", _text(edge["id"])),
        ("Source", _text(edge["source_id"])),
        ("School", _text(edge["school"]) or "Unknown"),
        ("Work", _text(edge["work"])),
        ("Reference", _text(record["reference"])),
        ("Passage", _link(passage_targets[edge["passage_id"]], edge["passage_id"])),
        ("Attribution", _text(record["attribution"])),
        ("Review status", _text(record["review_status"])),
        ("Study IDs", ", ".join(_text(study_id) for study_id in _items(edge["studies"])) or "None"),
    )
    reviews = _list(
        f'<strong>{_text(review["reviewer"])}</strong> · {_text(review["decision"])}'
        f' · Version {_text(review["version"])}<p>{_text(review["note"])}</p>'
        for review in _items(record["reviews"])
    )
    return (
        f'{metadata}<p><strong>Exact quote</strong></p><blockquote>{_text(record["quote"])}</blockquote>'
        f'<p><strong>Reviews</strong></p>{reviews}'
    )


def _graph(claims, claim_targets, entity_targets, passage_targets):
    incoming = {entity: [] for entity in entity_targets}
    outgoing = {entity: [] for entity in entity_targets}
    for claim in claims:
        incoming[claim["object"]].append(claim)
        outgoing[claim["subject"]].append(claim)

    def incoming_edge(claim):
        origin = _link(entity_targets[claim["subject"]], _label(claim["subject"]))
        target = _link(claim_targets[claim["id"]], claim["id"])
        return f'{origin} {_text(claim["relation"])} this entity · {target}'

    def outgoing_edge(claim):
        destination = _link(entity_targets[claim["object"]], _label(claim["object"]))
        return (
            f'{_text(claim["relation"])} {destination}'
            f'<details id="{claim_targets[claim["id"]]}">'
            f'<summary>Claim {_text(claim["id"])}</summary>'
            f'{_claim_details(claim, passage_targets)}</details>'
        )

    return "".join(
        f'<article><h3 id="{target}">{_text(_label(entity))}</h3>'
        f'<h4>Incoming edges</h4>{_list(incoming_edge(c) for c in incoming[entity])}'
        f'<h4>Outgoing edges</h4>{_list(outgoing_edge(c) for c in outgoing[entity])}</article>'
        for entity, target in entity_targets.items()
    )


def _history_entry(edge, passage_targets):
    return (
        f'<article><h3>Claim {_text(edge["id"])}</h3>'
        f'<p>{_text(_label(edge["subject"]))} {_text(edge["relation"])} '
        f'{_text(_label(edge["object"]))}</p>'
        f'{_claim_details(edge, passage_targets)}</article>'
    )


def _proof(proof, claim_targets, entity_targets):
    def endpoint(entity):
        if entity in entity_targets:
            return _link(entity_targets[entity], _label(entity))
        return _text(_label(entity))

    premises = _list(
        (_link(claim_targets[claim_id], claim_id) for claim_id in _items(proof["premises"])),
        "ol",
    )
    return (
        f'<p><strong>{endpoint(proof["subject"])} precedes {endpoint(proof["object"])}</strong></p>'
        + _fields(
            ("Rule", _text(proof["rule"])),
            ("Source", _text(proof["source_id"])),
            ("School", _text(proof["school"]) or "Unknown"),
            ("Premises", premises),
        )
    )


def _conflict(conflict, claim_targets, entity_targets):
    return (
        f'<article><h3>{_text(conflict["status"].capitalize())}</h3>'
        f'<h4>Forward path</h4>{_proof(conflict["forward"], claim_targets, entity_targets)}'
        f'<h4>Reverse path</h4>{_proof(conflict["reverse"], claim_targets, entity_targets)}</article>'
    )


def _pattern(pattern, work_targets, passage_targets, passages):
    key = _items(pattern["key"])
    if len(key) == 2 and key[0] == "concept":
        title = "Concept · " + _text(key[1].removeprefix("concept:"))
    elif len(key) == 4 and key[0] == "relation":
        title = f'Relation · {_text(_label(key[1]))} {_text(key[2])} {_text(_label(key[3]))}'
    else:
        raise ValueError("Invalid recurrence key")

    works = _list(_link(work_targets[work], work) for work in _items(pattern["works"]))
    references = _list(
        _link(passage_targets[pid], f'{passages[pid]["work"]} {passages[pid]["reference"]} ({pid})')
        for pid in _items(pattern["passages"])
    )
    return f'<article><h3>{title}</h3><h4>Works</h4>{works}<h4>Passages</h4>{references}</article>'


def _comparison(item, claim_targets):
    review, paper = item["review"], item["paper"]
    return (
        f'<article><h3>{_text(paper["title"])}</h3>'
        + _fields(
            ("Claim", _link(claim_targets[item["claim_id"]], item["claim_id"])),
            ("Paper citation", _text(paper["citation"])),
            ("Paper version", _text(paper["version"])),
            ("Excerpt", f'<blockquote>{_text(review["excerpt"])}</blockquote>'),
            ("Comparison reviewer", _text(review["reviewer"])),
            ("Category", _text(review["category"])),
            ("Method reported by the reviewer", _text(review["method"])),
            ("Finding reported by the reviewer", _text(review["finding"])),
            ("Limitation reported by the reviewer", _text(review["limitation"])),
            ("Reviewer note", _text(review["note"])),
        )
        + "</article>"
    )


def _passage(pid, row, target):
    return (
        f'<article id="{target}"><h4>{_text(row["reference"])}</h4>'
        + _fields(
            ("Passage ID", _text(pid)),
            ("Source", _text(row["source_id"])),
            ("Translator", _text(row["translator"])),
        )
        + f'<blockquote>{_text(row["text"])}</blockquote></article>'
    )


def _render(study, snapshot, proofs, conflicts, patterns, comparisons):
    question = _text(study["request"]["question"])
    claims, history = _items(snapshot["claims"]), _items(snapshot["history"])
    passages = snapshot["passages"]

    claim_targets = {c["id"]: _anchor("claim", c["id"]) for c in claims}
    if len(claim_targets) != len(claims):
        raise ValueError("Duplicate confirmed claim ID")
    entities = dict.fromkeys(c[end] for c in claims for end in ("subject", "object"))
    entity_targets = {entity: _anchor("entity", entity) for entity in sorted(entities)}
    passage_targets = {pid: _anchor("passage", pid) for pid in passages}

    work_passages = {}
    for pid, row in passages.items():
        work_passages.setdefault(row["work"], []).append(pid)
    for pattern in _items(patterns):
        for work in _items(pattern["works"]):
            work_passages.setdefault(work, [])
    work_targets = {work: _anchor("work", work) for work in work_passages}

    recurrence = "".join(_pattern(p, work_targets, passage_targets, passages) for p in patterns)
    if recurrence:
        recurrence = '<p>Recurring wording may reflect textual dependence between works.</p>' + recurrence

    content = {
        "graph": _graph(claims, claim_targets, entity_targets, passage_targets),
        "history": "".join(_history_entry(edge, passage_targets) for edge in history),
        "proofs": "".join(f'<article>{_proof(p, claim_targets, entity_targets)}</article>'
                          for p in _items(proofs)),
        "conflicts": "".join(_conflict(c, claim_targets, entity_targets) for c in _items(conflicts)),
        "patterns": recurrence,
        "comparisons": "".join(_comparison(c, claim_targets) for c in _items(comparisons)),
        "passages": "".join(
            f'<section><h3 id="{work_targets[work]}">{_text(work)}</h3>'
            + ("".join(_passage(pid, passages[pid], passage_targets[pid]) for pid in pids) or _NONE)
            + '</section>'
            for work, pids in sorted(work_passages.items())
        ),
    }
    sections = "".join(
        f'<section id="{key}"><h2>{title}</h2>{content[key] or _NONE}</section>'
        for key, title in _SECTIONS.items()
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{question}</title><style>{STYLE}{_EXPLORER_STYLE}</style></head>'
        f'<body><main>{_overview(study, question)}{sections}</main></body></html>'
    )


def render(study, snapshot, proofs, conflicts, patterns, comparisons):
    """Render the study and its graph analyses as a self-contained HTML document."""
    try:
        return _render(study, snapshot, proofs, conflicts, patterns, comparisons)
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError(f"Invalid explorer record: {exc}") from exc
