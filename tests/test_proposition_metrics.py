"""Tests for tests.proposition_metrics.score with an injected extractor, and the evaluation fixture."""
import copy
import hashlib
import json
from pathlib import Path
import unittest

from tests.proposition_metrics import score

FIXTURE = Path(__file__).with_name("temporal_eval.jsonl")
DEVELOPMENT = Path(__file__).with_name("test_temporal.py")
GROUPS = ("digital", "mixed", "ocr")
STAT_KEYS = {"cases", "tp", "fp", "fn", "abstentions", "precision", "recall"}
ROW_FIELDS = {"source_id", "work", "collection", "translator", "edition", "language", "source_url", "license",
              "quality", "source_file", "id", "reference", "reference_granularity", "content_type",
              "line_start", "line_end", "text", "word_count", "chunk_index", "text_sha256", "partition",
              "quality_flags"}


def load():
    return [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines() if line.strip()]


def group_of(row):
    if row["quality"] == "ocr_unverified" or "ocr_needs_scan_verification" in row["quality_flags"]:
        return "ocr"
    if row["content_type"] != "translation" or "mixed_or_secondary_content" in row["quality_flags"]:
        return "mixed"
    return "digital"


def row(rid, text="1. Fire is later than the sun.", **over):
    base = dict(source_id="rigveda_griffith_rayudu", work="Rigveda", collection="Shruti / Veda",
                translator="Ralph T. H. Griffith", edition="1896", language="en", source_url="u", license="l",
                quality="digital_transcription", source_file="s", id=rid, reference="1.1.1",
                reference_granularity="verse", content_type="translation", line_start=1, line_end=1,
                text=text, word_count=7, chunk_index=1, text_sha256="0" * 64, partition="chunks_text.jsonl",
                quality_flags=[])
    base.update(over)
    return base


def case(rid, expected=(), **over):
    return dict(row=row(rid, **over), expected=[dict(e) for e in expected])


def exp(subject="Fire", obj="the sun", start=3, end=31):
    return dict(subject=subject, object=obj, start=start, end=end)


def rec(subject="Fire", obj="the sun", start=3, end=31, decision="accept"):
    return dict(version=1, id="a" * 16, rule_id="later-than-v1", decision=decision, subject=subject,
                object=obj, start=start, end=end, relation="LATER_THAN")


def scorer(table):
    def extract(item):
        return table.get(item["id"], [])
    return extract


def stats(result, group):
    return result["LATER_THAN"][group]


