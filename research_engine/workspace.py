"""Render a standalone offline HTML research workspace."""

import json


def render(graph, proofs, results, leads):
    """Return one self-contained HTML string for the graph, proofs, results and leads."""
    payload = json.dumps(
        {"graph": graph, "proofs": proofs, "results": results, "leads": leads},
        ensure_ascii=True,
        separators=(",", ":"),
    )
    # Script elements are raw text, even when their type is application/json.
    payload = payload.translate({ord("<"): r"\u003c", ord(">"): r"\u003e", ord("&"): r"\u0026"})
    return _PAGE.replace("<!-- WORKSPACE_DATA -->", payload, 1)


_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Research Atlas</title>
<style>
  :root {
    color-scheme: light;
    --ink: #182822;
    --muted: #43574d;
    --line: #cad6ce;
    --surface: #fff;
    --accent: #176044;
    --selected: #e3f3e9;
    font: 100%/1.5 system-ui, sans-serif;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: #f3f6f2; color: var(--ink); }
  main { max-width: 90rem; margin: auto; padding: clamp(.75rem, 3vw, 2.5rem); }
  h1, h2, h3, h4, p { margin: 0 0 .65rem; }
  h1, h2 { font-family: Georgia, serif; line-height: 1.15; }
  h1 { font-size: clamp(2rem, 5vw, 3.2rem); margin-bottom: 1.5rem; }
  h2 { font-size: 1.55rem; }
  h3 { margin-top: .85rem; }
  ul, ol { margin: .4rem 0 .8rem; padding-left: 1.45rem; }
  li + li { margin-top: .45rem; }
  button, select, input { font: inherit; color: inherit; }
  button, select, input[type="search"] {
    background: var(--surface); border: 1px solid var(--line); border-radius: .35rem;
    min-height: 2.5rem; padding: .35rem .65rem;
  }
  button { cursor: pointer; text-align: left; overflow-wrap: anywhere; }
  button:disabled { color: var(--muted); cursor: default; opacity: .7; }
  button:hover:enabled, button[aria-pressed="true"] {
    background: var(--selected); border-color: var(--accent);
  }
  :focus-visible, #detail-title:focus { outline: 3px solid var(--accent); outline-offset: 3px; }
  .layout { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
  .panel {
    margin-bottom: 1rem; background: var(--surface); border: 1px solid var(--line);
    border-radius: .65rem; padding: clamp(.8rem, 2vw, 1.2rem); overflow-wrap: anywhere;
  }
  .filters, .pagination { display: flex; flex-wrap: wrap; gap: .65rem; align-items: end; }
  .filters { margin-bottom: 1rem; }
  .filters label { display: grid; gap: .25rem; min-width: 0; flex: 1 1 8rem; }
  select { width: 100%; }
  .pagination { align-items: center; margin: .8rem 0; }
  .graph-scroll, .list-scroll { max-height: 28rem; overflow: auto; padding: .45rem; }
  .graph-scroll { background: #f8faf8; border: 1px solid var(--line); border-radius: .45rem; }
  svg { display: block; }
  .node rect { fill: white; stroke: var(--accent); stroke-width: 1.5; }
  .edge .line { fill: none; stroke: var(--muted); stroke-width: 1.5; }
  .edge .hit { fill: none; stroke: transparent; stroke-width: 16; pointer-events: stroke; }
  .node, .edge { cursor: pointer; }
  .node:hover rect, .node:focus rect, .node[aria-pressed="true"] rect {
    fill: var(--selected); stroke-width: 3;
  }
  .edge:hover .line, .edge:focus .line, .edge[aria-pressed="true"] .line {
    stroke: var(--accent); stroke-width: 3;
  }
  svg text { fill: var(--ink); text-anchor: middle; dominant-baseline: central; font-size: 13px; }
  .edge text { font-size: 11px; paint-order: stroke; stroke: #f8faf8; stroke-width: 4px; }
  .hint, dt { color: var(--muted); }
  dl { margin: .5rem 0 1rem; }
  dt { font-weight: 600; }
  dd { margin: 0 0 .5rem; }
  blockquote, .passage-text { white-space: pre-wrap; }
  blockquote { margin: .6rem 0 1rem; padding: .5rem .85rem; border-left: 3px solid var(--accent); }
  .search { display: grid; gap: .3rem; margin: .8rem 0; }
  @media (max-width: 48rem) { .layout { grid-template-columns: minmax(0, 1fr); } }
</style>
</head>
<body>
<main>
  <h1>Research Atlas</h1>
  <noscript><p>Enable JavaScript to explore the atlas.</p></noscript>
  <div class="layout">
    <section class="panel" aria-labelledby="graph-title">
      <h2 id="graph-title">Relation graph</h2>
      <div class="filters" role="group" aria-label="Graph filters">
        <label for="source">Source<select id="source"></select></label>
        <label for="school">School<select id="school"></select></label>
        <label for="relation">Relation<select id="relation"></select></label>
        <label for="review_status">Review status<select id="review_status"></select></label>
      </div>
      <p id="graph-empty" hidden>No edges match the current filters.</p>
      <div id="graph-scroll" class="graph-scroll" tabindex="0" role="region" aria-label="Scrollable relation graph">
        <svg id="graph" role="group" aria-label="Interactive network of entities and directed relations">
          <defs>
            <marker id="edge-arrow" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="6"
                    markerHeight="6" orient="auto">
              <path d="M 0 0 L 8 4 L 0 8 Z" fill="#43574d"></path>
            </marker>
          </defs>
          <g id="network"></g>
        </svg>
      </div>
      <h3>Edge list</h3>
      <nav class="pagination" aria-label="Edge pages">
        <button id="previous" type="button">Previous</button>
        <span id="page-status" role="status"></span>
        <button id="next" type="button">Next</button>
      </nav>
      <ol id="edge-list"></ol>
    </section>
    <div>
      <section class="panel" aria-labelledby="detail-title">
        <h2 id="detail-title" tabindex="-1">Details</h2>
        <div id="detail"><p>Select an edge, entity, or passage to see its details.</p></div>
      </section>
      <section class="panel" aria-labelledby="passage-title">
        <h2 id="passage-title">Passages</h2>
        <label class="search" for="passage-search">Search passages, including isolated passages
          <input id="passage-search" type="search">
        </label>
        <p id="passage-count" role="status"></p>
        <div id="passage-scroll" class="list-scroll" tabindex="0" role="region" aria-label="Passage results">
          <ul id="passage-list"></ul>
        </div>
      </section>
    </div>
  </div>
  <section class="panel" aria-labelledby="proof-title">
    <h2 id="proof-title">Proofs</h2>
    <div id="proofs"></div>
  </section>
  <section class="panel" aria-labelledby="hypothesis-title">
    <h2 id="hypothesis-title">Hypothesis results</h2>
    <div id="results"></div>
  </section>
  <section class="panel" aria-labelledby="question-title">
    <h2 id="question-title">Generated questions</h2>
    <div id="questions"></div>
  </section>
</main>
<script type="application/json" id="workspace-data"><!-- WORKSPACE_DATA --></script>
<script>
"use strict";

const byId = id => document.getElementById(id);
const {graph, proofs, results, leads} = JSON.parse(byId("workspace-data").textContent);
const records = new Map(graph.records.map(record => [record.id, record]));
const edgesById = new Map(graph.edges.map(edge => [edge.id, edge]));
const passages = new Map(Object.entries(graph.passages).sort(([left], [right]) =>
  left < right ? -1 : Number(left > right)
));
const isolated = new Set(passages.keys());
for (const edge of graph.edges) isolated.delete(edge.passage_id);

const detail = byId("detail");
const detailTitle = byId("detail-title");
const pageSize = 50;
const filterFields = [
  ["source", "source_id", "All sources", "Unspecified source"],
  ["school", "school", "All schools", "Unspecified school"],
  ["relation", "relation", "All relations", "Unspecified relation"],
  ["review_status", "review_status", "All review statuses", "Unspecified status"],
];
const selections = [];
let active = null;
let page = 0;
let pageEdges = [];
let edgeControls = [];
let passageControls = [];

function element(parent, tag, text) {
  const child = document.createElement(tag);
  if (text !== undefined) child.textContent = text;
  parent.append(child);
  return child;
}

function button(parent, label, action) {
  const control = element(parent, "button", label);
  control.type = "button";
  control.addEventListener("click", action);
  return control;
}

function svgElement(parent, tag, attributes, text) {
  const child = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) child.setAttribute(name, value);
  if (text !== undefined) child.textContent = text;
  parent.append(child);
  return child;
}

function statement(item) {
  return item.subject + " → " + item.relation + " → " + item.object;
}

function context(item) {
  return [item.source_id, item.school || "Unspecified school", item.review_status]
    .filter(Boolean).join(" · ");
}

for (const [id, field, all, blank] of filterFields) {
  const control = byId(id);
  const values = new Set(graph.edges.map(edge => edge[field]));
  if (field === "source_id") {
    for (const passage of passages.values()) values.add(passage.source_id);
  }
  const sortedValues = [...values].sort();
  element(control, "option", all).value = "";
  for (const [index, value] of sortedValues.entries()) {
    element(control, "option", value || blank).value = index;
  }
  selections.push({control, field, values: sortedValues});
  control.addEventListener("change", () => {
    page = 0;
    redraw();
    renderPassages();
  });
}

function filterValue(id) {
  const {control, values} = selections.find(selection => selection.control.id === id);
  return control.value === "" ? undefined : values[Number(control.value)];
}

function fields(parent, entries) {
  const known = entries.filter(([, value]) => value !== undefined && value !== "");
  if (!known.length) return;
  const list = element(parent, "dl");
  for (const [label, value] of known) {
    element(list, "dt", label);
    element(list, "dd", value);
  }
}

function passageLabel(id) {
  const passage = passages.get(id);
  if (!passage) return id;
  const location = [passage.work || passage.source_id, passage.reference].filter(Boolean).join(" · ");
  return location ? location + " (" + id + ")" : id;
}

function renderGlosses(parent, id, school) {
  element(parent, "h3", "Possible glosses (provisional)");
  const schoolKey = name => name.normalize("NFKD").replace(/\p{M}/gu, "")
    .toLowerCase().match(/[\p{L}\p{N}]+/gu)?.join(" ") || "";
  const key = schoolKey(school || "");
  const glosses = (Object.hasOwn(graph.mentions, id) ? graph.mentions[id] : [])
    .filter(gloss => !key || schoolKey(gloss.school) === key);
  if (!glosses.length) {
    element(parent, "p", school ? "No possible glosses for " + school + "." : "No possible glosses.");
    return;
  }
  const list = element(parent, "ul");
  for (const gloss of glosses) {
    element(list, "li", gloss.concept + " (" + gloss.school + ") — " + gloss.gloss);
  }
}

function renderPassageDetail(id, school) {
  const passage = passages.get(id);
  if (!passage) {
    element(detail, "p", "Passage details are unavailable for " + id + ".");
    return;
  }
  fields(detail, [
    ["Passage ID", id], ["Source", passage.source_id], ["Work", passage.work],
    ["Reference", passage.reference], ["Translator", passage.translator], ["Edition", passage.edition],
  ]);
  element(detail, "p", passage.text).className = "passage-text";
  renderGlosses(detail, id, school);
}

function passageButton(parent, id, school, label = passageLabel(id)) {
  return button(parent, label, () => select("passage", id, school));
}

function renderEdgeDetail(edge) {
  const record = records.get(edge.id);
  const passage = passages.get(edge.passage_id);
  element(detail, "p", statement(edge));
  fields(detail, [
    ["Source", edge.source_id], ["School", edge.school || "Unspecified"],
    ["Review status", edge.review_status],
    ["Passage reference", record?.reference || passage?.reference || edge.passage_id],
    ["Attribution", record?.attribution || passage?.translator || "Unavailable"],
    ["Edition", record?.edition || passage?.edition],
  ]);
  passageButton(detail, edge.passage_id, edge.school, "Open passage " + passageLabel(edge.passage_id));

  element(detail, "h3", "Exact quotation");
  if (record?.quote) element(detail, "blockquote", record.quote);
  else element(detail, "p", "No quotation is available for this edge.");

  element(detail, "h3", "Rule decision");
  if (record) {
    fields(detail, [
      ["Decision", record.decision], ["Reason", record.reason],
      ["Rule", record.rule_id], ["Rule version", record.rule_version],
    ]);
  } else {
    element(detail, "p", "No rule decision is available for this edge.");
  }

  element(detail, "h3", "Reviews");
  if (record?.reviews?.length) {
    const list = element(detail, "ul");
    for (const review of record.reviews) {
      element(list, "li", review.reviewer + " · " + review.decision + " · " + review.school);
    }
  } else {
    element(detail, "p", "No reviews have been recorded.");
  }
  renderGlosses(detail, edge.passage_id, edge.school || filterValue("school"));
}

function synchronizeSelection() {
  for (const [type, id, control] of [...edgeControls, ...passageControls]) {
    control.setAttribute("aria-pressed", active?.type === type && active.id === id);
  }
}

function select(type, id, school) {
  active = {type, id};
  detail.replaceChildren();
  if (type === "edge") {
    detailTitle.textContent = "Edge details";
    renderEdgeDetail(edgesById.get(id));
  } else if (type === "passage") {
    detailTitle.textContent = "Passage details";
    renderPassageDetail(id, school || filterValue("school"));
  } else {
    detailTitle.textContent = "Entity details";
    element(detail, "p", id);
    element(detail, "h3", "Edges on this page");
    const list = element(detail, "ul");
    for (const edge of pageEdges) {
      if (edge.subject === id || edge.object === id) {
        button(element(list, "li"), statement(edge) + " · " + context(edge),
          () => select("edge", edge.id));
      }
    }
  }
  synchronizeSelection();
  detailTitle.focus();
}

function clearDetail() {
  active = null;
  detailTitle.textContent = "Details";
  detail.replaceChildren();
  element(detail, "p", "Select an edge, entity, or passage to see its details.");
}

function graphPositions(edges) {
  const neighbors = new Map();
  for (const edge of edges) {
    for (const [from, to] of [[edge.subject, edge.object], [edge.object, edge.subject]]) {
      if (!neighbors.has(from)) neighbors.set(from, new Set());
      neighbors.get(from).add(to);
    }
  }
  const positions = new Map();
  const visited = new Set();
  let x = 0;
  let y = 0;
  let rowHeight = 0;
  let width = 820;
  for (const start of neighbors.keys()) {
    if (visited.has(start)) continue;
    const nodes = [start];
    visited.add(start);
    for (const node of nodes) {
      for (const neighbor of neighbors.get(node)) {
        if (visited.has(neighbor)) continue;
        visited.add(neighbor);
        nodes.push(neighbor);
      }
    }
    const radius = nodes.length > 2 ? Math.max(115, nodes.length * 25) : 0;
    const componentWidth = nodes.length === 2 ? 410 : 210 + 2 * radius;
    const componentHeight = radius ? 140 + 2 * radius : 126;
    width = Math.max(width, componentWidth);
    if (x && x + componentWidth > width) {
      x = 0;
      y += rowHeight;
      rowHeight = 0;
    }
    const centerX = x + componentWidth / 2;
    const centerY = y + componentHeight / 2;
    for (const [index, node] of nodes.entries()) {
      const angle = 2 * Math.PI * index / nodes.length - Math.PI / 2;
      positions.set(node, {
        x: centerX + (nodes.length === 2 ? (index ? 135 : -135) : radius * Math.cos(angle)),
        y: centerY + radius * Math.sin(angle),
      });
    }
    x += componentWidth;
    rowHeight = Math.max(rowHeight, componentHeight);
  }
  return {positions, width, height: y + rowHeight};
}

function activateSvg(control, type, id, label) {
  control.setAttribute("role", "button");
  control.setAttribute("tabindex", "0");
  control.setAttribute("aria-label", label);
  control.addEventListener("click", () => select(type, id));
  control.addEventListener("keydown", event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      select(type, id);
    }
  });
  edgeControls.push([type, id, control]);
}

function nodeBorder(node, toward) {
  const dx = toward.x - node.x;
  const dy = toward.y - node.y;
  const scale = 1 / Math.max(Math.abs(dx) / 65, Math.abs(dy) / 17);
  return {x: node.x + dx * scale, y: node.y + dy * scale};
}

function routeEdge(from, to, index, count) {
  if (from === to) {
    const top = from.y - 44 - index * 28;
    return {
      path: `M ${from.x - 25} ${from.y - 17}
             C ${from.x - 55} ${top}, ${from.x + 55} ${top}, ${from.x + 25} ${from.y - 17}`,
      x: from.x, y: (from.y - 17 + 3 * top) / 4 - 8,
    };
  }
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const distance = Math.hypot(dx, dy);
  const bend = (index - (count - 1) / 2) * 32;
  const middle = {
    x: (from.x + to.x) / 2 - dy * bend / distance,
    y: (from.y + to.y) / 2 + dx * bend / distance,
  };
  const start = nodeBorder(from, middle);
  const end = nodeBorder(to, middle);
  return {
    path: `M ${start.x} ${start.y} Q ${middle.x} ${middle.y} ${end.x} ${end.y}`,
    x: (start.x + 2 * middle.x + end.x) / 4,
    y: (start.y + 2 * middle.y + end.y) / 4 - 8,
  };
}

function drawGraph() {
  const network = byId("network");
  network.replaceChildren();
  byId("graph-scroll").hidden = !pageEdges.length;
  byId("graph-empty").hidden = Boolean(pageEdges.length);
  if (!pageEdges.length) return;

  const routes = new Map();
  for (const edge of pageEdges) {
    const key = JSON.stringify([edge.subject, edge.object].sort());
    if (!routes.has(key)) routes.set(key, []);
    routes.get(key).push(edge);
  }
  const {positions, width, height} = graphPositions(pageEdges);
  const svg = byId("graph");
  // Include curved parallel edges and loops in the scrollable drawing.
  const padding = Math.max(0, ...[...routes.values()].map(group => (group.length - 1) * 28));
  svg.setAttribute("width", width + 2 * padding);
  svg.setAttribute("height", height + 2 * padding);
  svg.setAttribute("viewBox", [-padding, -padding, width + 2 * padding, height + 2 * padding].join(" "));

  for (const group of routes.values()) {
    for (const [index, edge] of group.entries()) {
      const from = positions.get(edge.subject);
      const to = positions.get(edge.object);
      const lane = edge.subject <= edge.object ? index : group.length - 1 - index;
      const route = routeEdge(from, to, lane, group.length);
      const control = svgElement(network, "g", {class: "edge"});
      const label = statement(edge) + " · " + context(edge) + " · " + edge.id;
      svgElement(control, "title", {}, label);
      svgElement(control, "path", {d: route.path, class: "line", "marker-end": "url(#edge-arrow)"});
      svgElement(control, "path", {d: route.path, class: "hit"});
      svgElement(control, "text", {x: route.x, y: route.y}, edge.relation);
      activateSvg(control, "edge", edge.id, label);
    }
  }
  for (const [id, point] of positions) {
    const control = svgElement(network, "g", {class: "node"});
    svgElement(control, "title", {}, id);
    svgElement(control, "rect", {x: point.x - 65, y: point.y - 17, width: 130, height: 34, rx: 6});
    const label = id.replace(/^entity:/, "");
    const letters = Array.from(label);
    const text = svgElement(control, "text", {x: point.x, y: point.y},
      letters.length > 16 ? letters.slice(0, 15).join("") + "…" : label);
    if (text.getComputedTextLength?.() > 116) {
      text.setAttribute("textLength", 116);
      text.setAttribute("lengthAdjust", "spacingAndGlyphs");
    }
    activateSvg(control, "node", id, "Entity " + id);
  }
}

function redraw() {
  clearDetail();
  const filtered = graph.edges.filter(edge => selections.every(({control, field, values}) =>
    control.value === "" || edge[field] === values[Number(control.value)]
  ));
  const start = page * pageSize;
  pageEdges = filtered.slice(start, start + pageSize);
  const pages = Math.ceil(filtered.length / pageSize);
  byId("page-status").textContent = pages
    ? `Page ${page + 1} of ${pages} · Edges ${start + 1}–${start + pageEdges.length} of ${filtered.length}`
    : "No matching edges";
  byId("previous").disabled = page === 0;
  byId("next").disabled = page + 1 >= pages;

  edgeControls = [];
  drawGraph();
  byId("graph-scroll").scrollLeft = 0;
  byId("graph-scroll").scrollTop = 0;
  const list = byId("edge-list");
  list.replaceChildren();
  list.start = start + 1;
  list.hidden = !pageEdges.length;
  for (const edge of pageEdges) {
    const item = element(list, "li");
    const label = statement(edge) + " · " + passageLabel(edge.passage_id) + " · " + context(edge);
    const control = button(item, label, () => select("edge", edge.id));
    edgeControls.push(["edge", edge.id, control]);
  }
  synchronizeSelection();
}

function renderPassages() {
  const source = filterValue("source");
  const query = byId("passage-search").value.trim().toLowerCase();
  const list = byId("passage-list");
  list.replaceChildren();
  passageControls = [];
  for (const [id, passage] of passages) {
    if (source !== undefined && passage.source_id !== source) continue;
    const search = [id, passage.source_id, passage.work, passage.reference, passage.edition,
      passage.translator, passage.text].join(" ").toLowerCase();
    if (!search.includes(query)) continue;
    const label = passageLabel(id) + (isolated.has(id) ? " · Isolated" : "");
    const control = passageButton(element(list, "li"), id, undefined, label);
    passageControls.push(["passage", id, control]);
  }
  byId("passage-scroll").hidden = !passageControls.length;
  byId("passage-count").textContent = passageControls.length
    ? passageControls.length + (passageControls.length === 1 ? " passage" : " passages")
    : "No matching passages.";
  synchronizeSelection();
}

const mixedRelations = new Set(["CAUSE_THEN_ORDER", "PART_OF_CAUSE"]);

function evidenceLabel(item) {
  const mixed = mixedRelations.has(item.relation);
  return statement(item) + " · " + context(item) + (mixed ? " · Exploratory mixed path" : "");
}

function proofEntry(parent, proof) {
  element(parent, "p", evidenceLabel(proof));
  if (!proof.passages.length) {
    element(parent, "p", "No passage references.");
    return;
  }
  const steps = element(parent, "ol");
  for (const [index, id] of proof.passages.entries()) {
    const edge = edgesById.get(proof.steps[index]);
    const step = edge ? statement(edge) : proof.steps[index];
    passageButton(element(steps, "li"), id, edge?.school || proof.school,
      [step, passageLabel(id)].filter(Boolean).join(" · "));
  }
}

function proofList(parent, items, empty) {
  if (!items.length) {
    element(parent, "p", empty);
    return;
  }
  const list = element(parent, "ul");
  for (const proof of items) proofEntry(element(list, "li"), proof);
}

function renderEvidence() {
  proofList(byId("proofs"), proofs, "No proofs are available.");
  const assessments = byId("results");
  if (!results.length) element(assessments, "p", "No hypothesis results are available.");
  for (const {query, assessment} of results) {
    const article = element(assessments, "article");
    element(article, "h3", evidenceLabel(query));
    fields(article, [["Assessment", assessment.status]]);
    element(article, "h4", "Support");
    proofList(article, assessment.support, "No supporting proofs.");
    element(article, "h4", "Alternatives");
    proofList(article, assessment.alternatives, "No alternative proofs.");
  }
  const questions = byId("questions");
  if (!leads.length) {
    element(questions, "p", "No questions have been generated.");
    return;
  }
  const list = element(questions, "ol");
  for (const lead of leads) {
    const item = element(list, "li");
    element(item, "p", lead.question);
    if (mixedRelations.has(lead.relation)) element(item, "p", "Exploratory mixed path");
    if (!lead.passages.length) element(item, "p", "No passage references.");
    for (const id of lead.passages) {
      passageButton(element(item, "p"), id, lead.school);
    }
  }
}

for (const [id, delta] of [["previous", -1], ["next", 1]]) {
  byId(id).addEventListener("click", () => {
    page += delta;
    redraw();
    if (byId(id).disabled) byId(delta < 0 ? "next" : "previous").focus();
  });
}
byId("passage-search").addEventListener("input", () => {
  if (active?.type === "passage") clearDetail();
  renderPassages();
});
redraw();
renderPassages();
renderEvidence();
</script>
</body>
</html>
"""
