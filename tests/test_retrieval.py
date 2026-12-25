"""Small offline corpus with tied scores, repeated references and overlapping source lines."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from research_engine.__main__ import replay
from research_engine.corpus import build_index, digest
from research_engine.report import render_html
from research_engine.retrieval import run_search, search


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "test #1.db"
        self.trace = self.root / "trace.json"
        lines = ["sky and earth", "sky above earth", "river <script> & stone"]
        raw = "\n".join(lines).encode()
        (self.root / "source.txt").write_bytes(raw)
        source = dict(source_id="s", work="Book", translator="A", edition="1",
                      source_file="source.txt", source_url="local", quality="digital_transcription",
                      license="test", collection="test", language="en")
        manifest = [dict(source, source_sha256=digest(raw))]
        (self.root / "manifest.json").write_text(json.dumps(manifest))
        rows = []
        for name, number in [("b", 1), ("a", 1), ("c", 2), ("d", 3)]:
            text = lines[number - 1]
            rows.append(dict(source, id=name, reference=str(number), line_start=number,
                             line_end=number, text=text, text_sha256=digest(text.encode()),
                             content_type="translation", reference_granularity="verse"))
        (self.root / "schema.json").write_text(json.dumps({"required": list(rows[0])}))
        self.chunks = self.root / "chunks_text.jsonl"
        self.chunks.write_text("".join(json.dumps(row) + "\n" for row in rows))
        self.metadata = build_index(self.db, self.root)

    def test_total_order_for_ties_and_context(self):
        trace = run_search(self.db, "sky", work="book", neighbors=1)
        matches = trace["steps"][0]["candidates"]
        self.assertEqual([item["id"] for item in matches], ["a", "b", "c"])
        self.assertEqual(matches[0]["score"], matches[1]["score"])
        exact = search(self.db, reference="1")
        self.assertEqual([hit["passage"]["id"] for hit in exact], ["a", "b"])
        self.assertIn("duplicate_reference", exact[0]["passage"]["quality_flags"])
        self.assertEqual([p["id"] for p in exact[1]["context"]], ["a", "c"])
        self.assertEqual(search(self.db, "sky", work="Other", reference="1"), [])

    def test_fusion_and_decisions(self):
        trace = run_search(self.db, "sky and earth", strategy="phrase-first",
                           reference="3", limit=2, neighbors=0)
        exact, phrase, keywords = trace["steps"]
        self.assertEqual(trace["bm25_terms"], ["sky", "earth"])
        self.assertEqual(phrase["expression"], '"sky and earth"')
        self.assertEqual([r["passage"]["id"] for r in trace["results"]], ["d", "a"])
        self.assertEqual([r["decision"] for r in keywords["candidates"]], ["duplicate", "limit"])
        self.assertTrue(keywords["more_matches"])
        self.assertFalse(phrase["more_matches"])
        self.assertEqual(exact["candidates"][0]["final_rank"], 1)
        self.assertTrue(all(not item["context"] for item in trace["results"]))
        self.assertEqual(len(search(self.db, "sky and earth", strategy="phrase")), 2)

    def test_read_only_and_offline(self):
        before = self.db.read_bytes()
        with patch("socket.socket", side_effect=AssertionError("unexpected network access")):
            run_search(self.db, "earth")
        self.assertEqual(self.db.read_bytes(), before)
        missing = self.root / "missing.db"
        with self.assertRaises(sqlite3.OperationalError):
            search(missing, "earth")
        self.assertFalse(missing.exists())

    def test_empty_terms_and_html_escape(self):
        self.assertEqual(run_search(self.db, "the AND ??")["steps"], [])
        trace = run_search(self.db, 'river "<script>" OR *')
        html = render_html(trace)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("Source, license and checksums", html)
        self.assertEqual(trace["bm25_terms"], ["river", "script"])

    def test_rebuild_and_hash_seeds(self):
        command = [sys.executable, "-m", "research_engine", "search", str(self.db),
                   "sky and earth", "--strategy", "phrase-first", "--explain"]
        first = subprocess.check_output(command, env=dict(os.environ, PYTHONHASHSEED="1"))
        build_index(self.db, self.root)
        second = subprocess.check_output(command, env=dict(os.environ, PYTHONHASHSEED="27"))
        self.assertEqual(first, second)
        self.trace.write_bytes(first)
        self.assertTrue(replay(self.db, self.trace)["matched"])
        trace = json.loads(first)
        trace["steps"][0]["candidates"][0]["score"] = 123
        self.trace.write_text(json.dumps(trace))
        self.assertEqual(replay(self.db, self.trace)["changed_sections"], ["steps"])

    def test_replay_detects_index_changes_and_failed_build_rolls_back(self):
        self.trace.write_text(json.dumps(run_search(self.db, "sky")))
        self.chunks.write_text(self.chunks.read_text().replace('": ', '":'))
        build_index(self.db, self.root)
        self.assertEqual(replay(self.db, self.trace)["changed_sections"], ["index"])
        before = run_search(self.db, "sky")
        (self.root / "source.txt").write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            build_index(self.db, self.root)
        self.assertEqual(run_search(self.db, "sky"), before)


if __name__ == "__main__":
    unittest.main()
