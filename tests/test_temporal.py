"""Unit tests for sentence-level 'X is later than Y' extraction. Development rows only."""
import copy
import unittest

from research_engine.propositions import extract_propositions

SOURCE = dict(
    source_id="rigveda_griffith_rayudu", work="Rigveda", collection="Shruti / Veda",
    translator="Ralph T. H. Griffith", edition="1896; digital corpus by Arishinapally Saketh Rayudu (2026)",
    language="en", source_url="https://github.com/SanonRa/rigveda-text",
    license="Underlying translation public domain; Wikisource transcription CC BY-SA 3.0; Rayudu corpus formatting MIT.",
    source_file="sources/rigveda_griffith_rayudu.txt", reference_granularity="verse")
FIELDS = {"version", "id", "rule_id", "rule_version", "passage_id", "reference", "source_id", "edition", "attribution",
          "quote", "start", "end", "checks", "subject", "relation", "object", "polarity", "modality",
          "decision", "reason", "review_status", "reviews"}
V6 = ("6. Who verily knows and who can here declare it, whence it was born and whence comes this "
      "creation? The Gods are later than this world's production. Who knows then whence it first came "
      "into being?")
V7 = ("7. He, the first origin of this creation, whether he formed it all or did not form it, Whose eye "
      "controls this world in highest heaven, he verily knows it, or perhaps he knows not.")


def make_row(text, number=1, **over):
    row = dict(SOURCE, quality="digital_transcription", content_type="translation",
               partition="chunks_text.jsonl", quality_flags=[], id=f"rigveda_griffith_rayudu:{800000 + number}-{800000 + number}",
               reference=f"0.{number}.1", line_start=800000 + number, line_end=800000 + number,
               text=text, word_count=len(text.split()), chunk_index=1, text_sha256="0" * 64, verse="1")
    row.update(over)
    return row


class Recorder:
    """Verifier double. Echoes the quote so tests can match each record to its own check."""

    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def check(self, row, quote):
        self.calls.append((row["id"], quote))
        if self.error:
            raise self.error
        return dict(quote_start=row["line_start"], quote_end=row["line_end"], echo=quote,
                    source_sha256="f" * 64, transcription_match=True)


def run(text, number=1, **over):
    row = make_row(text, number, **over)
    verifier = Recorder()
    return row, extract_propositions(row, verifier), verifier


def accepted(records):
    return [r for r in records if r["decision"] == "accept"]


def squash(value):
    return " ".join(value.split())


