"""Unit tests for the 'Temporal propositions' viewer section using minimal run fixtures."""
import copy
from html.parser import HTMLParser
import unittest

from research_engine.viewer import section

PID = "src:1-1"
PID2 = "src:2-2"
PREFIX = "root"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.tags = [], [], []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        self.tags.append(tag)
        if "id" in values:
            self.ids.append(values["id"])
        if "href" in values:
            self.links.append(values["href"])


def passage(pid, ref, text):
    return dict(id=pid, source_id="src", work="Rigveda", collection="Shruti", translator="A Translator",
                edition="Edition", language="en", source_url="https://example.invalid/x", license="test",
                quality="digital_transcription", source_file="sources/src.txt", reference=ref,
                reference_granularity="verse", content_type="translation", line_start=1, line_end=1,
                text=text, word_count=len(text.split()), chunk_index=1, text_sha256="0" * 64, verse="1",
                partition="chunks_text.jsonl", quality_flags=[])


def evidence(pid, ref, text, quote):
    return dict(passage=passage(pid, ref, text), context=[], found_by=["question"], quote=quote,
                checks=dict(quote_start=1, quote_end=1, source_sha256="f" * 64, transcription_match=True),
                signals={"H1": [], "H2": []}, anchors=[], terms=[])


def proposition(n, pid, decision="accept", status="unreviewed", reviews=(), **over):
    quote = f"Fire {n} is later than the sun."
    base = dict(version=1, id=f"{n:02d}" * 16, rule_id="later-than", rule_version=1, passage_id=pid, reference="1.1.1",
                source_id="src", edition="Edition", attribution="A Translator", quote=quote, start=0,
                end=len(quote), checks=dict(quote_start=1, quote_end=1), subject="the sun" if decision == "accept" else None,
                relation="PRECEDES", object=f"Fire {n}" if decision == "accept" else None,
                polarity="positive" if decision == "accept" else "unknown", modality="asserted",
                decision=decision, reason=f"Reason {n} for the decision.", review_status=status,
                reviews=[dict(r) for r in reviews])
    base.update(over)
    return base


def make_run(propositions=None):
    text1 = "1. Fire 1 is later than the sun. Who knows?"
    text2 = "2. Perhaps fire 3 is later than the sun."
    run = dict(
        request=dict(question="Is fire later than the sun?", work="Rigveda", reference=None, limit=2),
        searches=[dict(label="question", selected=[PID, PID2], version=1, request={}, tokens=[],
                       bm25_terms=[], weights={}, merge="x", steps=[], guide=dict(effective_work="Rigveda"))],
        evidence=[evidence(PID, "1.1.1", text1, "Fire 1 is later than the sun."),
                  evidence(PID2, "1.1.2", text2, "Perhaps fire 3 is later than the sun.")],
        plan=dict(hypotheses=[]), engine={}, index={}, runtime={}, library="x", review_set="y",
        literature=dict(total=0, matched=0, results=[], limitation="None.", rule="none"),
        analysis=dict(readings=[dict(id="H1", reading="R1", question="Q1?", cues=[], leads=[], reviewed={}),
                                dict(id="H2", reading="R2", question="Q2?", cues=[], leads=[], reviewed={})],
                      graph=dict(nodes=[], edges=[], legend="Legend."), shared={}, issues=[], claims=[],
                      findings=[], conclusion="Insufficient evidence.", reviews=[],
                      checks=dict(verified_quotes=2, reviewed_judgments=0, unique_passages=2, sources=1)))
    for item in run["analysis"]["readings"]:
        item["reviewed"] = {k: [] for k in ("SUPPORTS", "CONTRADICTS", "INTERPRETS", "DISPUTES")}
    if propositions is not None:
        run["analysis"]["propositions"] = propositions
    return run


def render(propositions=None, prefix=PREFIX):
    return section(make_run(propositions), prefix)


def parse(html):
    page = Page()
    page.feed(html)
    return page


def block(html, prefix=PREFIX):
    """The HTML between the propositions heading and the next top-level heading."""
    start = html.index(f'id="{prefix}-propositions"')
    nxt = html.find("<h2", start + 1)
    return html[start:nxt if nxt != -1 else len(html)]


