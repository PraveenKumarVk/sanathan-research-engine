"""Unit tests for apply_reviews using hand-built proposition records."""
import copy
import unittest

from research_engine.proposition_reviews import apply_reviews

QUESTION = "Does the Rigveda express uncertainty about creation?"


def record(n=1, decision="accept", **over):
    quote = f"Fire {n} is later than the sun."
    base = dict(version=1, id=f"{n:02d}" * 8, rule_id="later-than", rule_version=1, passage_id=f"src:{n}-{n}",
                reference=f"1.{n}.1", source_id="src", edition="Edition", attribution="A Translator",
                quote=quote, start=3, end=3 + len(quote), checks=dict(quote_start=n, quote_end=n),
                subject="the sun" if decision == "accept" else None, relation="PRECEDES",
                object=f"Fire {n}" if decision == "accept" else None,
                polarity="positive" if decision == "accept" else "negative",
                modality="asserted", decision=decision, reason="Matched the pattern.",
                review_status="unreviewed", reviews=[])
    base.update(over)
    return base


def entry(prop, decision="confirm", reviewer="Reviewer A", **over):
    base = dict(kind="proposition", question=QUESTION, proposition_id=prop["id"],
                passage_id=prop["passage_id"], quote=prop["quote"], decision=decision,
                reviewer=reviewer, version="r1", note="Checked against the printed edition.")
    base.update(over)
    return base


