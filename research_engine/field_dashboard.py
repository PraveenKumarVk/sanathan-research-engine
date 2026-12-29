"""Render a standalone offline HTML dashboard for Field Atlas output."""

import json


def render(result, reserved=()) -> str:
    """Return a standalone UTF-8 HTML page for a Field Atlas result."""
    graph = result["graph"]
    payload = json.dumps(
        {
            "passages": graph["passages"],
            "records": graph["records"],
            "edges": graph["edges"],
            "proofs": result["proofs"],
            "votes": result["votes"],
            "reserved": sorted(set(reserved)),
        },
        ensure_ascii=True,
        separators=(",", ":"),
    )
    # Script elements are parsed as raw text, including application/json.
    payload = payload.translate({ord("<"): r"\u003c", ord(">"): r"\u003e", ord("&"): r"\u0026"})
    return _PAGE.replace("__FIELD_ATLAS_DATA__", payload, 1)


_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Field Atlas</title>
<style>
  :root {
    color-scheme: light;
    --ink: #182822;
    --muted: #43574d;
    --line: #bac9c0;
    --accent: #176044;
    --selected: #e3f3e9;
    font: 100%/1.5 system-ui, sans-serif;
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  body { margin: 0; background: #f3f6f2; color: var(--ink); }
  main { max-width: 90rem; margin: auto; padding: clamp(.8rem, 3vw, 2.5rem); }
  h1, h2 { font-family: Georgia, serif; line-height: 1.15; }
  h1 { font-size: clamp(2rem, 5vw, 3.2rem); }
  h2 { margin-top: 0; }
  section {
    background: white; border: 1px solid var(--line); border-radius: .65rem;
    padding: clamp(.8rem, 2vw, 1.2rem); margin-bottom: 1rem; overflow-wrap: anywhere;
  }
  .layout { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 1rem; }
  .controls { display: flex; flex-wrap: wrap; align-items: end; gap: .65rem; }
  label { display: grid; gap: .25rem; min-width: 0; flex: 1 1 10rem; }
  input, select, button {
    font: inherit; color: inherit; background: white; border: 1px solid var(--line);
    border-radius: .35rem; min-height: 2.5rem; padding: .3rem .6rem; max-width: 100%;
  }
  button { cursor: pointer; text-align: left; overflow-wrap: anywhere; }
  button:hover:enabled, button[aria-pressed="true"] { background: var(--selected); border-color: var(--accent); }
  button:disabled { color: var(--muted); cursor: default; }
  :focus-visible, #detail-title:focus { outline: 3px solid var(--accent); outline-offset: 2px; }
  .scroll { max-height: 28rem; overflow: auto; padding: .45rem; }
  #graph-scroll { margin-top: .8rem; background: #f8faf8; border: 1px solid var(--line); border-radius: .35rem; }
  svg { display: block; }
  .node, .edge { cursor: pointer; }
  .node rect { fill: white; stroke: var(--accent); stroke-width: 1.5; }
  .edge path { fill: none; stroke: var(--muted); stroke-width: 1.5; }
  .edge .hit { stroke: transparent; stroke-width: 16; pointer-events: stroke; }
  .node:hover rect, .node:focus rect, .node[aria-pressed="true"] rect { fill: var(--selected); stroke-width: 3; }
  .edge:hover .line, .edge:focus .line, .edge[aria-pressed="true"] .line { stroke: var(--accent); stroke-width: 3; }
  svg text { text-anchor: middle; dominant-baseline: central; font-size: 13px; fill: var(--ink); }
  .edge text { font-size: 11px; paint-order: stroke; stroke: #f8faf8; stroke-width: 4px; }
  ul, ol { padding-left: 1.45rem; }
  li + li { margin-top: .45rem; }
  .candidate { margin: .5rem 0; padding: .55rem; border-bottom: 1px solid var(--line); }
  .candidate p { margin: .35rem 0; color: var(--muted); }
  .quote, .passage { white-space: pre-wrap; }
  dl { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); gap: .35rem .7rem; }
  dt { font-weight: 600; }
  dd { margin: 0; }
  mark { background: #ffe39c; color: var(--ink); }
  @media (max-width: 52rem) { .layout { grid-template-columns: minmax(0, 1fr); } }
</style>
</head>
<body>
<main>
  <h1>Field Atlas</h1>
  <noscript><p>Enable JavaScript to explore the atlas and stage reviews.</p></noscript>
  <section aria-labelledby="review-title">
    <h2 id="review-title">Reviewer details</h2>
    <div class="controls">
      <label for="reviewer">Reviewer name<input id="reviewer" type="text" required></label>
      <label for="review-school">Review school<input id="review-school" type="text" required></label>
    </div>
  </section>
  <div class="layout">
    <div>
      <section aria-labelledby="graph-title">
        <h2 id="graph-title">Confirmed claims</h2>
        <div class="controls" role="group" aria-label="Graph filters">
          <label for="filter-source">Source<select id="filter-source"></select></label>
          <label for="filter-school">School<select id="filter-school"></select></label>
          <label for="filter-relation">Relation<select id="filter-relation"></select></label>
        </div>
        <p id="graph-status" role="status"></p>
        <div class="controls" id="graph-pages" role="group" aria-label="Graph pages">
          <button id="previous-page" type="button">Previous page</button>
          <button id="next-page" type="button">Next page</button>
        </div>
        <div id="graph-scroll" class="scroll" tabindex="0" role="region" aria-label="Scrollable claim graph">
          <svg id="graph" role="group" aria-label="Interactive graph of confirmed claims">
            <defs>
              <marker id="arrow" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="7" markerHeight="7"
                      orient="auto">
                <path d="M 0 0 L 8 4 L 0 8 Z" fill="#43574d"></path>
              </marker>
            </defs>
            <g id="network"></g>
          </svg>
        </div>
        <details id="graph-lists" open>
          <summary>Graph lists</summary>
          <h3>Entities</h3><ul id="node-list"></ul>
          <h3>Claims</h3><ul id="edge-list"></ul>
        </details>
      </section>
      <section id="proofs" aria-labelledby="proof-title">
        <h2 id="proof-title">Proofs</h2>
        <div id="proof-list"></div>
      </section>
    </div>
    <section id="evidence" aria-labelledby="detail-title">
      <h2 id="detail-title" tabindex="-1">Evidence</h2>
      <div id="detail"><p>Select a candidate, claim, or proof step to see its evidence.</p></div>
    </section>
  </div>
  <section id="records" aria-labelledby="records-title">
    <h2 id="records-title">Candidates</h2>
    <label for="candidate-search">Search candidates<input id="candidate-search" type="search"></label>
    <p>Staged votes take effect when you replay the downloaded file in Field Atlas.</p>
    <p id="vote-status" role="status"></p>
    <p id="candidate-status" role="status"></p>
    <ul id="candidate-list" class="scroll"></ul>
    <div>
      <h3 id="staged-title" tabindex="-1">Staged votes</h3>
      <div id="staged-votes"></div>
      <button id="export-votes" type="button">Download merged votes</button>
    </div>
  </section>
</main>
<script type="application/json" id="atlas-data">__FIELD_ATLAS_DATA__</script>
<script>
"use strict";

const byId = id => document.getElementById(id);
const data = JSON.parse(byId("atlas-data").textContent);
const occurrences = record => record.occurrences ?? [record];
const records = new Map();
for (const record of data.records) {
  for (const occurrence of occurrences(record)) records.set(occurrence.id, record);
}
const passages = new Map(Object.entries(data.passages));
const reserved = new Set(data.reserved);
const edges = data.edges.filter(edge => edge.review_status === "confirmed");
const edgesById = new Map(edges.map(edge => [edge.id, edge]));
const staged = [];
const savedById = new Map();
for (const vote of data.votes) {
  const id = records.get(vote.id)?.id ?? vote.id;
  if (!savedById.has(id)) savedById.set(id, []);
  savedById.get(id).push(vote);
}

const detail = byId("detail");
const detailTitle = byId("detail-title");
let selection;
let graphControls = [];
let candidateControls = [];

function element(parent, tag, value) {
  const child = document.createElement(tag);
  if (value !== undefined) child.textContent = value;
  parent.append(child);
  return child;
}

function button(parent, label, action) {
  const control = element(parent, "button", label);
  control.type = "button";
  control.addEventListener("click", action);
  return control;
}

function svgElement(parent, tag, attributes, value) {
  const child = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, attr] of Object.entries(attributes)) child.setAttribute(name, attr);
  if (value !== undefined) child.textContent = value;
  parent.append(child);
  return child;
}

function fields(parent, entries) {
  const list = element(parent, "dl");
  for (const [label, value] of entries) {
    element(list, "dt", label);
    element(list, "dd", value === "" || value == null ? "—" : value);
  }
}

const entityName = id => id.replace(/^entity:/, "");
const statement = item => entityName(item.subject) + " → " + item.relation + " → " + entityName(item.object);
const claimLabel = edge => [statement(edge), edge.source_id, edge.school, passages.get(edge.passage_id)?.reference]
  .filter(Boolean).join(" · ");
const voteLabel = vote => [vote.reviewer, vote.school, vote.decision].join(" · ");

function updateSelection() {
  for (const [control, kind, id] of [...graphControls, ...candidateControls]) {
    control.setAttribute("aria-pressed", selection?.kind === kind && selection.id === id);
  }
}

function openDetail(title, kind, id) {
  selection = {kind, id};
  detail.replaceChildren();
  detailTitle.textContent = title;
  updateSelection();
  detailTitle.focus();
}

function showPassage(passage, record) {
  element(detail, "h3", "Verbatim passage");
  if (!passage) {
    element(detail, "p", "The full passage is unavailable.");
    return;
  }
  const block = element(detail, "blockquote");
  block.className = "passage";
  // Field Atlas uses Python character offsets. JavaScript string indices count UTF-16 units.
  const characters = Array.from(passage.text);
  const {start, end, quote} = record;
  const span = characters.slice(start, end).join("");
  if (Number.isInteger(start) && Number.isInteger(end)
      && start >= 0 && end > start && end <= characters.length && span === quote) {
    block.append(characters.slice(0, start).join(""));
    element(block, "mark", span);
    block.append(characters.slice(end).join(""));
  } else {
    block.textContent = passage.text;
    element(detail, "p", "The recorded span could not be matched to the passage.");
  }
}

function showRecord(id, edge, evidence, passageId) {
  const record = records.get(id) || evidence;
  openDetail("Claim evidence", edge ? "edge" : "record", edge?.id ?? record?.id ?? id);
  if (!record) {
    element(detail, "p", "No evidence is available for this step.");
    return;
  }
  const linked = occurrences(record);
  const occurrence = linked.find(item => item.id === id)
    ?? linked.find(item => item.passage_id === passageId) ?? record;
  const pid = occurrence.passage_id ?? passageId ?? edge?.passage_id;
  const passage = passages.get(pid);
  if (edge) element(detail, "p", claimLabel(edge));
  element(detail, "blockquote", record.quote).className = "quote";
  fields(detail, [
    ["Record ID", occurrence.id ?? id], ["Passage ID", pid], ["Source", record.source_id ?? passage?.source_id],
    ["Work", passage?.work], ["Reference", passage?.reference ?? record.reference],
    ["Edition", passage?.edition ?? record.edition], ["Translator", passage?.translator ?? record.attribution],
    ["Speaker", record.speaker ?? "Unspecified"], ["Modality", record.modality],
    ["Extraction decision", record.decision], ["Polarity", record.polarity], ["Reason", record.reason],
    ["Review status", record.review_status], ["School", record.school || edge?.school || "Unassigned"],
  ]);
  if (linked.length > 1) {
    element(detail, "h3", "Linked passages");
    const links = element(detail, "ul");
    for (const item of linked) {
      const entry = element(links, "li");
      const reference = passages.get(item.passage_id)?.reference;
      const label = [item.passage_id, reference].filter(Boolean).join(" · ");
      if (item === occurrence) element(entry, "span", label).setAttribute("aria-current", "true");
      else button(entry, "Open passage " + label, () => showRecord(item.id, edge, record));
    }
  }
  showPassage(passage, {...occurrence, quote: record.quote});

  if (record.link) {
    element(detail, "h3", "Preceding link");
    fields(detail, [
      ["Kind", record.link.kind], ["Subject", record.link.subject],
      ["Across passages", record.link.across], ["Previous record", record.link.previous_id],
    ]);
    const previous = records.get(record.link.previous_id);
    if (previous) button(detail, "Open preceding evidence", () => showRecord(previous.id));
  }

  element(detail, "h3", "Verification");
  const checks = Object.entries(record.checks ?? {});
  if (checks.length) fields(detail, checks.map(([name, value]) => [name.replace(/_/g, " "), JSON.stringify(value)]));
  else element(detail, "p", "No verification checks are available.");

  element(detail, "h3", "Effective claim");
  if (record.effective) {
    const corrected = ["subject", "relation", "object"].some(key => record[key] !== record.effective[key]);
    fields(detail, [
      ["Effective triple", statement(record.effective)], ["Effective ID", record.effective.id],
      ["Extracted triple", corrected && record.subject ? statement(record) : undefined],
    ]);
  } else {
    element(detail, "p", "No effective claim.");
  }

  element(detail, "h3", "Recorded votes");
  const reviews = record.reviews ?? savedById.get(record.id ?? id) ?? [];
  if (!reviews.length) {
    element(detail, "p", "No recorded votes.");
    return;
  }
  const list = element(detail, "ul");
  for (const vote of reviews) {
    const item = element(list, "li", voteLabel(vote));
    if (vote.correction) element(item, "p", "Correction · " + statement(vote.correction));
  }
}

function showEdge(edge) {
  showRecord(edge.original_id, edge);
}

function renderProofs() {
  const parent = byId("proof-list");
  if (!data.proofs.length) element(parent, "p", "No proofs are available.");
  for (const proof of data.proofs) {
    const entry = element(parent, "details");
    element(entry, "summary", [statement(proof), proof.source_id, proof.school].filter(Boolean).join(" · "));
    const steps = element(entry, "ol");
    for (const [index, step] of proof.steps.entries()) {
      const edge = edgesById.get(step);
      const evidence = proof.evidence?.[index];
      const pid = proof.passages?.[index];
      const id = evidence?.original_id ?? edge?.original_id ?? step;
      const record = records.get(id);
      const label = evidence?.quote ?? record?.quote ?? (edge ? claimLabel(edge) : step);
      const reference = passages.get(pid)?.reference ?? record?.reference ?? evidence?.reference;
      button(element(steps, "li"), [label, reference].filter(Boolean).join(" · "),
        () => showRecord(id, edge, evidence, pid));
    }
    if (!proof.steps.length) element(entry, "p", "No evidence steps are available.");
  }
}

// Use the same whitespace set as Python str.strip() for replay validation.
const trim = value => value.replace(/^[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+|[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/g, "");

function isReserved(record) {
  return occurrences(record).some(item => reserved.has(item.passage_id));
}

function canReview(record) {
  return record.decision === "accept" && !isReserved(record);
}

function stage(record, decision) {
  if (!canReview(record)) return;
  const reviewer = trim(byId("reviewer").value);
  const school = trim(byId("review-school").value);
  const status = byId("vote-status");
  if (!reviewer || !school) {
    status.textContent = "Enter a nonblank reviewer name and school.";
    byId(reviewer ? "review-school" : "reviewer").focus();
    return;
  }
  const existing = [...(savedById.get(record.id) ?? []), ...staged.filter(vote => vote.id === record.id)];
  if (existing.some(vote => trim(vote.reviewer) === reviewer)) {
    status.textContent = "This reviewer already has a vote for this candidate.";
    return;
  }
  const requiredSchool = record.school || existing[0]?.school;
  if (requiredSchool && trim(requiredSchool) !== school) {
    status.textContent = "Use the existing school for this candidate: " + trim(requiredSchool);
    return;
  }
  staged.push({id: record.id, quote: record.quote, reviewer, school, decision});
  status.textContent = "Staged " + decision + " · " + record.quote;
  renderStaged();
}

function renderStaged() {
  const parent = byId("staged-votes");
  parent.replaceChildren();
  if (!staged.length) {
    element(parent, "p", "No staged votes.");
    return;
  }
  const list = element(parent, "ul");
  for (const [index, vote] of staged.entries()) {
    const item = element(list, "li");
    element(item, "p", voteLabel(vote) + " · " + vote.quote);
    const undo = button(item, "Undo", () => {
      staged.splice(index, 1);
      byId("vote-status").textContent = "Removed staged vote · " + vote.quote;
      renderStaged();
      const controls = parent.querySelectorAll("button");
      (controls[index] ?? controls[index - 1] ?? byId("staged-title")).focus();
    });
    undo.setAttribute("aria-label", "Undo " + voteLabel(vote) + " · " + vote.quote);
  }
}

byId("export-votes").addEventListener("click", () => {
  const content = JSON.stringify([...data.votes, ...staged], null, 2) + "\n";
  const url = URL.createObjectURL(new Blob([content], {type: "application/json;charset=utf-8"}));
  const link = element(document.body, "a");
  link.href = url;
  link.download = "field-atlas-votes.json";
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

const candidateIndex = data.records.map(record => {
  const passage = passages.get(record.passage_id);
  const linked = occurrences(record).flatMap(item =>
    [item.id, item.passage_id, passages.get(item.passage_id)?.reference]);
  const search = [record.id, record.passage_id, record.source_id, passage?.work, passage?.reference,
    record.reference, record.quote, record.speaker, record.modality, record.reason, record.school,
    record.subject, record.relation, record.object, record.effective?.relation, record.review_status,
    record.decision, ...linked].join(" ").normalize("NFC").toLowerCase();
  return {record, search};
});

function renderCandidates() {
  const query = byId("candidate-search").value.trim().normalize("NFC").toLowerCase();
  const list = byId("candidate-list");
  list.replaceChildren();
  candidateControls = [];
  for (const {record, search} of candidateIndex) {
    if (!search.includes(query)) continue;
    const item = element(list, "li");
    item.className = "candidate";
    const control = button(item, record.quote, () => showRecord(record.id));
    control.className = "quote";
    candidateControls.push([control, "record", record.id]);
    element(item, "p", [
      passages.get(record.passage_id)?.reference ?? record.reference, record.source_id,
      record.decision, record.review_status, record.school, isReserved(record) ? "Reserved" : "",
    ].filter(Boolean).join(" · "));
    if (canReview(record)) {
      const controls = element(item, "div");
      controls.className = "controls";
      controls.setAttribute("role", "group");
      controls.setAttribute("aria-label", "Review " + record.quote);
      button(controls, "Confirm", () => stage(record, "confirm"));
      button(controls, "Reject", () => stage(record, "reject"));
    }
  }
  const count = candidateControls.length;
  list.hidden = !count;
  byId("candidate-status").textContent = count ? count + (count === 1 ? " candidate" : " candidates")
    : data.records.length ? "No candidates match your search." : "No candidates are available.";
  updateSelection();
}

const pageSize = 12;
let graphPage = 0;
const filters = [
  ["filter-source", "source_id", "All sources"],
  ["filter-school", "school", "All schools"],
  ["filter-relation", "relation", "All relations"],
].map(([id, field, label]) => {
  const control = byId(id);
  const values = [...new Set(edges.map(edge => edge[field]))].sort();
  element(control, "option", label).value = "";
  for (const [index, value] of values.entries()) {
    element(control, "option", value || "Unspecified").value = index;
  }
  control.addEventListener("change", () => {
    graphPage = 0;
    drawGraph();
  });
  return {control, field, values};
});

function showNode(id, incident) {
  openDetail("Entity evidence", "node", id);
  element(detail, "p", entityName(id));
  const list = element(detail, "ul");
  for (const edge of incident) button(element(list, "li"), claimLabel(edge), () => showEdge(edge));
}

function graphControl(group, list, kind, id, label, action) {
  group.setAttribute("role", "button");
  group.setAttribute("tabindex", "0");
  group.setAttribute("aria-label", label);
  group.addEventListener("click", action);
  group.addEventListener("keydown", event => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      action();
    }
  });
  const equivalent = button(element(list, "li"), label, action);
  graphControls.push([group, kind, id], [equivalent, kind, id]);
}

function placeNodes(incident) {
  const positions = new Map();
  const visited = new Set();
  let width = 0;
  let height = 0;
  for (const first of incident.keys()) {
    if (visited.has(first)) continue;
    const component = [first];
    visited.add(first);
    for (const id of component) {
      for (const edge of incident.get(id)) {
        const other = id === edge.subject ? edge.object : edge.subject;
        if (visited.has(other)) continue;
        visited.add(other);
        component.push(other);
      }
    }

    const size = component.length;
    const radius = size > 1 ? Math.max(125, size * 27) : 0;
    const verticalRadius = size > 2 ? radius : 0;
    const centerX = radius + 110;
    const centerY = height + verticalRadius + 85;
    for (const [index, id] of component.entries()) {
      const angle = index * 2 * Math.PI / size;
      positions.set(id, {
        x: centerX + radius * Math.cos(angle),
        y: centerY + verticalRadius * Math.sin(angle),
      });
    }
    width = Math.max(width, centerX * 2);
    height += (verticalRadius + 85) * 2;
  }
  return {positions, width, height};
}

function nodeBorder(node, toward) {
  const dx = toward.x - node.x;
  const dy = toward.y - node.y;
  const scale = 1 / Math.max(Math.abs(dx) / 68, Math.abs(dy) / 18);
  return {x: node.x + dx * scale, y: node.y + dy * scale};
}

function routeEdge(from, to, lane, count) {
  if (from === to) {
    const top = from.y - 58 - lane * 25;
    return {
      path: `M ${from.x - 25} ${from.y - 18} C ${from.x - 60} ${top}, ${from.x + 60} ${top}, ${from.x + 25} ${from.y - 18}`,
      x: from.x, y: (from.y - 18 + 3 * top) / 4 - 8,
    };
  }
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const bend = (lane - (count - 1) / 2) * 30 / Math.hypot(dx, dy);
  const center = {x: (from.x + to.x) / 2 - dy * bend, y: (from.y + to.y) / 2 + dx * bend};
  const start = nodeBorder(from, center);
  const end = nodeBorder(to, center);
  return {
    path: `M ${start.x} ${start.y} Q ${center.x} ${center.y} ${end.x} ${end.y}`,
    x: (start.x + 2 * center.x + end.x) / 4,
    y: (start.y + 2 * center.y + end.y) / 4 - 9,
  };
}

function drawGraph() {
  const network = byId("network");
  const svg = byId("graph");
  const nodeList = byId("node-list");
  const edgeList = byId("edge-list");
  network.replaceChildren();
  nodeList.replaceChildren();
  edgeList.replaceChildren();
  graphControls = [];
  const matching = edges.filter(edge => filters.every(({control, field, values}) =>
    control.value === "" || edge[field] === values[Number(control.value)]
  ));
  const start = graphPage * pageSize;
  const visible = matching.slice(start, start + pageSize);
  const pages = Math.ceil(matching.length / pageSize);
  byId("graph-pages").hidden = pages < 2;
  byId("previous-page").disabled = graphPage === 0;
  byId("next-page").disabled = graphPage + 1 >= pages;
  const scroll = byId("graph-scroll");
  scroll.hidden = !visible.length;
  scroll.scrollLeft = 0;
  scroll.scrollTop = 0;
  byId("graph-lists").hidden = !visible.length;
  byId("graph-status").textContent = visible.length
    ? `Showing claims ${start + 1}–${start + visible.length} of ${matching.length}.`
    : edges.length ? "No confirmed claims match these filters." : "No confirmed claims are available.";
  if (!visible.length) return;

  const incident = new Map();
  const parallels = new Map();
  for (const edge of visible) {
    for (const id of new Set([edge.subject, edge.object])) {
      if (!incident.has(id)) incident.set(id, []);
      incident.get(id).push(edge);
    }
    const pair = JSON.stringify([edge.subject, edge.object].sort());
    if (!parallels.has(pair)) parallels.set(pair, []);
    parallels.get(pair).push(edge);
  }
  const {positions, width, height} = placeNodes(incident);
  const padding = Math.max(...Array.from(parallels.values(), group => (group.length - 1) * 25));
  svg.setAttribute("width", width + padding * 2);
  svg.setAttribute("height", height + padding * 2);
  svg.setAttribute("viewBox", [-padding, -padding, width + padding * 2, height + padding * 2].join(" "));
  for (const group of parallels.values()) {
    for (const [index, edge] of group.entries()) {
      const lane = edge.subject <= edge.object ? index : group.length - index - 1;
      const route = routeEdge(positions.get(edge.subject), positions.get(edge.object), lane, group.length);
      const control = svgElement(network, "g", {class: "edge"});
      const label = claimLabel(edge);
      svgElement(control, "title", {}, label);
      svgElement(control, "path", {d: route.path, class: "line", "marker-end": "url(#arrow)"});
      svgElement(control, "path", {d: route.path, class: "hit"});
      svgElement(control, "text", {x: route.x, y: route.y}, edge.relation);
      graphControl(control, edgeList, "edge", edge.id, label, () => showEdge(edge));
    }
  }
  for (const [id, {x, y}] of positions) {
    const label = entityName(id);
    const characters = Array.from(label);
    const control = svgElement(network, "g", {class: "node"});
    svgElement(control, "title", {}, label);
    svgElement(control, "rect", {x: x - 68, y: y - 18, width: 136, height: 36, rx: 6});
    const short = characters.length > 16 ? characters.slice(0, 15).join("") + "…" : label;
    const caption = svgElement(control, "text", {x, y}, short);
    if (caption.getComputedTextLength?.() > 124) {
      caption.setAttribute("textLength", 124);
      caption.setAttribute("lengthAdjust", "spacingAndGlyphs");
    }
    graphControl(control, nodeList, "node", id, label, () => showNode(id, incident.get(id)));
  }
  updateSelection();
}

for (const [id, delta] of [["previous-page", -1], ["next-page", 1]]) {
  byId(id).addEventListener("click", () => {
    graphPage += delta;
    drawGraph();
    if (byId(id).disabled) byId(delta > 0 ? "previous-page" : "next-page").focus();
  });
}
byId("candidate-search").addEventListener("input", renderCandidates);
drawGraph();
renderCandidates();
renderProofs();
renderStaged();
</script>
</body>
</html>
"""
