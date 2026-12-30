"""Portable HTML research notebook. All source data is escaped and embedded locally."""
from html import escape as e

from .report import passage, metadata, STYLE
from .research import fingerprint
from . import origin_details, origin_html

EXTRA = """
main{max-width:1080px;padding-top:24px}
nav{display:flex;flex-wrap:wrap;gap:8px 18px;margin:12px 0 20px}
nav a{text-decoration:none;border-bottom:1px solid #98bcb0}
h1{font-size:clamp(31px,4vw,48px);max-width:32ch}
.kicker{color:#80522d;font:600 12px system-ui;letter-spacing:.12em;text-transform:uppercase}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:18px 0}
.stats div{padding:10px 14px;border-left:2px solid #9ab6a6}
.stats strong{display:block;font:32px Georgia,serif}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.grid article{margin:2px 0}.grid>*{min-width:0}
aside{border-left:4px solid #ac7339;background:#f5ead8;padding:14px 20px;margin:16px 0}
blockquote{border-left:2px solid #a2b9b1;padding-left:18px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;
padding:9px 6px;border-bottom:1px solid #d9ded9;vertical-align:top}
td:last-child{min-width:65px} .ref{font:600 14px ui-monospace,monospace}
:target{scroll-margin:18px;outline:2px solid #b48248;outline-offset:4px}
summary{padding:4px 0}hr{border:0;border-top:1px solid #d9ded9}
@media(max-width:660px){.grid{grid-template-columns:1fr}.stats{grid-template-columns:1fr 1fr}
table{font-size:12px}td,th{padding:7px 3px}td:last-child{min-width:44px}}
@media print{nav{display:none}article{break-inside:avoid}body{background:white}}
"""


def details(title, content):
    return f"<details><summary>{e(title)}</summary>{content}</details>"


