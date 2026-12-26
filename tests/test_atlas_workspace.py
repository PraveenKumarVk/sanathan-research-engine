"""Headless structural tests for research_engine.workspace (no browser, literal data)."""
import copy
import json
import re
from html.parser import HTMLParser

import pytest

from research_engine import workspace

EVIL = '</script><img src=x onerror="alert(1)"><!-- & \u2028 "quoted" \'single\' </SCRIPT>'
SCHOOL = "Advaita"


def passage(pid, text, reference="1.1", source="s1"):
    return dict(id=pid, source_id=source, work="Work", reference=reference, edition="Ed 1900",
                translator="A. Translator", text=text, partition="chunks_text.jsonl", quality_flags=[])


def record(rid, pid, subject, relation, obj, quote, status="confirmed", school=SCHOOL):
    return dict(id=rid, passage_id=pid, source_id="s1", reference="1.1", edition="Ed 1900",
                attribution="A. Translator", quote=quote, start=0, end=len(quote), subject=subject,
                relation=relation, object=obj, polarity="positive", modality="asserted",
                decision="accept", reason="Directly affirmed.", rule_id="causes", rule_version=1, version=1,
                checks={"transcription_match": True}, review_status=status, school=school,
                reviews=[dict(id=rid, quote=quote, reviewer="Amy", school=school, decision="confirm")])


def edge_of(rec):
    return {k: rec[k] for k in ("id", "source_id", "passage_id", "relation", "review_status", "school",
                                "subject", "object")}


def make_graph(evil=False):
    quote = EVIL if evil else "Fire causes smoke."
    r1 = record("e1", "p1", "entity:fire", "CAUSES", "entity:smoke", quote)
    r2 = record("e2", "p2", "entity:smoke", "PRECEDES", "entity:ash", "Ash is later than smoke.")
    graph = dict(index={}, scanned=3, skipped=0,
                 passages={"p1": passage("p1", quote, reference=EVIL if evil else "1.1"),
                           "p2": passage("p2", "Ash is later than smoke."),
                           "p3": passage("p3", "Silence fills the hall. Atman.", "1.3")},
                 mentions={"p1": [], "p2": [],
                           "p3": [dict(id="concept:atman:advaita", concept="atman", school="Advaita",
                                       gloss=EVIL if evil else "self ultimately identical with Brahman")]},
                 records=[r1, r2], edges=[edge_of(r1), edge_of(r2)])
    proofs = [dict(source_id="s1", school=SCHOOL, subject="entity:fire", relation="CAUSE_THEN_ORDER",
                   object="entity:ash", steps=["e1", "e2"], passages=["p1", "p2"]),
              dict(source_id="s1", school=SCHOOL, subject="entity:fire", relation="CAUSES",
                   object="entity:smoke", steps=["e1"], passages=["p1"])]
    results = [dict(query=dict(source_id="s1", school=SCHOOL, subject="entity:fire",
                               relation="CAUSE_THEN_ORDER", object="entity:ash"),
                    assessment=dict(support=[proofs[0]], alternatives=[], status="supported"))]
    leads = [dict(source_id="s1", school=SCHOOL, subject="entity:fire", relation="CAUSE_THEN_ORDER",
                  object="entity:ash", passages=["p1", "p2"],
                  question="What evidence challenges entity:fire CAUSE_THEN_ORDER entity:ash in s1 (Advaita)?")]
    return graph, proofs, results, leads


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.elements, self.scripts, self.styles, self._open = [], [], [], [], None
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.elements.append((tag, dict(attrs)))
        if tag in ("script", "style"):
            self._open = [tag, dict(attrs), ""]

    def handle_endtag(self, tag):
        if self._open and self._open[0] == tag:
            (self.scripts if tag == "script" else self.styles).append(tuple(self._open[1:]))
            self._open = None

    def handle_data(self, data):
        if self._open:
            self._open[2] += data
        else:
            self.text.append(data)


def parse(html):
    page = Page()
    page.feed(html)
    page.close()
    return page


def render(evil=False):
    graph, proofs, results, leads = make_graph(evil)
    return workspace.render(graph, proofs, results, leads)


