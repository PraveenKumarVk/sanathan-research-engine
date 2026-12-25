"""Integration tests use freshly built local indexes, without model or network access."""
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from research_engine.__main__ import evaluate
from research_engine.corpus import build_index
from research_engine.literature import import_papers
from research_engine.notebook import history, replay_study, save
from research_engine.research import fingerprint
from research_engine.retrieval import run_search
from research_engine.viewer import render_study
from research_engine.workflow import study

QUESTION = "Does the Rigveda express uncertainty about creation?"
ANCHORS = Path(__file__).with_name("anchors.jsonl")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []
        self.external = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if "href" in values:
            self.links.append(values["href"])
        if tag in ("script", "img", "iframe", "object", "link"):
            self.external.append(tag)


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.db = cls.root / "clean.db"
        cls.ocr = cls.root / "ocr.db"
        build_index(cls.db)
        build_index(cls.ocr, include_ocr=True)

    def test_guided_scope_and_anchors(self):
        result = evaluate(self.ocr, ANCHORS, 10, "guided")
        self.assertEqual(result["matched_questions"], 7)
        self.assertGreaterEqual(result["anchor_recall"], .9)
        self.assertEqual(result["results"][-1]["status"], "requires_claim_review")
        trace = run_search(self.db, "Puruṣa", strategy="guided", neighbors=0)
        self.assertIn("purusha", trace["guide"]["expansions"])
        self.assertTrue(any(p["passage"]["reference"].startswith("10.90.") for p in trace["results"]))
        trace = run_search(self.db, "Rigveda and creation", work="Yoga Sutras", strategy="guided")
        self.assertEqual(trace["guide"]["effective_work"], "Yoga Sutras")

    def test_graph_checks_and_counterevidence(self):
        with patch("socket.socket", side_effect=AssertionError("unexpected network call")):
            run = study(self.db, QUESTION, limit=3)
        analysis = run["analysis"]
        self.assertEqual(analysis["checks"]["verified_quotes"], len(run["evidence"]))
        self.assertEqual(analysis["reviews"], [])
        ids = {item["passage"]["id"] for item in run["evidence"]}
        self.assertIn("rigveda_griffith_rayudu:13156-13156", analysis["readings"][1]["leads"])
        self.assertTrue(any("alternatives" in f["text"] for f in analysis["findings"]))
        graph = analysis["graph"]
        nodes = {n["id"] for n in graph["nodes"]}
        for edge in graph["edges"]:
            self.assertIn(edge["source"], nodes)
            self.assertIn(edge["target"], nodes)
            self.assertNotIn(edge["relation"], ("SUPPORTS", "CONTRADICTS"))
            self.assertTrue(set(edge["evidence"]) <= ids)
        for item in run["evidence"]:
            self.assertIn(item["quote"], item["passage"]["text"])
        self.assertTrue(any("knows not" in item["quote"] for item in run["evidence"]))

    def test_ocr_and_edition_warnings(self):
        run = study(self.ocr, "Four aspects of consciousness in the Mandukya Upanishad?", limit=3)
        warnings = [item["reason"] for item in run["analysis"]["issues"]]
        self.assertTrue(any("OCR" in w for w in warnings))
        self.assertTrue(any("commentary" in w for w in warnings))
        self.assertTrue(run["analysis"]["shared"] == {})

    def test_cross_work_connections(self):
        run = study(self.db, "consciousness and matter", limit=6)
        self.assertIn("consciousness", run["analysis"]["shared"])
        self.assertGreater(len(run["analysis"]["shared"]["consciousness"]), 1)

    def test_negative_and_empty(self):
        run = study(self.db, "What is the textual evidence that humans are a final evolutionary stage?")
        self.assertIn("cannot establish", run["analysis"]["conclusion"])
        empty = study(self.db, "zzznonsenseabc", follow=3)
        self.assertEqual(empty["evidence"], [])
        self.assertEqual(empty["followups"], [])
        self.assertIn("No matches", render_study(empty))
        with self.assertRaises(ValueError):
            study(self.db, "creation", follow=4)

    def test_bounded_followup_and_history(self):
        run = study(self.db, "Is consciousness a fundamental property of the universe?", limit=3, follow=3)
        self.assertEqual(len(run["followups"]), 3)
        counts = {h["id"]: len(h["leads"]) for h in run["analysis"]["readings"]}
        self.assertEqual(counts[run["queue"][0]["reason"][:2]], min(counts.values()))
        all_ids = [r["passage"]["id"] for child in [run] + run["followups"] for r in child["evidence"]]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertGreater(run["additional_passages"], 0)
        folder = self.root / "history"
        key = save(run, folder)
        self.assertEqual(key, save(run, folder))
        self.assertEqual(len(history(folder)), 1)
        file = folder / (key + ".json")
        old = json.loads(file.read_bytes())
        self.assertTrue(replay_study(self.db, old)["matched"])
        self.assertIn("index", replay_study(self.ocr, old)["changed_sections"])
        old["analysis"]["claims"] = ["fabricated"]
        self.assertIn("analysis", replay_study(self.db, old)["changed_sections"])
        file.write_text(json.dumps(old))
        with self.assertRaisesRegex(ValueError, "changed"):
            history(folder)

    def test_links_and_escaping(self):
        run = study(self.db, QUESTION + " <script>alert(1)</script>", limit=2, follow=3)
        parser = Links()
        parser.feed(render_study(run))
        self.assertFalse(parser.external)
        self.assertEqual(len(parser.ids), len(set(parser.ids)))
        self.assertGreater(len(parser.links), 20)
        self.assertTrue(all(link.startswith("#") and link[1:] in parser.ids for link in parser.links))

    def test_review_validation_and_disagreement(self):
        run = study(self.db, QUESTION, limit=2)
        rec = run["evidence"][0]
        review = dict(version="test", reviewer="fixture A", passage_id=rec["passage"]["id"],
                      reading="H1", reading_text=run["plan"]["hypotheses"][0]["reading"],
                      question=QUESTION, quote=rec["quote"], relation="SUPPORTS", school="example",
                      confidence=0.5, note="Synthetic test fixture")
        other = dict(review, relation="CONTRADICTS", reviewer="fixture B")
        revised = study(self.db, QUESTION, limit=2, reviews=[review, other])
        self.assertNotEqual(fingerprint(run), fingerprint(revised))
        self.assertTrue(any(f["kind"] == "Contested reading" for f in revised["analysis"]["findings"]))
        with self.assertRaisesRegex(ValueError, "quotation"):
            study(self.db, QUESTION, limit=2, reviews=[dict(review, quote="fake")])
        with self.assertRaisesRegex(ValueError, "hypothesis"):
            study(self.db, QUESTION, limit=2, reviews=[dict(review, reading_text="other")])

    def test_local_papers(self):
        path = self.root / "test-papers.jsonl"
        row = dict(id="a", title="Sleep and dreams", authors="Fixture", version="1",
                   citation="test only", study_type="fixture", abstract="Consciousness and sleep.")
        path.write_text(json.dumps(row))
        papers = import_papers(path)
        run = study(self.db, "sleep and consciousness", papers=papers, limit=2)
        self.assertTrue(run["literature"]["results"])
        self.assertEqual(run["evidence"], study(self.db, "sleep and consciousness", limit=2)["evidence"])
        path.write_text(json.dumps(dict(papers[0], abstract="changed")))
        with self.assertRaisesRegex(ValueError, "checksum"):
            import_papers(path)

    def test_index_reference_tamper(self):
        # Roll back the changed row after testing, leaving the shared fixture intact.
        pid = "rigveda_griffith_rayudu:13156-13156"
        conn = sqlite3.connect(self.db)
        try:
            original = conn.execute("SELECT record FROM passages WHERE id = ?", (pid,)).fetchone()[0]
            altered = dict(json.loads(original), reference="10.129.99")
            conn.execute("UPDATE passages SET record = ? WHERE id = ?", (json.dumps(altered), pid))
            conn.commit()
            with self.assertRaisesRegex(ValueError, "Corpus record mismatch"):
                study(self.db, QUESTION, limit=2)
        finally:
            conn.execute("UPDATE passages SET record = ? WHERE id = ?", (original, pid))
            conn.commit()
            conn.close()

    def test_study_hash_seeds(self):
        cmd = [sys.executable, "-m", "research_engine", "research", str(self.db), QUESTION,
               "--follow", "1", "--limit", "2"]
        def output(seed):
            return subprocess.check_output(cmd, env=dict(os.environ, PYTHONHASHSEED=seed))
        self.assertEqual(output("2"), output("17"))
