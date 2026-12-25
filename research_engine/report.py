"""Offline, script-free view of a retrieval trace."""

import json
from html import escape


STYLE = """
*{box-sizing:border-box}body{background:#f6f5ef;color:#203832;margin:0;font:16px/1.55 system-ui,sans-serif}
main{max-width:950px;margin:auto;padding:40px 5% 80px;overflow-wrap:anywhere}
h1,h2,blockquote{font-family:Georgia,serif;font-weight:400;line-height:1.3}
h1{font-size:clamp(34px,6vw,54px);margin:14px 0}h2{font-size:30px;margin:36px 0 12px}
h3{font-size:17px;margin:0 0 8px}small,code,pre{font:13px/1.55 ui-monospace,monospace}
small{color:#52645f}header{border-top:4px solid #246455;padding:20px 0}
header b{font-size:12px;text-transform:uppercase;letter-spacing:.15em;color:#246455}
article{background:#fffefb;padding:20px;margin:14px 0;border:1px solid #d7ded6;border-radius:8px}
summary{cursor:pointer;color:#246455;font-weight:600}details{margin:12px 0 0}
pre,blockquote{white-space:pre-wrap}blockquote{font-size:20px;line-height:1.55;margin:16px 0}
p{margin:8px 0}a{color:#175d50}ol{padding-left:1.6em;margin-bottom:0}
li{border-top:1px solid #e3e8e2;margin-top:12px;padding-top:12px}
.status{float:right;font-size:14px;color:#795224}.selected{color:#175d50;font-weight:600}
@media(max-width:580px){.status{float:none;display:block}article{padding:14px}main{padding-top:16px}}
"""


def metadata(obj):
    return "<pre>" + escape(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True)) + "</pre>"


def passage(row):
    flags = ", ".join(row["quality_flags"])
    return (
        f'<strong>{escape(row["work"])} · {escape(row["reference"])}</strong><br>'
        f'<small>{escape(row["translator"])} · {escape(row["edition"])}<br>'
        f'{escape(row["source_file"])} · lines {row["line_start"]}–{row["line_end"]}</small>'
        + (f'<p class="warning">{escape(flags)}</p>' if flags else "")
        + f'<blockquote>{escape(row["text"])}</blockquote>'
        + '<details><summary>Source, license and checksums</summary>'
        + metadata({k: v for k, v in row.items() if k != "text"}) + "</details>"
    )


def stage_html(step, number):
    labels = {"probe": "Reading probe", "title": "Named text", "concepts": "Related terms", "exact_reference": "Exact reference", "phrase": "Ordered phrase", "bm25": "BM25 keywords"}
    parts = [
        f'<article><h3>{number:02} &nbsp; {labels[step["method"]]}</h3>',
        f'<code>{escape(step["expression"])}</code>',
        f'<p><small>Ascending order by {", ".join(step["order"])}</small></p><ol>',
    ]
    for item in step["candidates"]:
        rank = item["final_rank"]
        decision = item["decision"]
        status = {"selected": "Kept", "duplicate": "Already kept", "limit": "Limit reached"}[decision]
        if rank:
            status += f' · <a href="#result-{rank}">#{rank}</a>'
        parts.append(
            f'<li><span class="status {decision}">{status}</span>'
            f'<strong>{escape(item["work"])} · {escape(item["reference"])}</strong><br>'
            f'<small>{escape(item["id"])}</small>'
        )
        if "score" in item:
            parts.append(f'<br><code>BM25 {item["score"]}</code><p>{escape(item["snippet"])}</p>')
        parts.append("</li>")
    parts.append("</ol>")
    if not step["candidates"]:
        parts.append("<p>No matches.</p>")
    if step["more_matches"]:
        parts.append("<small>Additional matches fell below this stage’s cutoff.</small>")
    return "".join(parts) + "</article>"


def render_html(trace):
    request = trace["request"]
    index = trace["index"]
    title = request["query"] or request["reference"]
    size = f'{index["passages"]:,} indexed passages' if index else "Index provenance unavailable"
    parts = [
        '<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        f'<title>Retrieval · {escape(title)}</title><style>{STYLE}</style><main>',
        '<header><b>Scripture research &nbsp; / &nbsp; Local search record</b>',
        f'<h1>{escape(title)}</h1>',
        f'<p>{escape(trace.get("guide", {}).get("effective_work") or request["work"] or "All works")} · {size} · '
        f'{len(trace["results"])} results · limit {request["limit"]}</p>',
        '<details><summary>Search settings and index fingerprints</summary>',
        metadata({k: v for k, v in trace.items() if k not in ("steps", "results")}),
        '</details></header><h2>How passages ranked</h2>',
        f'<p>{escape(trace["merge"])}</p>',
        '<p>Lower BM25 scores rank higher within each stage. Brackets mark matched text. '
        'Weights are ' + ", ".join(f'{key} × {val}' for key, val in trace["weights"].items() if val)
        + '.</p>',
    ]
    if not trace["steps"]:
        parts.append("<p>No searchable terms remained after filtering.</p>")
    for number, step in enumerate(trace["steps"], 1):
        parts.append(stage_html(step, number))
    parts.append('<h2>Selected passages</h2>')
    if not trace["results"]:
        parts.append("<p>No passages selected.</p>")
    for rank, result in enumerate(trace["results"], 1):
        parts.append(f'<article id="result-{rank}"><h3>#{rank} · {result["method"]}</h3>')
        parts.append(passage(result["passage"]))
        if result["context"]:
            parts.append(f'<details><summary>Surrounding passages ({len(result["context"])})</summary>')
            for row in result["context"]:
                parts.append("<hr>" + passage(row))
            parts.append("</details>")
        parts.append("</article>")
    return "".join(parts) + "</main></html>"