def data_scripts(page):
    return [body for attrs, body in page.scripts if "json" in (attrs.get("type") or "").lower()]


def code_scripts(page):
    return [body for attrs, body in page.scripts if "json" not in (attrs.get("type") or "").lower()]


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def embedded_strings(page):
    found = set()
    for body in data_scripts(page):
        found.update(strings(json.loads(body)))
    return found


def descriptor(attrs):
    return " ".join(str(attrs.get(k, "")) for k in ("id", "name", "aria-label", "title", "placeholder",
                                                   "data-filter", "data-control")).lower()


def has_svg(html, page):
    return "svg" in page.tags or ("createElementNS" in html and "svg" in html)


def test_returns_standalone_html_document():
    html = render()
    assert isinstance(html, str)
    assert html.lstrip().lower().startswith("<!doctype html")
    page = parse(html)
    for tag in ("html", "head", "body", "title", "style", "script"):
        assert tag in page.tags, tag
    assert has_svg(html, page)
    assert any(t == "meta" and a.get("charset", "").lower() == "utf-8" for t, a in page.elements)
    assert page.styles and code_scripts(page) and data_scripts(page)


def test_render_is_deterministic_and_does_not_mutate_inputs():
    graph, proofs, results, leads = make_graph()
    snapshot = copy.deepcopy((graph, proofs, results, leads))
    first = workspace.render(graph, proofs, results, leads)
    assert workspace.render(graph, proofs, results, leads) == first
    assert (graph, proofs, results, leads) == snapshot


def test_filter_controls_exist_for_source_school_relation_and_review_status():
    page = parse(render())
    controls = [(t, a) for t, a in page.elements if t in ("select", "input")]
    for word in ("source", "school", "relation", "status"):
        matching = [(t, a) for t, a in controls if word in descriptor(a)]
        assert matching, "no control for " + word
        assert any(t == "select" for t, a in matching), "filter %s should be a select" % word


def test_controls_are_labelled_for_accessibility():
    page = parse(render())
    labels = {a.get("for") for t, a in page.elements if t == "label"}
    for tag, attrs in page.elements:
        if tag in ("select", "input", "button"):
            assert attrs.get("aria-label") or attrs.get("id") in labels or tag == "button" or attrs.get("title"), attrs


def test_passage_search_and_pagination_controls():
    page = parse(render())
    search = [a for t, a in page.elements if t == "input" and "passage" in descriptor(a)]
    assert search and all((a.get("type") or "text") in ("search", "text") for a in search)
    lowered = render().lower()
    assert "next" in lowered and "prev" in lowered and "page" in lowered


def test_static_svg_is_labelled_for_accessibility():
    page = parse(render())
    svgs = [a for t, a in page.elements if t == "svg"]
    assert all(a.get("role") or a.get("aria-label") or a.get("aria-labelledby") for a in svgs)


def test_javascript_wiring_keyboard_events_and_dom_safety():
    script = "\n".join(code_scripts(parse(render())))
    assert "addEventListener" in script
    for event in ("click", "keydown", "change", "input"):
        assert event in script, event
    assert re.search(r"tabindex|tabIndex", script)
    assert "textContent" in script
    assert re.search(r"createElementNS|svg", script, re.I)
    assert re.search(r"\b50\b", script)
    assert re.search(r"JSON\.parse", script) and re.search(r"getElementById|querySelector", script)
    for banned in ("eval(", "new Function", "document.write", "insertAdjacentHTML", "outerHTML", "srcdoc"):
        assert banned not in script, banned
    assert not re.search(r"innerHTML\s*[+]?=\s*(?!['\"`]{2}\s*[;,)\n])", script)