class PropositionSectionTests(unittest.TestCase):
    def test_navigation_anchor_and_heading(self):
        html = render([proposition(1, PID)])
        self.assertIn(f'href="#{PREFIX}-propositions"', html)
        self.assertRegex(html, rf'<h2 id="{PREFIX}-propositions">[^<]*Temporal propositions')
        page = parse(html)
        self.assertIn(f"{PREFIX}-propositions", page.ids)
        self.assertLess(html.index(f'href="#{PREFIX}-propositions"'), html.index("</nav>"))

    def test_prefix_is_used_for_follow_up_sections(self):
        html = render([proposition(1, PID)], "f2")
        self.assertIn('href="#f2-propositions"', html)
        self.assertIn('id="f2-propositions"', html)
        self.assertNotIn("root-propositions", html)

    def test_values_are_shown(self):
        html = block(render([proposition(1, PID), proposition(2, PID, "reject", polarity="negative"),
                             proposition(3, PID2, "defer", modality="uncertain")]))
        for expected in ("Fire 1", "the sun", "Fire 1 is later than the sun.", "the sun PRECEDES Fire 1",
                         "Rule <code>later-than</code> v1",
                         "Reason 1 for the decision.", "Reason 2 for the decision.", "Reason 3 for the decision.",
                         "accept", "reject", "defer", "uncertain", "unreviewed"):
            self.assertIn(expected, html)

    def test_values_are_escaped(self):
        nasty = '<script>alert("x")</script>&<b>'
        item = proposition(1, PID, subject=nasty, object="<img src=x>", quote=nasty, reason="<i>why</i>",
                           reviews=[dict(reviewer="<u>R</u>", decision="confirm", note="<svg onload=1>", version="v")],
                           review_status="confirmed", attribution="<em>T</em>", reference="<r>")
        html = render([item])
        self.assertNotIn("<script>alert", html)
        for raw in ("<img src=x>", "<i>why</i>", "<u>R</u>", "<svg onload=1>", "<em>T</em>", "<r>"):
            self.assertNotIn(raw, html)
        self.assertIn("&lt;script&gt;", block(html))
        self.assertIn("&lt;img src=x&gt;", block(html))
        self.assertNotIn("script", parse(html).tags)

    def test_citations_link_to_evidence(self):
        html = render([proposition(1, PID), proposition(2, PID2, "defer")])
        page = parse(html)
        text = block(html)
        self.assertIn(f'href="#{PREFIX}-e1"', text)
        self.assertIn(f'href="#{PREFIX}-e2"', text)
        self.assertIn(f"{PREFIX}-e1", page.ids)
        self.assertIn(f"{PREFIX}-e2", page.ids)

    def test_links_resolve_and_ids_are_unique(self):
        props = [proposition(1, PID), proposition(2, PID, "reject"), proposition(3, PID2, "defer"),
                 proposition(4, PID2, status="disputed", reviews=[
                     dict(reviewer="A", decision="confirm", note="n1", version="v"),
                     dict(reviewer="B", decision="reject", note="n2", version="v")])]
        page = parse(render(props))
        self.assertEqual(len(page.ids), len(set(page.ids)))
        for link in page.links:
            self.assertTrue(link.startswith("#"), link)
            self.assertIn(link[1:], page.ids)

    def test_qualifications_and_decisions_are_visible(self):
        html = block(render([proposition(3, PID2, "defer", modality="uncertain", polarity="unknown",
                                         reason="Marked by perhaps, so left for review."),
                             proposition(2, PID, "reject", polarity="negative", modality="asserted",
                                         reason="Negated by not.")]))
        self.assertIn("Marked by perhaps, so left for review.", html)
        self.assertIn("Negated by not.", html)
        self.assertIn("uncertain", html)
        self.assertIn("negative", html)

    def test_reviews_are_shown_with_status(self):
        reviews = [dict(reviewer="Reviewer Ann", decision="confirm", note="Checked the wording", version="v1"),
                   dict(reviewer="Reviewer Bo", decision="reject", note="Reads as speech", version="v2")]
        html = block(render([proposition(1, PID, status="disputed", reviews=reviews)]))
        self.assertIn("disputed", html)
        for review in reviews:
            self.assertIn(review["reviewer"], html)
            self.assertIn(review["note"], html)
        self.assertIn("confirm", html)

    def test_empty_list_still_renders_the_section(self):
        html = render([])
        self.assertIn(f'href="#{PREFIX}-propositions"', html)
        self.assertIn("Temporal propositions", html)
        self.assertNotIn("later-than</code> v1", html)
        page = parse(html)
        for link in page.links:
            self.assertIn(link[1:], page.ids)

    def test_legacy_run_without_propositions_renders(self):
        run = make_run(None)
        self.assertNotIn("propositions", run["analysis"])
        before = copy.deepcopy(run)
        html = section(run, PREFIX)
        self.assertEqual(run, before)
        self.assertIn("Is fire later than the sun?", html)
        self.assertNotIn("Temporal propositions", html)
        self.assertNotIn(f"{PREFIX}-propositions", html)

    def test_rendering_is_deterministic_and_does_not_mutate(self):
        run = make_run([proposition(1, PID), proposition(2, PID2, "defer")])
        before = copy.deepcopy(run)
        self.assertEqual(section(run, PREFIX), section(run, PREFIX))
        self.assertEqual(run, before)


if __name__ == "__main__":
    unittest.main()