class AcceptTests(unittest.TestCase):
    def test_real_verse_six_accepts_only_the_middle_sentence(self):
        row, records, verifier = run(V6, 6, reference="10.129.6", verse="6",
                                     id="rigveda_griffith_rayudu:13155-13155", line_start=13155, line_end=13155)
        self.assertEqual(len(records), 1)
        rec = records[0]
        sentence = "The Gods are later than this world's production."
        self.assertEqual(rec["decision"], "accept")
        self.assertEqual(rec["quote"], sentence)
        self.assertEqual(row["text"][rec["start"]:rec["end"]], sentence)
        self.assertEqual((rec["subject"], rec["object"]), ("this world's production", "The Gods"))
        self.assertEqual((rec["polarity"], rec["modality"]), ("positive", "asserted"))
        self.assertEqual(rec["passage_id"], "rigveda_griffith_rayudu:13155-13155")
        self.assertEqual(rec["reference"], "10.129.6")
        self.assertEqual(rec["attribution"], "Ralph T. H. Griffith")
        self.assertEqual(rec["edition"], row["edition"])
        self.assertEqual(rec["source_id"], "rigveda_griffith_rayudu")
        self.assertEqual(verifier.calls, [(row["id"], sentence)])
        self.assertEqual(rec["checks"]["echo"], sentence)

    def test_schema_and_defaults(self):
        _, records, _ = run("1. The sacrifice was later than the hymn.")
        rec = records[0]
        self.assertEqual(set(rec), FIELDS)
        self.assertEqual(rec["version"], 1)
        self.assertEqual(rec["rule_id"], "later-than")
        self.assertEqual(rec["rule_version"], 1)
        self.assertEqual(rec["relation"], "PRECEDES")
        self.assertEqual(rec["review_status"], "unreviewed")
        self.assertEqual(rec["reviews"], [])
        self.assertRegex(rec["id"], r"^[0-9a-f]{16,}$")
        self.assertIsInstance(rec["reason"], str)
        self.assertTrue(rec["reason"].strip())

    def test_verb_forms_and_verse_numbers(self):
        cases = {
            "7. Mortals are later than the Gods.": ("the Gods", "Mortals"),
            "8. The hymn was later than the rite.": ("the rite", "The hymn"),
            "9. The seers were later than the sages.": ("the sages", "The seers"),
            "10. The Gods are later than this world's production": ("this world's production", "The Gods"),
        }
        for text, (subject, obj) in cases.items():
            with self.subTest(text=text):
                row, records, _ = run(text)
                recs = accepted(records)
                self.assertEqual(len(recs), 1)
                self.assertEqual((recs[0]["subject"], recs[0]["object"]), (subject, obj))
                self.assertFalse(recs[0]["quote"][0].isdigit())
                self.assertNotIn(". ", recs[0]["quote"][:3])
                self.assertEqual(row["text"][recs[0]["start"]:recs[0]["end"]], recs[0]["quote"])

    def test_possessives(self):
        text = "3. The poet's hymn was later than the priest's rite."
        row, records, _ = run(text)
        self.assertEqual([(r["subject"], r["object"]) for r in accepted(records)],
                         [("the priest's rite", "The poet's hymn")])

    def test_unicode_offsets_are_code_points(self):
        text = "4. Agní is praised. The Ādityas are later than Ṛta's ordinance."
        row, records, _ = run(text)
        rec = accepted(records)[0]
        self.assertEqual((rec["subject"], rec["object"]), ("Ṛta's ordinance", "The Ādityas"))
        self.assertEqual(rec["start"], text.index("The Ādityas"))
        self.assertEqual(row["text"][rec["start"]:rec["end"]], "The Ādityas are later than Ṛta's ordinance.")

    def test_internal_whitespace(self):
        text = "5. The  Gods\nare   later\nthan  this world's   production."
        row, records, _ = run(text)
        rec = accepted(records)[0]
        self.assertEqual(row["text"][rec["start"]:rec["end"]], rec["quote"])
        self.assertEqual(squash(rec["subject"]), "this world's production")
        self.assertEqual(squash(rec["object"]), "The Gods")
        self.assertIn("\n", rec["quote"])

    def test_duplicate_spans_and_repeated_references(self):
        sentence = "The dawn is later than the night."
        text = f"2. {sentence} {sentence}"
        row, records, _ = run(text)
        recs = accepted(records)
        self.assertEqual(len(recs), 2)
        self.assertEqual([r["quote"] for r in recs], [sentence, sentence])
        self.assertLess(recs[0]["start"], recs[1]["start"])
        self.assertLessEqual(recs[0]["end"], recs[1]["start"])
        self.assertEqual(len({r["id"] for r in recs}), 2)
        # The same printed reference on two passages gives separate records.
        a = run(f"2. {sentence}", 1, reference="9.9.9")[1][0]
        b = run(f"2. {sentence}", 2, reference="9.9.9")[1][0]
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(a["reference"], b["reference"])

    def test_records_in_span_order(self):
        text = "1. Fire is later than the sun. Who knows? Wind is later than fire. Perhaps rain is later than wind."
        _, records, _ = run(text)
        starts = [r["start"] for r in records]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual([r["subject"] for r in accepted(records)], ["the sun", "fire"])

    def test_stable_ids(self):
        text = "1. The sacrifice was later than the hymn."
        first = run(text)[1]
        second = run(text)[1]
        self.assertEqual([r["id"] for r in first], [r["id"] for r in second])
        self.assertEqual(first, second)
        # Unrelated metadata does not change identity.
        changed = run(text, word_count=99, chunk_index=7)[1]
        self.assertEqual(first[0]["id"], changed[0]["id"])

    def test_identity_changes(self):
        base = run("1. The sacrifice was later than the hymn.")[1][0]
        variants = {
            "passage": run("1. The sacrifice was later than the hymn.", 2)[1][0],
            "offset": run("1.  The sacrifice was later than the hymn.")[1][0],
            "prefix": run("1. Hear. The sacrifice was later than the hymn.")[1][0],
            "quote": run("1. The sacrifice was later than the chant.")[1][0],
            "subject": run("1. The rite was later than the hymn.")[1][0],
            "edition": run("1. The sacrifice was later than the hymn.", edition="Another edition")[1][0],
        }
        for name, rec in variants.items():
            with self.subTest(name=name):
                self.assertNotEqual(rec["id"], base["id"])

    def test_exact_checks_and_no_mutation(self):
        row = make_row("1. Fire is later than the sun. Fire is not later than the sun.")
        before = copy.deepcopy(row)
        verifier = Recorder()
        records = extract_propositions(row, verifier)
        self.assertEqual(row, before)
        self.assertEqual(len(records), 2)
        self.assertEqual(len(verifier.calls), 2)
        for rec in records:
            self.assertIn((row["id"], rec["quote"]), verifier.calls)
            self.assertEqual(rec["checks"], dict(quote_start=row["line_start"], quote_end=row["line_end"],
                             echo=rec["quote"], source_sha256="f" * 64, transcription_match=True))

    def test_verifier_errors_propagate(self):
        row = make_row("1. The sacrifice was later than the hymn.")
        with self.assertRaisesRegex(ValueError, "Unverified quotation"):
            extract_propositions(row, Recorder(ValueError("Unverified quotation for x")))
        with self.assertRaises(KeyError):
            extract_propositions(row, Recorder(KeyError("source")))
        negated = make_row("1. The sacrifice was not later than the hymn.")
        with self.assertRaisesRegex(ValueError, "Unverified"):
            extract_propositions(negated, Recorder(ValueError("Unverified quotation")))