def test_no_external_resources_or_network_calls():
    html = render()
    page = parse(html)
    for tag, attrs in page.elements:
        assert tag not in ("link", "img", "iframe", "object", "embed", "audio", "video", "source", "base")
        for key in ("src", "href", "action", "poster", "srcset", "data"):
            if key in attrs:
                assert attrs[key].startswith("#") or attrs[key] == "", (tag, key, attrs[key])
    for url in re.findall(r"https?://[^\s\"'<>)]+", html):
        assert url == "http://www.w3.org/2000/svg", url
    body = html + "\n".join(b for _, b in page.styles)
    assert "@import" not in body and not re.search(r"url\(\s*['\"]?(?!#|data:)", body)
    for banned in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "EventSource", "import(",
                   "importScripts", "navigator.", "localStorage", "indexedDB"):
        assert banned not in html, banned


def test_embedded_data_contains_graph_proofs_results_and_leads():
    page = parse(render())
    found = embedded_strings(page)
    for expected in ("e1", "e2", "p1", "p2", "p3", "entity:fire", "entity:ash", "CAUSE_THEN_ORDER",
                     "Fire causes smoke.", "Silence fills the hall. Atman.", "supported", "Advaita",
                     "What evidence challenges entity:fire CAUSE_THEN_ORDER entity:ash in s1 (Advaita)?",
                     "concept:atman:advaita", "self ultimately identical with Brahman", "Directly affirmed.",
                     "A. Translator", "Ed 1900", "Amy"):
        assert expected in found, expected


def test_every_linked_passage_resolves_to_embedded_passage_details():
    graph, proofs, results, leads = make_graph()
    page = parse(workspace.render(graph, proofs, results, leads))
    payload = [json.loads(b) for b in data_scripts(page)]
    flat = json.dumps(payload)
    for pid in ("p1", "p2"):
        assert flat.count(json.dumps(pid)) >= 3
    known = set(graph["passages"])
    assert {p for proof in proofs for p in proof["passages"]} <= known
    assert {p for lead in leads for p in lead["passages"]} <= known


def test_mixed_paths_labelled_exploratory_and_glosses_provisional():
    text = " ".join(parse(render()).text + [b for _, b in parse(render()).scripts]).lower()
    assert "exploratory" in text
    assert "provisional" in text


def test_empty_states_render_without_error():
    empty = dict(index={}, scanned=0, skipped=0, passages={}, mentions={}, records=[], edges=[])
    html = workspace.render(empty, [], [], [])
    page = parse(html)
    assert html.lstrip().lower().startswith("<!doctype html") and has_svg(html, page)
    everything = (html + " ".join(page.text)).lower()
    assert re.search(r"\bno\b[^.]{0,40}\b(edges?|passages?|proofs?|results?|questions?|leads?|matches|matching)\b",
                     everything)
    assert re.search(r"\b(isolated|passages?)\b", everything)


def test_embedded_json_and_html_are_escaped_against_injection():
    html = render(evil=True)
    page = parse(html)
    lowered = html.lower()
    assert lowered.count("<script") == lowered.count("</script")
    assert "img" not in page.tags and "onerror" not in {k for _, a in page.elements for k in a}
    assert not re.search(r"<img", lowered)
    for body in data_scripts(page):
        assert "</" not in body and "<!--" not in body
        json.loads(body)
    found = embedded_strings(page)
    assert EVIL in found
    assert "\n".join(code_scripts(page)).count(EVIL) == 0
    assert EVIL not in html


def test_untrusted_text_is_never_placed_in_static_markup():
    html = render(evil=True)
    assert "alert(1)" not in re.sub(r"<script[^>]*type=[\"']application/json[\"'][^>]*>.*?</script>", "",
                                    html, flags=re.S | re.I)


def test_many_edges_render_and_stay_in_embedded_data():
    graph, proofs, results, leads = make_graph()
    for n in range(120):
        graph["passages"]["q%d" % n] = passage("q%d" % n, "Text %d." % n)
        graph["edges"].append(dict(id="x%d" % n, source_id="s1", passage_id="q%d" % n, relation="PRECEDES",
                                   review_status="unreviewed", school="", subject="entity:a%d" % n,
                                   object="entity:b%d" % n))
    html = workspace.render(graph, proofs, results, leads)
    page = parse(html)
    found = embedded_strings(page)
    assert {"x0", "x119", "q119"} <= found
    assert len(html) < 5_000_000
    assert len([t for t in page.tags if t in ("circle", "path", "line")]) < 50
