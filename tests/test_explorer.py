"""Behavior tests for research_engine.explorer.render using literal study, snapshot and analysis data."""
import copy
import re
from html.parser import HTMLParser

from research_engine.explorer import render

SECTIONS = ["graph", "history", "proofs", "conflicts", "patterns", "comparisons", "passages"]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
SAFE_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()

    def text(self):
        return " ".join(c if isinstance(c, str) else c.text() for c in self.children)

    def inside(self, ancestor):
        node = self
        while node is not None:
            if node is ancestor:
                return True
            node = node.parent
        return False


class Dom(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", [], None)
        self.current = self.root
        self.doctype = None
        self.feed(html)
        self.close()
        self.nodes = list(self.root.walk())
        self.ids = [n.attrs["id"] for n in self.nodes if "id" in n.attrs]
        self.by_id = {n.attrs["id"]: n for n in self.nodes if "id" in n.attrs}
        self.links = [n for n in self.nodes if "href" in n.attrs]

    def handle_decl(self, decl):
        self.doctype = decl

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.current = node.parent

    def handle_data(self, data):
        self.current.children.append(data)

    def section(self, name):
        return self.by_id[name]

    def target(self, link):
        href = link.attrs["href"]
        assert href.startswith("#"), href
        return self.by_id[href[1:]]

    def links_in(self, node):
        return [n for n in node.walk() if n.tag == "a" and "href" in n.attrs]


def assert_standalone_and_valid(dom, html):
    assert dom.doctype and dom.doctype.lower() == "doctype html"
    assert len(dom.ids) == len(set(dom.ids)), "duplicate element ids"
    assert all(SAFE_ID.match(i) for i in dom.ids), [i for i in dom.ids if not SAFE_ID.match(i)]
    for node in dom.nodes:
        assert node.tag not in {"script", "img", "iframe", "object", "embed", "link", "form", "audio", "video"}
        assert not any(k.startswith("on") for k in node.attrs), node.attrs
        assert "src" not in node.attrs and "srcset" not in node.attrs
        assert int(node.attrs.get("tabindex", "0")) >= 0
        if node.tag == "a":
            assert node.attrs["href"].startswith("#") and node.attrs["href"][1:] in dom.by_id, node.attrs
    assert not [n for n in dom.links if not n.attrs["href"].startswith("#")]
    assert "http://" not in html and "https://" not in html
    assert all(name in dom.by_id for name in SECTIONS)
    for node in dom.nodes:
        if node.tag == "details":
            kids = [c for c in node.children if isinstance(c, Node)]
            assert kids and kids[0].tag == "summary"


# Literal fixture data -------------------------------------------------------------------------------

def passage(pid, work, ref, text):
    return dict(id=pid, source_id="src-" + work.lower(), work=work, reference=ref, text=text, translator="T. Translator")


def review(reviewer, decision="confirm", version="r1", note="note", school="Advaita", pid="claim-one"):
    return dict(kind="proposition", question="Q?", proposition_id=pid, passage_id="rig:1", quote="q",
                decision=decision, reviewer=reviewer, version=version, note=note, school=school)


def make_claim(cid, subject, obj, quote, reviews, work="Rigveda", pid="rig:1", school="Advaita",
               studies=("study-aaa",), reference="1.2.3", status="confirmed"):
    record = dict(id=cid, quote=quote, reference=reference, attribution="T. Translator", reviews=reviews,
                  review_status=status, subject=subject, object=obj, decision="accept", relation="PRECEDES",
                  passage_id=pid, source_id="src-" + work.lower())
    return dict(id=cid, subject="entity:" + subject, object="entity:" + obj, relation="PRECEDES",
                source_id="src-" + work.lower(), school=school, work=work, passage_id=pid, record=record,
                studies=list(studies))


def proof(subject, obj, premises, rule=None, school="Advaita", source="src-rigveda"):
    rule = rule or ("given" if len(premises) == 1 else "precedes-transitive-v1")
    return dict(source_id=source, school=school, subject="entity:" + subject, object="entity:" + obj,
                rule=rule, premises=list(premises))


STUDY = dict(request=dict(question="Does the Rigveda speak of fire before smoke?", limit=3, follow=1),
             queue=[dict(question="Concerning fire, which reading first?", reason="H2 had 2 leads. Check first."),
                    dict(question="Second queued question?", reason="Compare recurring wording.")],
             followups=[dict(request=dict(question="Concerning fire, which reading first?"))],
             stop="Stopped at the configured follow-up budget (1).")
CLAIMS = [
    make_claim("claim-one", "fire", "smoke", "Fire rises before smoke.", [review("Reviewer Alice", note="Alice checked")]),
    make_claim("claim-two", "smoke", "ash", "Smoke settles into ash.", [review("Reviewer Bob", pid="claim-two")],
               pid="rig:2", reference="4.5.6"),
    make_claim("claim-three", "ash", "fire", "Ash feeds fire.", [review("Reviewer Cara", pid="claim-three")],
               work="Atharvaveda", pid="ath:1", school="Samkhya", studies=("study-bbb", "study-ccc")),
]
HISTORY = [copy.deepcopy(c) for c in CLAIMS] + [
    make_claim("claim-four", "dust", "dawn", "Dust precedes dawn.",
               [review("Rejecting Person", decision="reject", version="r9", note="Rejected for context",
                       pid="claim-four")], pid="rig:3", status="rejected", studies=("study-ddd",))]
PASSAGES = {
    "rig:1": passage("rig:1", "Rigveda", "1.2.3", "Fire rises before smoke. Text of rig one."),
    "rig:2": passage("rig:2", "Rigveda", "4.5.6", "Smoke settles into ash. Text of rig two."),
    "rig:3": passage("rig:3", "Rigveda", "7.8.9", "Dust precedes dawn. Text of rig three."),
    "ath:1": passage("ath:1", "Atharvaveda", "2.2", "Ash feeds fire. Text of ath one."),
    "ath:9": passage("ath:9", "Atharvaveda", "9.9", "Mention only creation text ath nine."),
    "rig:10": passage("rig:10", "Rigveda", "10.10", "Mention only creation text rig ten."),
}
SNAPSHOT = dict(claims=CLAIMS, history=HISTORY, mentions=[
    dict(concept="concept:creation", work="Rigveda", passage_id="rig:10"),
    dict(concept="concept:creation", work="Atharvaveda", passage_id="ath:9")], passages=PASSAGES)
PROOFS = [proof("fire", "ash", ["claim-one", "claim-two"]), proof("fire", "smoke", ["claim-one"])]
CONFLICTS = [dict(forward=proof("ash", "fire", ["claim-three"], school="Samkhya"),
                  reverse=proof("fire", "ash", ["claim-one", "claim-two"], school="Samkhya"),
                  status="potential conflict")]
PATTERNS = [
    dict(key=["concept", "concept:creation"], works=["Atharvaveda", "Rigveda"], passages=["ath:9", "rig:10"]),
    dict(key=["relation", "entity:fire", "PRECEDES", "entity:smoke"], works=["Atharvaveda", "Rigveda"],
         passages=["ath:1", "rig:1"])]
PAPER = dict(id="paper-1", version="v2", title="Staged emergence", authors="A. Author",
             citation="Author, A. (2020). Staged emergence. Journal of Tests.", abstract="Abstract about staged emergence.",
             study_type="observational")
COMPARISONS = [dict(review=dict(claim_id="claim-one", paper_id="paper-1", paper_version="v2",
                                excerpt="staged emergence", method="Spectral survey method",
                                finding="Ordering observed finding", limitation="Small sample limitation",
                                reviewer="Reviewer Dana", note="Comparison note text", category="analogy"),
                   paper=PAPER, claim_id="claim-one")]


def page(study=STUDY, snap=SNAPSHOT, proofs=PROOFS, conflicts=CONFLICTS, patterns=PATTERNS, comps=COMPARISONS):
    html = render(copy.deepcopy(study), copy.deepcopy(snap), copy.deepcopy(proofs), copy.deepcopy(conflicts),
                  copy.deepcopy(patterns), copy.deepcopy(comps))
    assert isinstance(html, str)
    dom = Dom(html)
    return html, dom


def in_order(dom, section, ids):
    """Find distinct links in the section, in document order, whose targets contain each id in turn."""
    links = dom.links_in(section)
    cursor, targets = 0, []
    for wanted in ids:
        while cursor < len(links) and wanted not in dom.target(links[cursor]).text():
            cursor += 1
        assert cursor < len(links), f"no ordered link for {wanted}"
        targets.append(dom.target(links[cursor]))
        cursor += 1
    assert len({id(t) for t in targets}) == len(targets)
    return targets


# Tests --------------------------------------------------------------------------------------------------

def test_page_is_standalone_local_and_every_link_resolves():
    html, dom = page()
    assert_standalone_and_valid(dom, html)
    assert dom.links, "the page must be navigable"


def test_render_is_deterministic_and_does_not_mutate_inputs():
    args = [copy.deepcopy(x) for x in (STUDY, SNAPSHOT, PROOFS, CONFLICTS, PATTERNS, COMPARISONS)]
    before = copy.deepcopy(args)
    first = render(*args)
    assert args == before
    assert render(*args) == first


def test_study_overview_shows_question_queue_followups_and_stop_reason():
    _, dom = page()
    text = dom.root.text()
    assert "Does the Rigveda speak of fire before smoke?" in text
    assert "H2 had 2 leads. Check first." in text
    assert "Compare recurring wording." in text
    assert "Concerning fire, which reading first?" in text
    assert "Stopped at the configured follow-up budget (1)." in text


def test_claims_are_expandable_with_complete_attribution():
    _, dom = page()
    graph = dom.section("graph")
    details = [n for n in graph.walk() if n.tag == "details"]
    assert len(details) >= len(CLAIMS)
    text = graph.text()
    for claim in CLAIMS:
        record = claim["record"]
        for needle in (claim["id"], claim["source_id"], claim["school"], claim["work"], record["reference"],
                       record["quote"], record["attribution"], *claim["studies"],
                       *(r["reviewer"] for r in record["reviews"])):
            assert needle in text, needle
        owning = [d for d in details if claim["id"] in d.text()]
        assert owning, claim["id"]
        own = owning[0].text()
        for needle in (claim["id"], claim["source_id"], claim["school"], claim["work"], record["reference"],
                       record["quote"], record["attribution"], *claim["studies"], record["reviews"][0]["reviewer"],
                       record["reviews"][0]["note"], record["reviews"][0]["version"]):
            assert needle in own, (claim["id"], needle)


def test_entities_are_linked_headings_with_incoming_and_outgoing_edges():
    _, dom = page()
    graph = dom.section("graph")
    headings = {}
    for name in ("fire", "smoke", "ash"):
        found = [n for n in graph.walk() if n.tag in {"h2", "h3", "h4", "h5", "h6"} and name in n.text().lower()
                 and "id" in n.attrs]
        assert found, name
        headings[name] = found[0]
        assert any(dom.target(link) is found[0] for link in dom.links if link.inside(graph)), name
    lowered = graph.text().lower()
    assert "incoming" in lowered and "outgoing" in lowered
    block = headings["smoke"].parent
    assert "claim-one" in block.text() and "claim-two" in block.text()
    targets = {id(dom.target(link)) for link in dom.links_in(block)}
    assert id(headings["fire"]) in targets and id(headings["ash"]) in targets


def test_history_is_a_separate_section_listing_every_review_version():
    _, dom = page()
    history = dom.section("history")
    assert not history.inside(dom.section("graph")) and not dom.section("graph").inside(history)
    text = history.text()
    for needle in ("Rejecting Person", "r9", "Rejected for context", "reject", "claim-four", "Reviewer Alice",
                   "Reviewer Bob", "Reviewer Cara", "Alice checked"):
        assert needle in text, needle


def test_proofs_list_conclusions_with_ordered_premise_links():
    claims = [make_claim("claim-zed", "fire", "smoke", "Zed quote text.", [review("R", pid="claim-zed")]),
              make_claim("claim-alpha", "smoke", "ash", "Alpha quote text.", [review("R", pid="claim-alpha")], pid="rig:2")]
    snap = dict(SNAPSHOT, claims=claims, history=claims)
    _, dom = page(snap=snap, proofs=[proof("fire", "ash", ["claim-zed", "claim-alpha"])], conflicts=[],
                  patterns=[], comps=[])
    section = dom.section("proofs")
    text = section.text().lower()
    assert "fire" in text and "ash" in text and "precedes-transitive-v1" in text
    first, second = in_order(dom, section, ["claim-zed", "claim-alpha"])
    assert "claim-zed" in first.text() and "claim-alpha" in second.text()


def test_conflicts_show_both_paths_with_premise_links():
    _, dom = page()
    section = dom.section("conflicts")
    assert "potential conflict" in section.text().lower()
    for ids in (["claim-three"], ["claim-one", "claim-two"]):
        in_order(dom, section, ids)
    assert "Samkhya" in section.text()


def test_patterns_warn_about_textual_dependence_and_link_to_passages():
    _, dom = page()
    section = dom.section("patterns")
    text = section.text()
    assert "depend" in text.lower()
    assert "creation" in text and "fire" in text.lower()
    for work in ("Rigveda", "Atharvaveda"):
        assert work in text
    passages = dom.section("passages")
    landed = {dom.target(link).attrs["id"] for link in dom.links_in(section) if dom.target(link).inside(passages)}
    assert len(landed) >= 4
    for pid in ("ath:9", "rig:10", "ath:1", "rig:1"):
        assert any(pid in dom.by_id[i].text() or PASSAGES[pid]["text"] in dom.by_id[i].text()
                   or PASSAGES[pid]["reference"] in dom.by_id[i].text() for i in landed), pid


def test_passages_section_contains_every_passage_even_mention_only_ones():
    _, dom = page()
    text = dom.section("passages").text()
    for item in PASSAGES.values():
        assert item["text"] in text
        assert item["reference"] in text


def test_comparisons_attribute_reviewer_paper_and_findings():
    _, dom = page()
    section = dom.section("comparisons")
    text = section.text()
    review_ = COMPARISONS[0]["review"]
    for needle in (PAPER["citation"], PAPER["version"], review_["excerpt"], review_["method"], review_["finding"],
                   review_["limitation"], review_["reviewer"], review_["note"], review_["category"],
                   review_["claim_id"]):
        assert needle in text, needle
    assert any("claim-one" in dom.target(link).text() for link in dom.links_in(section))


def test_every_empty_section_says_none_explicitly():
    empty_study = dict(request=dict(question="Anything at all?"), queue=[], followups=[], stop="Queue exhausted.")
    empty = dict(claims=[], history=[], mentions=[], passages={})
    html, dom = page(study=empty_study, snap=empty, proofs=[], conflicts=[], patterns=[], comps=[])
    assert_standalone_and_valid(dom, html)
    for name in SECTIONS:
        assert "None" in dom.section(name).text(), name
    assert "Anything at all?" in dom.root.text() and "Queue exhausted." in dom.root.text()
    assert not [n for n in dom.nodes if n.tag == "details"]


def test_sections_without_content_say_none_while_others_render():
    snap = dict(SNAPSHOT, history=[])
    _, dom = page(snap=snap, conflicts=[], comps=[])
    assert "None" in dom.section("history").text()
    assert "None" in dom.section("conflicts").text()
    assert "None" in dom.section("comparisons").text()
    assert "claim-one" in dom.section("graph").text()


def test_hostile_data_is_escaped_and_ids_stay_safe_and_unique():
    evil = "<script>alert(1)</script>"
    img = "<img src=x onerror=alert(1)>"
    quote = 'He said "go" & <b>left</b> ' + img
    ids = ['x" onmouseover="alert(1)', "a b", "a/b", "a&b", "a_b", "A B", "<i>", "1", "", "id#frag"]
    claims = []
    for number, cid in enumerate(ids):
        subject, obj = f"{evil} {number}", f"{img} {number}"
        claims.append(make_claim(cid or f"blank-{number}", subject, obj, quote,
                                 [review(evil, note=img, version='v"1')], work="Work " + img, pid=f"p:{number}",
                                 school=evil, reference=evil, studies=(img,)))
    study = dict(request=dict(question=evil), queue=[dict(question=img, reason=evil)],
                 followups=[dict(request=dict(question=img))], stop=evil)
    passages = {c["passage_id"]: passage(c["passage_id"], "Work " + img, evil, img + " text " + c["passage_id"])
                for c in claims}
    snap = dict(claims=claims, history=copy.deepcopy(claims), mentions=[], passages=passages)
    proofs = [proof(f"{evil} 0", f"{img} 1", [claims[0]["id"], claims[1]["id"]], school=evil)]
    conflicts = [dict(forward=proofs[0], reverse=proof(f"{img} 1", f"{evil} 0", [claims[2]["id"]], school=evil),
                      status="potential conflict")]
    patterns = [dict(key=["concept", "concept:" + evil], works=["Work " + img, evil],
                     passages=[claims[0]["passage_id"], claims[1]["passage_id"]])]
    comps = [dict(review=dict(claim_id=claims[0]["id"], paper_id=img, paper_version=evil, excerpt=img, method=evil,
                              finding=img, limitation=evil, reviewer=img, note=evil, category="analogy"),
                  paper=dict(PAPER, id=img, version=evil, citation=evil + img), claim_id=claims[0]["id"])]
    html, dom = page(study=study, snap=snap, proofs=proofs, conflicts=conflicts, patterns=patterns, comps=comps)
    assert_standalone_and_valid(dom, html)
    assert "<script" not in html.lower() and "<img" not in html.lower() and "<b>" not in html
    assert 'onmouseover="alert' not in html
    text = dom.root.text()
    assert evil in text and img in text and "He said" in text
    assert len([n for n in dom.nodes if n.tag == "details"]) >= len(claims)
    for name in SECTIONS:
        assert dom.section(name).text().strip()


def test_several_versions_of_one_claim_keep_anchors_unique():
    snap = copy.deepcopy(SNAPSHOT)
    other = copy.deepcopy(CLAIMS[0])
    other["record"]["reviews"] = [review("Reviewer Zed", version="r7", note="Second version note")]
    other["studies"] = ["study-zzz"]
    snap["history"] = snap["history"] + [other]
    html, dom = page(snap=snap)
    assert_standalone_and_valid(dom, html)
    text = dom.section("history").text()
    assert "Reviewer Zed" in text and "Second version note" in text and "study-zzz" in text