class ApplyReviewTests(unittest.TestCase):
    def test_no_entries_returns_equal_copies(self):
        props = [record(1), record(2, "reject")]
        result = apply_reviews([], QUESTION, props)
        self.assertEqual(result, props)
        self.assertIsNot(result, props)
        self.assertTrue(all(a is not b for a, b in zip(result, props)))

    def test_confirm_and_reject(self):
        props = [record(1), record(2)]
        result = apply_reviews([entry(props[0]), entry(props[1], "reject")], QUESTION, props)
        self.assertEqual([r["review_status"] for r in result], ["confirmed", "rejected"])
        for rec, decision in zip(result, ("confirm", "reject")):
            self.assertEqual(len(rec["reviews"]), 1)
            review = rec["reviews"][0]
            self.assertEqual((review["reviewer"], review["decision"], review["note"], review["version"]),
                             ("Reviewer A", decision, "Checked against the printed edition.", "r1"))
            self.assertEqual(rec["decision"], "accept")

    def test_other_fields_unchanged(self):
        props = [record(1)]
        result = apply_reviews([entry(props[0])], QUESTION, props)[0]
        for key in props[0]:
            if key not in ("review_status", "reviews"):
                self.assertEqual(result[key], props[0][key], key)

    def test_unreviewed_records_stay_unreviewed(self):
        props = [record(1), record(2), record(3, "defer")]
        result = apply_reviews([entry(props[1])], QUESTION, props)
        self.assertEqual(result[0], props[0])
        self.assertEqual(result[2], props[2])
        self.assertEqual(result[1]["review_status"], "confirmed")

    def test_unrelated_question_and_other_kinds_are_ignored(self):
        props = [record(1)]
        stray = [entry(props[0], question="A different question?"),
                 entry(props[0], question="A different question?", quote="not the quote", decision="maybe"),
                 ]
        self.assertEqual(apply_reviews(stray, QUESTION, props), props)

    def test_kind_must_be_proposition(self):
        props = [record(1)]
        for bad in (dict(entry(props[0]), kind="hypothesis"),
                    {k: v for k, v in entry(props[0]).items() if k != "kind"}, "not a dict"):
            with self.assertRaises(ValueError):
                apply_reviews([bad], QUESTION, props)

    def test_exact_matching_only(self):
        props = [record(1, id="ab" * 8)]
        for key, value in (("quote", props[0]["quote"] + " "), ("quote", props[0]["quote"].lower()),
                           ("quote", props[0]["quote"][:-1]), ("quote", "fake"),
                           ("proposition_id", props[0]["id"].upper()), ("proposition_id", "ff" * 8),
                           ("passage_id", "src:99-99"), ("passage_id", props[0]["passage_id"] + " ")):
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    apply_reviews([entry(props[0], **{key: value})], QUESTION, props)

    def test_id_must_belong_to_the_passage_and_quote(self):
        props = [record(1), record(2)]
        with self.assertRaises(ValueError):
            apply_reviews([entry(props[0], passage_id=props[1]["passage_id"])], QUESTION, props)
        with self.assertRaises(ValueError):
            apply_reviews([entry(props[0], quote=props[1]["quote"])], QUESTION, props)

    def test_malformed_fields(self):
        props = [record(1)]
        good = entry(props[0])
        required = ("proposition_id", "passage_id", "quote", "decision", "reviewer", "version", "note")
        for key in required:
            for bad in (None, "", "  ", 5, ["x"]):
                with self.subTest(key=key, bad=bad):
                    with self.assertRaises(ValueError):
                        apply_reviews([dict(good, **{key: bad})], QUESTION, props)
            with self.subTest(key=key, missing=True):
                with self.assertRaises(ValueError):
                    apply_reviews([{k: v for k, v in good.items() if k != key}], QUESTION, props)

    def test_unknown_decision(self):
        props = [record(1)]
        for decision in ("approve", "CONFIRM", "defer", "accept"):
            with self.subTest(decision=decision):
                with self.assertRaises(ValueError):
                    apply_reviews([entry(props[0], decision=decision)], QUESTION, props)

    def test_ineligible_records(self):
        for decision in ("reject", "defer"):
            with self.subTest(decision=decision):
                props = [record(1, decision)]
                with self.assertRaises(ValueError):
                    apply_reviews([entry(props[0])], QUESTION, props)

    def test_conflicting_reviewers_are_disputed(self):
        props = [record(1)]
        a, b = entry(props[0], "confirm", "Reviewer A"), entry(props[0], "reject", "Reviewer B")
        forward = apply_reviews([a, b], QUESTION, props)[0]
        backward = apply_reviews([b, a], QUESTION, props)[0]
        self.assertEqual(forward["review_status"], "disputed")
        self.assertEqual(backward["review_status"], "disputed")
        self.assertEqual([r["reviewer"] for r in forward["reviews"]], ["Reviewer A", "Reviewer B"])
        self.assertEqual([r["reviewer"] for r in backward["reviews"]], ["Reviewer B", "Reviewer A"])

    def test_agreeing_reviewers_keep_both_reviews(self):
        props = [record(1)]
        result = apply_reviews([entry(props[0], reviewer="Reviewer A"),
                                entry(props[0], reviewer="Reviewer B")], QUESTION, props)[0]
        self.assertEqual(result["review_status"], "confirmed")
        self.assertEqual(len(result["reviews"]), 2)
        both_reject = apply_reviews([entry(props[0], "reject", "Reviewer A"),
                                     entry(props[0], "reject", "Reviewer B")], QUESTION, props)[0]
        self.assertEqual(both_reject["review_status"], "rejected")

    def test_order_is_preserved(self):
        props = [record(3), record(1, "defer"), record(2)]
        entries = [entry(props[2], reviewer="Reviewer Z"), entry(props[0], reviewer="Reviewer Y"),
                   entry(props[2], "reject", reviewer="Reviewer X")]
        result = apply_reviews(entries, QUESTION, props)
        self.assertEqual([r["id"] for r in result], [p["id"] for p in props])
        self.assertEqual([r["reviewer"] for r in result[2]["reviews"]], ["Reviewer Z", "Reviewer X"])
        self.assertEqual(result[0]["review_status"], "confirmed")

    def test_inputs_are_not_mutated(self):
        props = [record(1), record(2)]
        entries = [entry(props[0]), entry(props[0], "reject", "Reviewer B"), entry(props[1])]
        props_before, entries_before = copy.deepcopy(props), copy.deepcopy(entries)
        result = apply_reviews(entries, QUESTION, props)
        self.assertEqual(props, props_before)
        self.assertEqual(entries, entries_before)
        result[0]["reviews"].append("x")
        result[0]["checks"]["quote_start"] = -1
        self.assertEqual(props, props_before)
        again = apply_reviews(entries, QUESTION, props)
        self.assertEqual(again[1], apply_reviews(entries, QUESTION, props)[1])

    def test_review_of_unknown_proposition_fails_even_with_other_matches(self):
        props = [record(1)]
        with self.assertRaises(ValueError):
            apply_reviews([entry(props[0]), entry(record(2))], QUESTION, props)


if __name__ == "__main__":
    unittest.main()
