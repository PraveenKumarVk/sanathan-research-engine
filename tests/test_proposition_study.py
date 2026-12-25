"""End-to-end tests for temporal propositions in a study run. Uses freshly built local indexes only."""
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from research_engine.corpus import DEFAULT_CORPUS, build_index
from research_engine.notebook import history, replay_study, save
from research_engine.research import canonical, fingerprint
from research_engine.viewer import render_study
from research_engine.workflow import study

QUESTION = "Does the Rigveda express uncertainty about creation?"
ROOT = Path(__file__).resolve().parents[1]
SENTENCE = "The Gods are later than this world's production."
FIRST_QUESTION = "Who verily knows and who can here declare it, whence it was born and whence comes this creation?"
LAST_QUESTION = "Who knows then whence it first came into being?"
P6, P7 = "rigveda_griffith_rayudu:13155-13155", "rigveda_griffith_rayudu:13156-13156"
STANCES = {"SUPPORTS", "CONTRADICTS", "INTERPRETS", "DISPUTES", "LATER_THAN", "EARLIER_THAN"}


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.external = [], [], []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if "href" in values:
            self.links.append(values["href"])
        if tag in ("script", "img", "iframe", "object", "link"):
            self.external.append(tag)


def propositions(run, pid=None):
    items = run["analysis"]["propositions"]
    return [p for p in items if pid is None or p["passage_id"] == pid]


def proposition_review(prop, decision="confirm", reviewer="Reviewer A", **over):
    base = dict(kind="proposition", question=QUESTION, proposition_id=prop["id"], passage_id=prop["passage_id"],
                quote=prop["quote"], decision=decision, reviewer=reviewer, version="r1",
                note="Synthetic test fixture")
    base.update(over)
    return base


class PropositionStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.db, cls.other = cls.root / "a.db", cls.root / "b.db"
        build_index(cls.db)
        build_index(cls.other)
        cls.run6 = cls.study(cls.db, reference="10.129.6")
        cls.manifest = {m["source_id"]: m for m in json.loads((DEFAULT_CORPUS / "manifest.json").read_text())}

    @staticmethod
    def study(db, question=QUESTION, **options):
        options = dict(dict(work="Rigveda", limit=3), **options)
        with patch("socket.socket", side_effect=AssertionError("unexpected network call")):
            return study(db, question, **options)

    def evidence(self, run, pid):
        return next(item for item in run["evidence"] if item["passage"]["id"] == pid)

    def accepted6(self):
        found = [p for p in propositions(self.run6, P6) if p["decision"] == "accept"]
        self.assertEqual(len(found), 1)
        return found[0]

    # Extraction ----------------------------------------------------------------------------

    def test_verse_six_quote_arguments_and_source_lines(self):
        self.assertIsInstance(self.run6["analysis"]["propositions"], list)
        rec = self.accepted6()
        item = self.evidence(self.run6, P6)
        text = item["passage"]["text"]
        self.assertEqual(rec["quote"], SENTENCE)
        self.assertEqual((rec["subject"], rec["object"]), ("this world's production", "The Gods"))
        self.assertEqual(text[rec["start"]:rec["end"]], SENTENCE)
        self.assertEqual(rec["relation"], "PRECEDES")
        self.assertEqual((rec["rule_id"], rec["rule_version"]), ("later-than", 1))
        self.assertEqual(rec["review_status"], "unreviewed")
        self.assertEqual(rec["reviews"], [])
        self.assertEqual((rec["source_id"], rec["reference"]), ("rigveda_griffith_rayudu", "10.129.6"))
        self.assertEqual(rec["attribution"], item["passage"]["translator"])
        checks = rec["checks"]
        self.assertEqual((checks["quote_start"], checks["quote_end"]), (13155, 13155))
        self.assertEqual(checks["source_sha256"], self.manifest["rigveda_griffith_rayudu"]["source_sha256"])
        self.assertTrue(checks["transcription_match"])
        source = (DEFAULT_CORPUS / "sources/rigveda_griffith_rayudu.txt").read_text(encoding="utf-8").split("\n")
        self.assertIn(SENTENCE, source[13155 - 1])

    def test_flanking_questions_are_intact_and_not_extracted(self):
        text = self.evidence(self.run6, P6)["passage"]["text"]
        self.assertIn(FIRST_QUESTION, text)
        self.assertIn(LAST_QUESTION, text)
        self.assertEqual(len(propositions(self.run6, P6)), 1)
        for rec in propositions(self.run6, P6):
            self.assertNotIn("?", rec["quote"])

    def test_verse_seven_is_deferred_with_uncertainty(self):
        run = self.study(self.db, reference="10.129.7")
        recs = propositions(run, P7)
        self.assertEqual(len(recs), 1)
        rec = recs[0]
        self.assertEqual((rec["decision"], rec["modality"]), ("defer", "uncertain"))
        self.assertIsNone(rec["subject"])
        self.assertIsNone(rec["object"])
        self.assertIn("perhaps he knows not", rec["quote"])
        self.assertEqual(self.evidence(run, P7)["passage"]["text"][rec["start"]:rec["end"]], rec["quote"])
        self.assertEqual([p for p in run["analysis"]["propositions"] if p["decision"] == "accept"
                          and p["passage_id"] == P7], [])

    def test_only_selected_passages_in_order_and_no_context_only_records(self):
        run = self.study(self.db, reference="10.129.6", follow=1)
        for each in [run] + run["followups"]:
            selected = [item["passage"]["id"] for item in each["evidence"]]
            order = {pid: i for i, pid in enumerate(selected)}
            recs = each["analysis"]["propositions"]
            self.assertIsInstance(recs, list)
            self.assertTrue(all(p["passage_id"] in order for p in recs))
            keys = [(order[p["passage_id"]], p["start"]) for p in recs]
            self.assertEqual(keys, sorted(keys))
            context_only = {c["id"] for item in each["evidence"] for c in item["context"]} - set(order)
            self.assertFalse({p["passage_id"] for p in recs} & context_only)
            self.assertEqual(len({p["id"] for p in recs}), len(recs))
            for p in recs:
                text = self.evidence(each, p["passage_id"])["passage"]["text"]
                self.assertEqual(text[p["start"]:p["end"]], p["quote"])

    def test_retrieval_and_evidence_are_unchanged_by_propositions(self):
        item = self.evidence(self.run6, P6)
        self.assertEqual(item["quote"], item["quote"].strip())
        self.assertIn(item["quote"], item["passage"]["text"])
        self.assertEqual(self.run6["analysis"]["checks"]["verified_quotes"], len(self.run6["evidence"]))

    # Graph and HTML ------------------------------------------------------------------------

    def test_graph_integrity(self):
        graph = self.run6["analysis"]["graph"]
        nodes = {n["id"] for n in graph["nodes"]}
        self.assertEqual(len(nodes), len(graph["nodes"]))
        for edge in graph["edges"]:
            self.assertIn(edge["source"], nodes)
            self.assertIn(edge["target"], nodes)
            self.assertNotIn(edge["relation"], STANCES)
        for rec in propositions(self.run6):
            self.assertIn("proposition:" + rec["id"], nodes)
            links = [e for e in graph["edges"] if e["target"] == "proposition:" + rec["id"]]
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0]["source"], "passage:" + rec["passage_id"])
            self.assertIn(rec["quote"], links[0]["basis"])

    def test_html_links_are_local_and_unique(self):
        run = self.study(self.db, reference="10.129.6", follow=2)
        html = render_study(run)
        page = Page()
        page.feed(html)
        self.assertFalse(page.external)
        self.assertEqual(len(page.ids), len(set(page.ids)))
        self.assertTrue(all(link.startswith("#") and link[1:] in page.ids for link in page.links))
        self.assertIn("Temporal propositions", html)
        self.assertIn('href="#root-propositions"', html)
        self.assertIn("The Gods", html)
        for index, _ in enumerate(run["followups"], 1):
            self.assertIn(f'id="f{index}-propositions"', html)

    # Follow-up, no-match -------------------------------------------------------------------

    def test_followups_have_their_own_lists(self):
        run = self.study(self.db, reference="10.129.6", follow=1)
        self.assertEqual(len(run["followups"]), 1)
        child = run["followups"][0]
        self.assertIsInstance(child["analysis"]["propositions"], list)
        parent_ids = {p["id"] for p in run["analysis"]["propositions"]}
        child_passages = {i["passage"]["id"] for i in child["evidence"]}
        self.assertTrue(all(p["passage_id"] in child_passages for p in child["analysis"]["propositions"]))
        self.assertFalse(parent_ids & {p["id"] for p in child["analysis"]["propositions"]})

    def test_no_match_has_empty_lists(self):
        empty = self.study(self.db, "zzznonsenseabc", work=None, follow=3)
        self.assertEqual(empty["evidence"], [])
        self.assertEqual(empty["followups"], [])
        self.assertEqual(empty["analysis"]["propositions"], [])
        self.assertIn("Temporal propositions", render_study(empty))

    # Reproducibility -----------------------------------------------------------------------

    def test_same_results_across_builds(self):
        again = self.study(self.other, reference="10.129.6")
        self.assertEqual(canonical(again["analysis"]["propositions"]), canonical(self.run6["analysis"]["propositions"]))
        self.assertEqual(fingerprint(again), fingerprint(self.run6))

    def test_hash_seed_independence(self):
        cmd = [sys.executable, "-m", "research_engine", "research", str(self.db), QUESTION,
               "--work", "Rigveda", "--reference", "10.129.6", "--limit", "2"]
        outputs = [subprocess.check_output(cmd, cwd=ROOT, env=dict(os.environ, PYTHONHASHSEED=seed))
                   for seed in ("2", "17")]
        self.assertEqual(outputs[0], outputs[1])
        self.assertTrue(json.loads(outputs[0])["analysis"]["propositions"])

    def test_save_replay_and_tamper_detection(self):
        folder = self.root / "history"
        key = save(self.run6, folder)
        self.assertEqual(key, save(self.run6, folder))
        saved = json.loads((folder / (key + ".json")).read_bytes())
        self.assertEqual(saved["analysis"]["propositions"], self.run6["analysis"]["propositions"])
        self.assertTrue(replay_study(self.db, saved)["matched"])
        self.assertEqual(len(history(folder)), 1)
        self.assertIn("Temporal propositions", (folder / (key + ".html")).read_text(encoding="utf-8"))
        altered = json.loads(json.dumps(saved))
        for p in altered["analysis"]["propositions"]:
            if p["decision"] == "accept":
                p["subject"] = "The Sages"
        self.assertIn("analysis", replay_study(self.db, altered)["changed_sections"])
        (folder / (key + ".json")).write_text(json.dumps(altered), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "changed"):
            history(folder)

    # Reviews -------------------------------------------------------------------------------

    def hypothesis_review(self):
        item = self.evidence(self.run6, P6)
        return dict(version="test", reviewer="fixture A", passage_id=P6, reading="H1",
                    reading_text=self.run6["plan"]["hypotheses"][0]["reading"], question=QUESTION,
                    quote=item["quote"], relation="SUPPORTS", school="example", confidence=0.5,
                    note="Synthetic test fixture")

    def test_proposition_reviews_apply(self):
        rec = self.accepted6()
        run = self.study(self.db, reference="10.129.6", reviews=[proposition_review(rec)])
        reviewed = [p for p in propositions(run) if p["id"] == rec["id"]][0]
        self.assertEqual(reviewed["review_status"], "confirmed")
        self.assertEqual(reviewed["reviews"][0]["reviewer"], "Reviewer A")
        self.assertEqual({k: v for k, v in reviewed.items() if k not in ("review_status", "reviews")},
                         {k: v for k, v in rec.items() if k not in ("review_status", "reviews")})
        rejected = self.study(self.db, reference="10.129.6", reviews=[proposition_review(rec, "reject")])
        self.assertEqual([p for p in propositions(rejected) if p["id"] == rec["id"]][0]["review_status"], "rejected")
        graph = run["analysis"]["graph"]
        node = next(n for n in graph["nodes"] if n["id"] == "proposition:" + rec["id"])
        self.assertIn("confirmed", node["label"])
        self.assertEqual(node["reviews"], reviewed["reviews"])
        html = render_study(run)
        self.assertIn("Reviewer A", html)

    def test_conflicting_reviewers_are_disputed(self):
        rec = self.accepted6()
        entries = [proposition_review(rec, "confirm", "Reviewer A"), proposition_review(rec, "reject", "Reviewer B")]
        run = self.study(self.db, reference="10.129.6", reviews=entries)
        reviewed = [p for p in propositions(run) if p["id"] == rec["id"]][0]
        self.assertEqual(reviewed["review_status"], "disputed")
        self.assertEqual([r["reviewer"] for r in reviewed["reviews"]], ["Reviewer A", "Reviewer B"])

    def test_proposition_reviews_leave_leads_and_conclusion_alone(self):
        rec = self.accepted6()
        run = self.study(self.db, reference="10.129.6", reviews=[proposition_review(rec)])
        before, after = self.run6["analysis"], run["analysis"]
        self.assertEqual([h["leads"] for h in after["readings"]], [h["leads"] for h in before["readings"]])
        self.assertEqual([h["reviewed"] for h in after["readings"]], [h["reviewed"] for h in before["readings"]])
        self.assertEqual(after["conclusion"], before["conclusion"])
        self.assertEqual(after["reviews"], [])
        self.assertEqual(after["checks"]["reviewed_judgments"], 0)
        self.assertEqual(after["findings"], before["findings"])
        self.assertEqual(after["claims"], before["claims"])
        self.assertEqual(run["evidence"], self.run6["evidence"])
        self.assertNotEqual(fingerprint(run), fingerprint(self.run6))

    def test_other_questions_reviews_are_ignored(self):
        rec = self.accepted6()
        run = self.study(self.db, reference="10.129.6",
                         reviews=[proposition_review(rec, question="A different question?", quote="not a quote")])
        self.assertEqual(run["analysis"]["propositions"], self.run6["analysis"]["propositions"])

    def test_invalid_and_tampered_reviews_fail(self):
        rec = self.accepted6()
        seven = propositions(self.study(self.db, reference="10.129.7"), P7)[0]
        bad = [proposition_review(rec, quote=rec["quote"] + " extra"), proposition_review(rec, quote="fake"),
               proposition_review(rec, proposition_id="0" * len(rec["id"])),
               proposition_review(rec, passage_id=P7), proposition_review(rec, passage_id="x:1-1"),
               proposition_review(rec, decision="maybe"), proposition_review(rec, reviewer=" "),
               proposition_review(rec, note=""), proposition_review(rec, version=None),
               proposition_review(seven)]
        for entry in bad:
            with self.subTest(entry={k: entry[k] for k in ("proposition_id", "passage_id", "decision")}):
                with self.assertRaises(ValueError):
                    self.study(self.db, reference="10.129.6", reviews=[entry])
        with self.assertRaises(ValueError):
            self.study(self.db, reference="10.129.7", reviews=[proposition_review(seven)])

    def run_cli(self, entries, *extra):
        path = self.root / "reviews.jsonl"
        path.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
        cmd = [sys.executable, "-m", "research_engine", "research", str(self.db), QUESTION, "--work", "Rigveda",
               "--reference", "10.129.6", "--limit", "3", "--reviews", str(path), *extra]
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")

    def test_cli_accepts_mixed_reading_and_proposition_reviews(self):
        rec = self.accepted6()
        entries = [self.hypothesis_review(), proposition_review(rec), proposition_review(rec, "reject", "Reviewer B")]
        done = self.run_cli(entries)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(len(result["analysis"]["reviews"]), 1)
        self.assertEqual(result["analysis"]["reviews"][0]["reading"], "H1")
        reviewed = [p for p in result["analysis"]["propositions"] if p["id"] == rec["id"]][0]
        self.assertEqual(reviewed["review_status"], "disputed")
        self.assertEqual(len(reviewed["reviews"]), 2)
        self.assertEqual(result["analysis"]["checks"]["reviewed_judgments"], 1)
        direct = self.study(self.db, reference="10.129.6", reviews=entries)
        self.assertEqual(canonical(direct), canonical(result))

    def test_cli_rejects_tampered_and_invalid_proposition_reviews(self):
        rec = self.accepted6()
        for entry in (proposition_review(rec, quote="fake"), proposition_review(rec, decision="maybe"),
                      proposition_review(rec, proposition_id="0" * len(rec["id"]))):
            with self.subTest(decision=entry["decision"], quote=entry["quote"]):
                done = self.run_cli([entry])
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(done.stdout, "")
                self.assertTrue(done.stderr.strip())

    # Metrics -------------------------------------------------------------------------------

    def test_metrics_module_runs_on_its_own_fixture(self):
        done = subprocess.run([sys.executable, "-m", "tests.proposition_metrics"], cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(list(result), ["PRECEDES"])
        groups = result["PRECEDES"]
        self.assertEqual(list(groups), sorted(groups))
        self.assertEqual(set(groups), {"digital", "mixed", "ocr"})
        fixture = [json.loads(line) for line in (ROOT / "tests/temporal_eval.jsonl").read_text(
            encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(sum(g["cases"] for g in groups.values()), len(fixture))
        for stats in groups.values():
            self.assertEqual(set(stats), {"cases", "tp", "fp", "fn", "abstentions", "precision", "recall"})
            for key in ("precision", "recall"):
                self.assertTrue(stats[key] is None or 0 <= stats[key] <= 1)
        self.assertEqual(sum(g["tp"] + g["fn"] for g in groups.values()),
                         sum(len(c["expected"]) for c in fixture))


if __name__ == "__main__":
    unittest.main()