def section(run, prefix):
    a = run["analysis"]
    req = run["request"]
    prefix = e(prefix)
    refs = {r["passage"]["id"]: i for i, r in enumerate(run["evidence"], 1)}

    def links(ids):
        return " ".join(f'<a class="ref" href="#{prefix}-e{refs[pid]}">[{refs[pid]}]</a>' for pid in ids)

    def heading(key, text):
        return f'<h2 id="{prefix}-{key}">{text}</h2>'

    has_propositions = "propositions" in a
    sections = [("plan", "Readings"), ("compare", "Comparison")]
    if has_propositions:
        sections.append(("propositions", "Propositions"))
    sections.extend([("passages", "Evidence"), ("graph", "Graph"),
                     ("science", "Literature"), ("trace", "Search log")])
    scope = run["searches"][0].get("guide", {}).get("effective_work", req["work"]) or "All works"
    parts = [f'<header id="{prefix}"><b>Scripture research &nbsp; / &nbsp; {e(scope)}</b>',
             f'<h1>{e(req["question"])}</h1><nav>']
    for key, text in sections:
        parts.append(f'<a href="#{prefix}-{key}">{text}</a>')
    parts.append('</nav><div class="stats">')
    for n, label in [(len(run["searches"]), "Searches"), (len(refs), "Passages"),
                     (a["checks"]["sources"], "Sources"), (len(a["reviews"]), "Review notes")]:
        parts.append(f'<div><strong>{n}</strong>{label}</div>')
    parts.append('</div></header>')
    if run["evidence"]:
        first = run["evidence"][0]
        parts.append(f'<div class="kicker">First retrieved excerpt</div><blockquote>{e(first["quote"])}</blockquote>')
        p = first["passage"]
        parts.append(f'{links([p["id"]])} {e(p["work"])} · {e(p["reference"])} · {e(p["translator"])}')
        if p["quality_flags"]:
            parts.append(f'<p><small>{e(", ".join(p["quality_flags"]))}</small></p>')
    parts.append(f'<aside>{e(a["conclusion"])}</aside>')
    parts.append(origin_html.render(a.get("origins"), links))
    parts.append(origin_details.render(a, links))
    parts.append(heading("plan", "Competing readings"))
    parts.append('<p>Each search looks for the topic and a cue in the same passage. '
                 'A cue flags wording to inspect. Only a named reviewer assigns support or contradiction.</p>')
    parts.append('<div class="grid">')
    for h in a["readings"]:
        parts.append(f'<article><div class="kicker">{h["id"]} · Hypothesis</div><h3>{e(h["reading"])}</h3>'
                     f'<p>{e(h["question"])}</p><small>{e(", ".join(h["cues"]) or "Direct wording")}</small>'
                     f'<p>Leads &nbsp; {links(h["leads"]) or "None"}</p>')
        for kind, ids in h["reviewed"].items():
            if ids:
                parts.append(f'<p>{kind.title()} &nbsp; {links(ids)}</p>')
        parts.append('</article>')
    parts.append('</div>')
    parts.append(heading("compare", "Comparison and counterevidence"))
    for finding in a["findings"]:
        parts.append(f'<p><b>{e(finding["kind"])}</b> · {e(finding["text"])} {links(finding["ids"])}</p>')
    for c in a["claims"]:
        parts.append(f'<p><b>{c["reading"]}</b> &nbsp; {e(c["statement"])} {links([c["id"]])}</p>')
    for review in a["reviews"]:
        parts.append(f'<article><h3>{e(review["reviewer"])} · {e(review["relation"])} {e(review["reading"])} '
                     f'{links([review["passage_id"]])}</h3><blockquote>{e(review["quote"])}</blockquote>'
                     f'<p>{e(review["note"])}</p>{details("Review details", metadata(review))}</article>')
    if a["shared"]:
        parts.append('<article><h3>Shared wording across works</h3>')
        for concept, works in a["shared"].items():
            parts.append('<p><b>' + e(concept.title()) + '</b> &nbsp; ' +
                         ' · '.join(e(work) + ' ' + links(ids) for work, ids in works.items()) + '</p>')
        parts.append('</article>')
    parts.append('<aside><h3>Checks still needed</h3>')
    for issue in a["issues"]:
        parts.append(f'<p>{e(issue["reason"])} {links(issue["ids"])}</p>')
    parts.append('</aside>')
    if has_propositions:
        parts.append(heading("propositions", "Temporal propositions"))
        parts.append('<p>Wording checks flag how the passage expresses temporal order. '
                     'An accept decision identifies a candidate relation in the wording. '
                     'Interpretation asks what that wording means in context.</p>')
        for prop in a["propositions"]:
            parts.append(f'<article><h3>Wording check · {e(prop["decision"])}</h3>')
            if prop["decision"] == "accept":
                parts.append(f'<p><strong>{e(prop["subject"])} {e(prop["relation"])} '
                             f'{e(prop["object"])}</strong></p>')
            parts.append(f'<p>{e(prop["reason"])}</p>'
                         f'<p>Rule <code>{e(prop["rule_id"])}</code> v{e(str(prop["rule_version"]))} · Polarity {e(prop["polarity"])} '
                         f'· Modality {e(prop["modality"])} · Review status {e(prop["review_status"])}</p>'
                         f'<blockquote>{e(prop["quote"])}</blockquote>'
                         f'<p>Passage character offsets [{e(str(prop["start"]))},{e(str(prop["end"]))})<br>'
                         f'Attribution {e(prop["attribution"])} · Edition {e(prop["edition"])}<br>'
                         f'Evidence {links([prop["passage_id"]])}</p>')
            if prop["reviews"]:
                parts.append('<h4>Review history</h4>')
                for rev in prop["reviews"]:
                    parts.append(f'<p><b>{e(rev["reviewer"])}</b> · {e(rev["decision"])} '
                                 f'· Version {e(rev["version"])}<br>{e(rev["note"])}</p>')
            parts.append(details("Full record and checks", metadata(prop)))
            parts.append('</article>')
        if not a["propositions"]:
            parts.append('<p>No temporal propositions found.</p>')
    parts.append(heading("passages", "Evidence and source checks"))
    parts.append('<p>Each excerpt matches the local transcription and its source checksum. '
                 'Printed editions, interpretation and OCR accuracy require independent review.</p>')
    for rec in run["evidence"]:
        p, checks = rec["passage"], rec["checks"]
        rank = refs[p["id"]]
        parts.append(f'<article id="{prefix}-e{rank}"><div class="kicker">[{rank}] · '
                     f'{e(", ".join(rec["found_by"]))} · {e(p["content_type"])}</div>'
                     f'<h3>{e(p["work"])} · {e(p["reference"])} · {e(p["translator"])}</h3>'
                     f'<small>{e(p["edition"])}<br>{e(p["source_file"])} · '
                     f'lines {checks["quote_start"]}–{checks["quote_end"]}</small>'
                     f'<blockquote>{e(rec["quote"])}</blockquote>')
        if p["quality_flags"]:
            parts.append('<p>' + e(", ".join(p["quality_flags"])) + '</p>')
        parts.append(details("Full passage and attribution", passage(p) + metadata(checks)))
        if rec["context"]:
            parts.append(details("Surrounding passages", "<hr>".join(passage(c) for c in rec["context"])))
        parts.append(f'<p><a href="#{prefix}">Back to question</a></p></article>')
    parts.append(heading("graph", "Evidence graph"))
    graph = a["graph"]
    parts.append(f'<p>{e(graph["legend"])}</p>')
    for node in graph["nodes"]:
        connected = [edge for edge in graph["edges"] if node["id"] in (edge["source"], edge["target"])]
        if not connected:
            continue
        rows = []
        for edge in connected:
            rows.append(f'<tr><td>{e(edge["source"])} → {e(edge["target"])}</td>'
                        f'<td>{e(edge["relation"])}<br>{e(edge["basis"])}<br>'
                        f'{e(edge["attribution"])} · {edge["confidence"]}</td><td>{links(edge["evidence"])}</td></tr>')
        parts.append(details(f'{node["kind"].title()} · {node["label"]} ({len(connected)})',
                             '<table><tr><th>Connection</th><th>Basis</th><th>Source</th></tr>' +
                             ''.join(rows) + '</table>'))
    parts.append(heading("science", "Scientific literature"))
    lit = run["literature"]
    parts.append(f'<p>{lit["matched"]} matches in {lit["total"]} local records. {e(lit["limitation"])}</p>')
    if lit["total"]:
        parts.append(f'<small>{e(lit["rule"])}</small>')
    for result in lit["results"]:
        paper = result["paper"]
        parts.append(f'<article><h3>{e(paper["title"])}</h3><p>{e(paper["authors"])} · '
                     f'{e(paper["citation"])}</p><p>{e(paper["abstract"])}</p>'
                     f'{details("Version and score", metadata(result))}</article>')
    parts.append(heading("trace", "Search log"))
    parts.append('<p>Within a stage, lower BM25 scores rank first. The first occurrence of a passage ID wins. '
                 'The limit applies per search. Repeated hits link to the same evidence.</p>')
    for search in run["searches"]:
        parts.append(f'<article><h3>{e(search["label"])} · {len(search["selected"])} hits</h3>')
        for step in search["steps"]:
            parts.append(f'<p><b>{e(step["method"])}</b> &nbsp; <code>{e(step["expression"])}</code></p>')
            for c in step["candidates"]:
                link = links([c["id"]]) if c["id"] in refs else e(c["id"])
                parts.append(f'<p>{link} <small>#{c["rank"]} · {e(c["decision"])} · '
                             f'{e(str(c.get("score", "exact")))}</small> {e(c.get("snippet",""))}</p>')
            if step["more_matches"]:
                parts.append('<small>Further matches below cutoff</small>')
        parts.append(details("Search settings and decisions", metadata(search)) + '</article>')
    parts.append(details("Provenance and plan", metadata({k: run[k] for k in
                         ("engine", "index", "runtime", "request", "plan", "library", "review_set")})))
    return "".join(parts)


def render_study(run):
    title = e(run["request"]["question"])
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             f'<title>{title}</title><style>{STYLE}{EXTRA}</style><main>',
             '<div class="kicker">Local notebook &nbsp; / &nbsp; ' + fingerprint(run)[:12] + '</div>']
    if run.get("followups"):
        parts.append('<nav><a href="#root">Main study</a>' + ''.join(
            f'<a href="#f{i}">Follow-up {i}</a>' for i, _ in enumerate(run["followups"], 1)) + '</nav>')
    parts.append(section(run, "root"))
    parts.append('<h2>Follow-up queue</h2>')
    for i, item in enumerate(run["queue"], 1):
        action = f'<a href="#f{i}">View result</a>' if i <= len(run["followups"]) else "Pending"
        parts.append(f'<p>{i}. {e(item["question"])} · {action}<br><small>{e(item["reason"])}</small></p>')
    parts.append(f'<p>{e(run["stop"])} Additional unique passages — {run["additional_passages"]}.</p>')
    for i, child in enumerate(run["followups"], 1):
        parts.append(f'<nav><a href="#root">Return to main study</a></nav>' + section(child, f"f{i}"))
    return "".join(parts) + '</main></html>'