class RejectAndDeferTests(unittest.TestCase):
    def assert_not_accepted(self, text, **over):
        row, records, _ = run(text, **over)
        self.assertEqual(accepted(records), [], text)
        for rec in records:
            self.assertIsNone(rec["subject"])
            self.assertIsNone(rec["object"])
            self.assertEqual(row["text"][rec["start"]:rec["end"]], rec["quote"])
            self.assertIn(rec["decision"], ("reject", "defer"))
            self.assertTrue(rec["reason"].strip())
            self.assertEqual(rec["review_status"], "unreviewed")
        return records

    def test_blank_and_unrelated(self):
        for text in ("", "   \n ", "1. Praise Agni, the priest of the sacrifice.", "2. The later hymn is than."):
            with self.subTest(text=text):
                self.assertEqual(run(text)[1], [])

    def test_negation_is_rejected(self):
        for text in ("1. The Gods are not later than the sacrifice.", "2. Fire was never later than the dawn."):
            with self.subTest(text=text):
                records = self.assert_not_accepted(text)
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["decision"], "reject")
                self.assertEqual(records[0]["polarity"], "negative")

    def test_questions(self):
        for text in ("1. Are the Gods later than the waters?", "2. Is the sun later than the moon?"):
            with self.subTest(text=text):
                for rec in self.assert_not_accepted(text):
                    self.assertEqual(rec["modality"], "questioned")

    def test_perhaps_and_whether(self):
        for text in ("1. Perhaps the rite is later than the hymn.",
                     "2. Whether the Gods are later than the waters, none can say."):
            with self.subTest(text=text):
                records = self.assert_not_accepted(text)
                self.assertEqual(len(records), 1)
                self.assertEqual((records[0]["decision"], records[0]["modality"]), ("defer", "uncertain"))

    def test_real_verse_seven_defers_without_comparator(self):
        row, records, _ = run(V7, 7, reference="10.129.7", verse="7")
        self.assertEqual(len(records), 1)
        rec = records[0]
        self.assertEqual((rec["decision"], rec["modality"]), ("defer", "uncertain"))
        self.assertIsNone(rec["subject"])
        self.assertIsNone(rec["object"])
        self.assertEqual(row["text"][rec["start"]:rec["end"]], rec["quote"])
        self.assertIn("perhaps he knows not", rec["quote"])
        self.assertFalse(rec["quote"][0].isdigit())

    def test_reported_or_quoted_opposing_speech(self):
        for text in ('1. The sceptic says, "The rites are later than the hymns."',
                     "2. Some priests declare that the Gods are later than the world, but the sage denies it.",
                     "3. “The moon is later than the sun,” said the rival."):
            with self.subTest(text=text):
                for rec in self.assert_not_accepted(text):
                    self.assertEqual(rec["modality"], "reported")

    def test_ambiguous_syntax(self):
        for text in ("1. The Gods and the sages are later than the world and the rite.",
                     "2. That which is later than the Gods is later than the world."):
            with self.subTest(text=text):
                for rec in self.assert_not_accepted(text):
                    self.assertEqual(rec["decision"], "defer")
                    self.assertEqual((rec["modality"], rec["polarity"]), ("asserted", "unknown"))

    def test_mixed_content_defers(self):
        text = "Note. The commentator holds that the Gods are later than the world. Fire is later than the sun."
        row = make_row(text, content_type="commentary", quality_flags=["mixed_or_secondary_content"])
        records = extract_propositions(row, Recorder())
        self.assertEqual(accepted(records), [])
        self.assertTrue(records)
        for rec in records:
            self.assertEqual(rec["decision"], "defer")
            self.assertIsNone(rec["subject"])

    def test_ocr_and_duplicate_reference_defer(self):
        flags = {"ocr_needs_scan_verification": dict(quality="ocr_unverified", partition="chunks_ocr.jsonl"),
                 "duplicate_reference": {}}
        for flag, extra in flags.items():
            with self.subTest(flag=flag):
                row = make_row("1. The sacrifice was later than the hymn.", quality_flags=[flag], **extra)
                records = extract_propositions(row, Recorder())
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["decision"], "defer")
                self.assertIsNone(records[0]["subject"])
                self.assertIsNone(records[0]["object"])
                self.assertIn(flag.split("_")[0], records[0]["reason"].lower())

    def test_unrelated_editions_are_skipped(self):
        text = "1. The sacrifice was later than the hymn."
        for over in (dict(source_id="yoga_sutras_other", work="Yoga Sutras", translator="Another Translator",
                          edition="Unrelated edition"),
                     dict(source_id="bhagavad_gita_other", work="Bhagavad Gita")):
            with self.subTest(work=over["work"]):
                self.assertEqual(run(text, **over)[1], [])

    def test_mixed_sentences_keep_each_decision(self):
        text = "1. Fire is later than the sun. Fire is not later than ice. Is ice later than fire? Wind is later than ice."
        _, records, _ = run(text)
        self.assertEqual(len(records), 4)
        self.assertEqual([r["decision"] for r in records][:2], ["accept", "reject"])
        self.assertEqual(records[3]["decision"], "accept")
        self.assertEqual(records[2]["modality"], "questioned")
        self.assertNotEqual(records[2]["decision"], "accept")


if __name__ == "__main__":
    unittest.main()