class ScoreTests(unittest.TestCase):
    def test_empty_input(self):
        self.assertEqual(score([], scorer({})), {"LATER_THAN": {}})

    def test_exact_match(self):
        result = score([case("a", [exp()])], scorer({"a": [rec()]}))
        self.assertEqual(stats(result, "digital"), dict(cases=1, tp=1, fp=0, fn=0, abstentions=0,
                                                         precision=1.0, recall=1.0))
        self.assertEqual(set(result["LATER_THAN"]), {"digital"})

    def test_duplicate_predictions_count_once(self):
        result = score([case("a", [exp()])], scorer({"a": [rec(), rec()]}))
        s = stats(result, "digital")
        self.assertEqual((s["tp"], s["fp"], s["fn"]), (1, 1, 0))
        self.assertEqual(s["precision"], 0.5)
        self.assertEqual(s["recall"], 1.0)

    def test_repeated_expected_tuples_match_one_to_one(self):
        two = [exp(), exp()]
        once = score([case("a", two)], scorer({"a": [rec()]}))
        self.assertEqual((stats(once, "digital")["tp"], stats(once, "digital")["fn"]), (1, 1))
        twice = score([case("a", two)], scorer({"a": [rec(), rec()]}))
        self.assertEqual((stats(twice, "digital")["tp"], stats(twice, "digital")["fp"],
                          stats(twice, "digital")["fn"]), (2, 0, 0))

    def test_wrong_arguments_or_spans(self):
        wrong = {"subject": rec(subject="Wind"), "object": rec(obj="the moon"), "start": rec(start=4),
                 "end": rec(end=30)}
        for name, record in wrong.items():
            with self.subTest(name=name):
                s = stats(score([case("a", [exp()])], scorer({"a": [record]})), "digital")
                self.assertEqual((s["tp"], s["fp"], s["fn"]), (0, 1, 1))
                self.assertEqual((s["precision"], s["recall"]), (0.0, 0.0))

    def test_whitespace_or_case_differences_are_not_matches(self):
        for record in (rec(subject="fire"), rec(subject="Fire "), rec(obj="The sun")):
            s = stats(score([case("a", [exp()])], scorer({"a": [record]})), "digital")
            self.assertEqual((s["tp"], s["fp"], s["fn"]), (0, 1, 1))

    def test_non_accept_records_are_not_predictions(self):
        for decision in ("reject", "defer"):
            result = score([case("a", [exp()])], scorer({"a": [rec(decision=decision)]}))
            s = stats(result, "digital")
            self.assertEqual((s["tp"], s["fp"], s["fn"]), (0, 0, 1))

    def test_abstention_is_one_per_row_with_defer_and_no_accept(self):
        defers = [rec(decision="defer", subject=None, object=None), rec(decision="defer", subject=None, object=None)]
        result = score([case("a"), case("b"), case("c", [exp()]), case("d", [exp()])],
                       scorer({"a": defers, "b": [rec(decision="reject", subject=None, object=None)],
                               "c": defers + [rec()], "d": defers}))
        s = stats(result, "digital")
        self.assertEqual(s["abstentions"], 2)  # a and d; c has an accept, b only a reject
        self.assertEqual((s["cases"], s["tp"], s["fp"], s["fn"]), (4, 1, 0, 1))

    def test_missed_positives_and_zero_denominators(self):
        missed = stats(score([case("a", [exp()])], scorer({})), "digital")
        self.assertEqual((missed["tp"], missed["fp"], missed["fn"]), (0, 0, 1))
        self.assertIsNone(missed["precision"])
        self.assertEqual(missed["recall"], 0.0)
        spurious = stats(score([case("b")], scorer({"b": [rec()]})), "digital")
        self.assertEqual((spurious["tp"], spurious["fp"], spurious["fn"]), (0, 1, 0))
        self.assertEqual(spurious["precision"], 0.0)
        self.assertIsNone(spurious["recall"])
        quiet = stats(score([case("c")], scorer({})), "digital")
        self.assertEqual((quiet["cases"], quiet["tp"], quiet["fp"], quiet["fn"]), (1, 0, 0, 0))
        self.assertIsNone(quiet["precision"])
        self.assertIsNone(quiet["recall"])

    def test_groups_are_sorted_and_only_observed(self):
        cases = [case("o", quality="ocr_unverified", quality_flags=["ocr_needs_scan_verification"],
                      partition="chunks_ocr.jsonl"),
                 case("m", content_type="commentary", quality_flags=["mixed_or_secondary_content"]),
                 case("d", [exp()])]
        result = score(cases, scorer({"d": [rec()]}))
        self.assertEqual(list(result), ["LATER_THAN"])
        self.assertEqual(list(result["LATER_THAN"]), ["digital", "mixed", "ocr"])
        for group in GROUPS:
            self.assertEqual(set(stats(result, group)), STAT_KEYS)
            self.assertEqual(stats(result, group)["cases"], 1)
        only = score([cases[1]], scorer({}))
        self.assertEqual(list(only["LATER_THAN"]), ["mixed"])

    def test_statistics_sum_across_cases(self):
        cases = [case("a", [exp()]), case("b", [exp()]), case("c")]
        result = score(cases, scorer({"a": [rec()], "b": [rec(start=9)], "c": [rec()]}))
        s = stats(result, "digital")
        self.assertEqual((s["cases"], s["tp"], s["fp"], s["fn"]), (3, 1, 2, 1))
        self.assertAlmostEqual(s["precision"], 1 / 3)
        self.assertAlmostEqual(s["recall"], 1 / 2)

    def test_extract_receives_each_row_and_inputs_are_unchanged(self):
        cases = [case("a", [exp()]), case("b")]
        before, seen = copy.deepcopy(cases), []

        def extract(item):
            seen.append(item["id"])
            return []
        score(cases, extract)
        self.assertEqual(seen, ["a", "b"])
        self.assertEqual(cases, before)

    def test_extractor_errors_propagate(self):
        def broken(item):
            raise ValueError("bad row")
        with self.assertRaisesRegex(ValueError, "bad row"):
            score([case("a")], broken)

    def test_result_is_json_serializable_and_deterministic(self):
        cases = [case("a", [exp()]), case("b")]
        first = score(cases, scorer({"a": [rec()]}))
        self.assertEqual(json.dumps(first), json.dumps(score(cases, scorer({"a": [rec()]}))))


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load()

    def test_shape_and_unique_ids(self):
        self.assertGreaterEqual(len(self.cases), 15)
        ids = [c["row"]["id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)))
        for c in self.cases:
            self.assertEqual(set(c), {"row", "expected"})
            self.assertTrue(ROW_FIELDS <= set(c["row"]), c["row"]["id"])
            self.assertIsInstance(c["expected"], list)
            self.assertEqual(c["row"]["source_id"], "rigveda_griffith_rayudu")
            self.assertEqual(c["row"]["translator"], "Ralph T. H. Griffith")

    def test_text_integrity(self):
        for c in self.cases:
            r = c["row"]
            self.assertEqual(hashlib.sha256(r["text"].encode()).hexdigest(), r["text_sha256"])
            self.assertEqual(r["word_count"], len(r["text"].split()))
            self.assertTrue(r["text"].strip())
            self.assertLessEqual(r["line_start"], r["line_end"])

    def test_expected_tuples_are_exact(self):
        for c in self.cases:
            text, seen = c["row"]["text"], set()
            for e in c["expected"]:
                self.assertEqual(set(e), {"subject", "object", "start", "end"})
                self.assertIsInstance(e["start"], int)
                self.assertIsInstance(e["end"], int)
                self.assertTrue(0 <= e["start"] < e["end"] <= len(text))
                sentence = text[e["start"]:e["end"]]
                self.assertTrue(sentence.endswith("."), sentence)
                self.assertIn(" later than ", sentence)
                self.assertTrue(sentence.startswith(e["subject"]))
                self.assertTrue(sentence.rstrip(".").endswith(e["object"]))
                self.assertNotIn((e["start"], e["end"]), seen)
                seen.add((e["start"], e["end"]))

    def test_every_group_is_nonempty_with_the_expected_mix(self):
        groups = {g: [c for c in self.cases if group_of(c["row"]) == g] for g in GROUPS}
        for name, members in groups.items():
            self.assertTrue(members, name)
        self.assertTrue(any(c["expected"] for c in groups["digital"]))
        self.assertTrue(any(not c["expected"] for c in groups["digital"]))
        # Mixed and OCR rows are controls, so their text is searched but nothing is expected.
        for name in ("mixed", "ocr"):
            self.assertTrue(all(not c["expected"] for c in groups[name]), name)
            self.assertTrue(all(" later than " in c["row"]["text"] for c in groups[name]), name)
        for c in groups["ocr"]:
            self.assertEqual(c["row"]["quality"], "ocr_unverified")
            self.assertIn("ocr_needs_scan_verification", c["row"]["quality_flags"])
            self.assertEqual(c["row"]["partition"], "chunks_ocr.jsonl")
        for c in groups["mixed"]:
            self.assertIn("mixed_or_secondary_content", c["row"]["quality_flags"])
            self.assertNotEqual(c["row"]["content_type"], "translation")

    def test_required_case_kinds(self):
        texts = [c["row"]["text"].lower() for c in self.cases]
        digital = [c for c in self.cases if group_of(c["row"]) == "digital"]
        self.assertTrue(any(" not later than " in t or " never later than " in t for t in texts))
        self.assertTrue(any("perhaps" in t or "whether" in t for t in texts))
        self.assertTrue(any("?" in t for t in texts))
        self.assertTrue(any(len(c["expected"]) >= 2 for c in digital), "repeated sentences")
        self.assertTrue(any("duplicate_reference" in c["row"]["quality_flags"] for c in digital))
        self.assertGreaterEqual(sum(bool(c["expected"]) for c in digital), 4, "several affirmative forms")
        for c in self.cases:
            if c["row"]["quality_flags"] == []:
                self.assertEqual(c["row"]["quality"], "digital_transcription")
                self.assertEqual(c["row"]["partition"], "chunks_text.jsonl")

    def test_rows_are_not_reused_from_development(self):
        development = DEVELOPMENT.read_text(encoding="utf-8")
        for c in self.cases:
            self.assertNotIn(c["row"]["id"], development)
            for sentence in (c["row"]["text"][e["start"]:e["end"]] for e in c["expected"]):
                self.assertNotIn(sentence, development)
            body = c["row"]["text"].split(". ", 1)[-1]
            self.assertNotIn(body, development)
        self.assertNotIn("Rigveda", FIXTURE.name)

    def test_file_is_utf8_jsonl_with_unicode_control(self):
        raw = FIXTURE.read_bytes()
        raw.decode("utf-8")
        self.assertTrue(any(ord(ch) > 127 for ch in raw.decode("utf-8")))
        for line in raw.decode("utf-8").splitlines():
            self.assertIsInstance(json.loads(line), dict)


if __name__ == "__main__":
    unittest.main()
