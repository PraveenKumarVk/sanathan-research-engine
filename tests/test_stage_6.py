"""T6: fieldwork.extract_all / extract_passage / predecessor_ids with literal rows and a literal verifier."""
import copy
import random
import re

import pytest

from research_engine import fieldwork, speech

LEGACY_KEYS = {
    "version", "rule_id", "rule_version", "passage_id", "reference", "source_id", "edition", "attribution",
    "quote", "start", "end", "subject", "relation", "object", "polarity", "modality", "decision", "reason",
    "id", "checks", "reviews", "review_status", "analysis", "speaker",
}
LINK_KEYS = {"previous_id", "subject", "kind", "across"}


class Verifier:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def check(self, row, quote):
        self.calls.append((row["id"], quote))
        if self.error:
            raise self.error
        if quote not in row["text"]:
            raise ValueError("Unverified quotation")
        return dict(quote_start=1, quote_end=1, transcription_match=True)


def row(pid, text, start=1, end=None, **changes):
    item = dict(id=pid, source_id="src", work="Work", collection="Mini", translator="Some Translator",
                edition="Some Edition", language="en", quality="digital_transcription",
                content_type="translation", reference=pid, reference_granularity="verse", text=text,
                line_start=start, line_end=start if end is None else end, partition="chunks_text.jsonl",
                quality_flags=[])
    item.update(changes)
    return item


def one(text, **changes):
    return fieldwork.extract(row("src:1-1", text, **changes), Verifier())


def world(*items):
    return {item["id"]: item for item in items}


def facts(records):
    return [(r["quote"], r["decision"], r["subject"], r["object"], r["modality"]) for r in records]


def test_single_row_shared_subject_link_and_unlinked_records_stay_legacy_shaped():
    first, second = one("Fire causes smoke. Smoke causes haze.")
    assert set(first) == LEGACY_KEYS and "link" not in first
    assert set(second) == LEGACY_KEYS | {"link"}
    assert second["link"] == dict(previous_id=first["id"], subject="Smoke", kind="shared", across=False)
    assert (second["decision"], second["subject"], second["object"]) == ("accept", "Smoke", "haze")
    assert second["quote"] == "Smoke causes haze." and (second["start"], second["end"]) == (19, 37)


def test_shared_chain_links_each_adjacent_pair_only():
    a, b, c = one("Fire causes smoke. Smoke causes haze. Haze causes rain.")
    assert "link" not in a
    assert b["link"]["previous_id"] == a["id"] and c["link"]["previous_id"] == b["id"]
    assert c["link"]["subject"] == "Haze" and c["link"]["kind"] == "shared"
    assert len({a["id"], b["id"], c["id"]}) == 3


def test_pronoun_is_resolved_to_previous_object_and_original_analysis_is_retained():
    first, second = one("Fire causes smoke. It causes haze.")
    assert (second["decision"], second["polarity"], second["modality"]) == ("accept", "positive", "asserted")
    assert (second["subject"], second["relation"], second["object"]) == ("smoke", "CAUSES", "haze")
    assert second["analysis"]["left"] == "It" and second["analysis"]["right"] == "haze"
    assert second["quote"] == "It causes haze." and (second["start"], second["end"]) == (19, 34)
    assert second["link"] == dict(previous_id=first["id"], subject="smoke", kind="pronoun", across=False)
    assert set(second) == LEGACY_KEYS | {"link"} and second["reason"].strip()
    assert re.fullmatch(r"[0-9a-f]{64}", second["id"]) and second["id"] != first["id"]


def test_pronoun_verifies_only_the_current_quote_for_the_current_record():
    verifier = Verifier()
    fieldwork.extract(row("src:1-1", "Fire causes smoke. It causes haze."), verifier)
    assert ("src:1-1", "It causes haze.") in verifier.calls
    assert {call[1] for call in verifier.calls} <= {"Fire causes smoke.", "It causes haze."}


def test_contextual_id_depends_on_both_evidence_ids_and_resolved_triple():
    a = one("Fire causes smoke. It causes haze.")
    b = one("Wind causes smoke. It causes haze.")
    c = one("Fire causes smoke. It causes mist.")
    assert a[1]["id"] != b[1]["id"] and a[1]["id"] != c[1]["id"]
    assert a[1]["start"] == b[1]["start"] and a[1]["quote"] == b[1]["quote"]
    assert one("Fire causes smoke. It causes haze.") == a
    alone = one("It causes haze.")
    assert alone[0]["decision"] == "defer" and alone[0]["id"] != a[1]["id"]


def test_adjacent_it_chain_resolves_step_by_step():
    first, second, third = one("Fire causes smoke. It causes haze. It causes rain.")
    assert (second["subject"], second["object"]) == ("smoke", "haze")
    assert (third["decision"], third["subject"], third["object"]) == ("accept", "haze", "rain")
    assert third["link"]["previous_id"] == second["id"] and third["link"]["kind"] == "pronoun"


@pytest.mark.parametrize("text", [
    "It causes smoke.",
    "Fire does not cause smoke. It causes haze.",
    "Fire causes smoke. Rain falls. It causes haze.",
    "Fire causes smoke. It is hot. It causes haze.",
    'Fire causes smoke. Arjuna said, "Rain causes floods." It causes haze.',
    "Fire possibly causes smoke. It causes haze.",
    "Does fire cause smoke? It causes haze.",
    "(Fire causes smoke.) It causes haze.",
    "Fire causes smoke. It causes smoke.",
    "Fire causes smoke. It causes.",
    "Fire causes smoke. It is caused by haze.",
    "Fire causes smoke. It causes haze and smoke causes ash.",
    "Fire causes smoke. It possibly causes haze.",
    "Fire causes smoke. It causes haze?",
    "Fire causes smoke. This causes haze.",
    "Fire causes smoke. Its cause is haze.",
    "Fire causes smoke and haze causes ash. It causes rain.",
])
def test_unresolved_or_unsafe_pronouns_stay_deferred_with_null_arguments(text):
    for record in one(text):
        if record["analysis"]["left"].casefold() in ("it", "this", "its"):
            assert record["decision"] == "defer" and record["subject"] is None and record["object"] is None


def test_pronoun_never_becomes_a_literal_entity():
    for text in ("It causes smoke.", "Fire causes smoke. It causes haze.", "It causes It."):
        for record in one(text):
            assert record["subject"] not in ("It", "it") and record["object"] not in ("It", "it")


def test_lowercase_it_is_resolved_too():
    [_, second] = one("Fire causes smoke. it causes haze.")
    assert second["subject"] == "smoke" and second["link"]["kind"] == "pronoun"


def test_unlinked_sentences_after_reset_have_no_link_key():
    records = one("Fire causes smoke. Rain falls. Smoke causes haze.")
    assert [("link" in r) for r in records] == [False, False]


@pytest.mark.parametrize("text", [
    'Fire causes smoke. "Smoke causes haze."', "Fire causes smoke. Smoke possibly causes haze.",
    "Fire causes smoke. Smoke causes haze?", "Fire causes smoke. (Smoke causes haze.)",
    "Fire causes smoke. Smoke does not cause haze.", 'Arjuna said, "Fire causes smoke." Smoke causes haze.',
    "Fire causes smoke. According to Manu smoke causes haze.", "Fire causes smoke. Dust causes haze.",
    "Fire possibly causes smoke. Smoke causes haze.", "Fire does not cause smoke. Smoke causes haze.",
])
def test_shared_link_requires_accepted_asserted_unspoken_nonnegative_pair(text):
    records = one(text)
    assert all("link" not in r for r in records)


def test_speaker_on_current_blocks_link():
    records = one('Fire causes smoke. Arjuna said, "Smoke causes haze."')
    assert all("link" not in r for r in records)


def test_linked_quoted_continuation_strips_closing_quote_in_analysis_only():
    text = 'Arjuna said, "Fire causes smoke. Smoke causes haze."'
    first, second = one(text)
    assert second["quote"] == 'Smoke causes haze."' and second["analysis"]["right"] == "haze"
    assert second["analysis"]["left"] == "Smoke" and second["analysis"]["simple"] is True
    assert (second["decision"], second["modality"], second["speaker"]) == ("defer", "reported", "Arjuna")
    assert second["subject"] is None and second["object"] is None
    assert "link" not in second
    [context_a, context_b] = speech.contexts(text)
    assert context_b["body"] == 'Smoke causes haze."' and context_a["body"].endswith('smoke.')


def test_scope_punctuation_is_stripped_for_analysis_only():
    records = one("(Ash falls. Rain causes floods.) Wind causes dust.")
    assert records[0]["quote"] == "Rain causes floods.)"
    assert records[0]["analysis"]["right"] == "floods" and records[0]["analysis"]["simple"] is True
    assert records[0]["decision"] == "defer"
    assert records[1]["quote"] == "Wind causes dust." and records[1]["decision"] == "accept"


def test_multiple_cue_sentences_defer_and_never_link():
    records = one("Fire causes smoke. Smoke causes haze and haze causes rain. Fire causes smoke, which precedes ash.")
    assert [r["decision"] for r in records] == ["accept", "defer", "defer"]
    assert records[1]["subject"] is None and "link" not in records[1]
    assert records[2]["analysis"]["simple"] is False


def test_repeated_sentences_and_denials_are_retained_distinctly():
    records = one("Fire causes smoke. Fire causes smoke. Fire does not cause smoke.")
    assert [(r["start"], r["decision"]) for r in records] == [(0, "accept"), (19, "accept"), (38, "reject")]
    assert len({r["id"] for r in records}) == 3
    keys = [(r["passage_id"], r["start"], r["end"], r["relation"], r["analysis"]["reverse"]) for r in records]
    assert len(set(keys)) == 3


def test_record_invariants_no_duplicate_emissions():
    texts = ["Fire causes smoke. Smoke causes haze. It causes rain. Rain does not cause fire.",
             "Smoke is produced by fire. Ash is later than smoke. It is hot. Ash causes dust."]
    for text in texts:
        records = one(text)
        keys = [(r["passage_id"], r["start"], r["end"], r["relation"], r["analysis"]["reverse"]) for r in records]
        assert len(set(keys)) == len(keys) and len({r["id"] for r in records}) == len(records)
        assert [r["start"] for r in records] == sorted(r["start"] for r in records)


def test_extract_without_location_fields_assumes_no_external_predecessor():
    item = row("src:1-1", "Fire causes smoke. It causes haze.")
    for key in ("line_start", "line_end"):
        del item[key]
    first, second = fieldwork.extract(item, Verifier())
    assert second["subject"] == "smoke" and second["link"]["previous_id"] == first["id"]
    item["text"] = "It causes haze."
    [only] = fieldwork.extract(item, Verifier())
    assert only["decision"] == "defer" and only["subject"] is None


def test_legacy_validation_still_applies():
    for bad in (None, [], {}, {"id": "x"}):
        with pytest.raises(ValueError):
            fieldwork.extract(bad, Verifier())


# ----------------------------------------------------------------------- extract_all and predecessors

def test_predecessor_ids_require_same_provenance_and_exact_contiguity():
    passages = world(
        row("a:1-1", "x", 1), row("a:2-3", "x", 2, 3), row("a:4-4", "x", 4),
        row("a:6-6", "x", 6),                                    # gap: skipped row in between
        row("b:7-7", "x", 7, source_id="other"),                 # different source
        row("a:8-8", "x", 8, edition="Other Edition"),
        row("a:9-9", "x", 9), row("a:10-10", "x", 10),
        row("a:11-11", "x", 11, translator="Other"), row("a:12-12", "x", 12, work="Other Work"),
    )
    assert fieldwork.predecessor_ids(passages) == {
        "a:1-1": None, "a:2-3": "a:1-1", "a:4-4": "a:2-3", "a:6-6": None, "b:7-7": None, "a:8-8": None,
        "a:9-9": None, "a:10-10": "a:9-9", "a:11-11": None, "a:12-12": None}


def test_predecessor_numeric_sort_and_input_order_independence():
    items = [row(f"s:{n}-{n}", "x", n) for n in (9, 10, 11, 100)]
    expected = {"s:9-9": None, "s:10-10": "s:9-9", "s:11-11": "s:10-10", "s:100-100": None}
    for _ in range(5):
        random.shuffle(items)
        assert fieldwork.predecessor_ids(world(*items)) == expected


def test_overlapping_and_duplicate_ranges_are_ambiguous_boundaries():
    passages = world(row("o:1-2", "x", 1, 2), row("o:2-3", "x", 2, 3))
    assert fieldwork.predecessor_ids(passages) == {"o:1-2": None, "o:2-3": None}
    twin = world(row("d:1", "x", 1), row("d:1b", "x", 1))
    assert fieldwork.predecessor_ids(twin) == {"d:1": None, "d:1b": None}
    after_twin = world(row("d:1", "x", 1), row("d:1b", "x", 1), row("d:2", "x", 2))
    assert fieldwork.predecessor_ids(after_twin)["d:2"] is None


def test_predecessor_ids_empty_and_not_mutating():
    assert fieldwork.predecessor_ids({}) == {}
    passages = world(row("a:1-1", "x", 1), row("a:2-2", "x", 2))
    before = copy.deepcopy(passages)
    fieldwork.predecessor_ids(passages)
    assert passages == before


def test_extract_all_empty_gives_empty_list_and_rejects_non_dict():
    assert fieldwork.extract_all({}, Verifier()) == []
    for bad in (None, [], "x"):
        with pytest.raises(ValueError):
            fieldwork.extract_all(bad, Verifier())


def test_cross_passage_shared_and_pronoun_links_use_across_flag():
    passages = world(row("a:1-1", "Fire causes smoke.", 1), row("a:2-2", "Smoke causes haze. It causes rain.", 2),
                     row("a:3-3", "It causes ash.", 3))
    records = fieldwork.extract_all(passages, Verifier())
    by_quote = {r["quote"]: r for r in records}
    shared = by_quote["Smoke causes haze."]
    assert shared["link"] == dict(previous_id=by_quote["Fire causes smoke."]["id"], subject="Smoke",
                                  kind="shared", across=True)
    inner = by_quote["It causes rain."]
    assert inner["link"]["across"] is False and inner["subject"] == "haze"
    across = by_quote["It causes ash."]
    assert across["link"] == dict(previous_id=inner["id"], subject="rain", kind="pronoun", across=True)
    assert (across["subject"], across["object"], across["passage_id"]) == ("rain", "ash", "a:3-3")


def test_output_is_sorted_by_passage_id_then_offset_whatever_the_input_order():
    items = [row("a:1-1", "Fire causes smoke. Smoke causes haze.", 1), row("a:2-2", "Rain causes floods.", 2),
             row("a:3-3", "Ash causes dust.", 3)]
    expected = fieldwork.extract_all(world(*items), Verifier())
    assert [(r["passage_id"], r["start"]) for r in expected] == [("a:1-1", 0), ("a:1-1", 19), ("a:2-2", 0),
                                                                  ("a:3-3", 0)]
    for _ in range(4):
        random.shuffle(items)
        assert fieldwork.extract_all(world(*items), Verifier()) == expected


@pytest.mark.parametrize("first,second", [
    ("Fire causes smoke. Rain falls.", "It causes haze."),
    ("Fire does not cause smoke.", "It causes haze."),
    ('Arjuna said, "Fire causes smoke."', "It causes haze."),
    ("Fire causes smoke.", "Rain falls. It causes haze."),
    ("Fire causes smoke.", '"It causes haze."'),
    ("Fire causes smoke.", "Dust causes haze."),
])
def test_boundary_context_must_be_last_accepted_then_first_matching(first, second):
    passages = world(row("a:1-1", first, 1), row("a:2-2", second, 2))
    records = fieldwork.extract_all(passages, Verifier())
    assert all("link" not in r for r in records)
    for record in records:
        if record["quote"].startswith("It"):
            assert record["decision"] == "defer" and record["subject"] is None


@pytest.mark.parametrize("change", [dict(source_id="other"), dict(edition="Other"), dict(translator="Other"),
                                    dict(work="Other")])
def test_no_link_across_different_provenance(change):
    passages = world(row("a:1-1", "Fire causes smoke.", 1), row("a:2-2", "Smoke causes haze.", 2, **change))
    assert all("link" not in r for r in fieldwork.extract_all(passages, Verifier()))


def test_no_link_through_gaps_overlaps_or_duplicates():
    for second_start, second_end in ((3, 3), (1, 2), (1, 1)):
        passages = world(row("a:1-1", "Fire causes smoke.", 1), row("a:2-2", "It causes haze.", second_start, second_end))
        records = fieldwork.extract_all(passages, Verifier())
        assert all("link" not in r for r in records)
        assert records[-1]["decision"] == "defer" and records[-1]["subject"] is None


def test_extract_all_matches_chained_extract_passage_and_tail_semantics():
    passages = world(row("a:1-1", "Fire causes smoke.", 1), row("a:2-2", "It causes haze. Rain falls.", 2),
                     row("a:3-3", "Haze causes rain.", 3), row("a:5-5", "It causes ash.", 5))
    expected = fieldwork.extract_all(passages, Verifier())
    pred = fieldwork.predecessor_ids(passages)
    tails, records = {}, []
    for pid in sorted(passages, key=lambda p: passages[p]["line_start"]):
        previous = tails.get(pred[pid])
        got, tail = fieldwork.extract_passage(passages[pid], Verifier(), previous)
        assert tail is None or tail in got
        tails[pid] = tail
        records.extend(got)
    assert sorted(records, key=lambda r: (r["passage_id"], r["start"])) == expected
    assert tails["a:1-1"] is not None and tails["a:2-2"] is None
    assert tails["a:3-3"]["quote"] == "Haze causes rain."


def test_extract_passage_tail_is_final_accepted_sentence_record():
    records, tail = fieldwork.extract_passage(row("a:1-1", "Fire causes smoke. Smoke causes haze."), Verifier())
    assert tail == records[-1] and tail["decision"] == "accept"
    for text in ("Fire causes smoke. Rain falls.", "Fire does not cause smoke.", "Rain falls.", "",
                 "Fire causes smoke. Smoke possibly causes haze."):
        got, tail = fieldwork.extract_passage(row("a:1-1", text), Verifier())
        assert tail is None


def test_extract_passage_previous_enables_across_links_and_none_does_not():
    _, tail = fieldwork.extract_passage(row("a:1-1", "Fire causes smoke.", 1), Verifier())
    records, new_tail = fieldwork.extract_passage(row("a:2-2", "It causes haze.", 2), Verifier(), tail)
    assert records[0]["subject"] == "smoke" and records[0]["link"]["across"] is True
    assert records[0]["link"]["previous_id"] == tail["id"] and new_tail == records[0]
    records, _ = fieldwork.extract_passage(row("a:2-2", "It causes haze.", 2), Verifier(), None)
    assert records[0]["decision"] == "defer" and "link" not in records[0]
    records, _ = fieldwork.extract_passage(row("a:2-2", "It causes haze.", 2), Verifier())
    assert records[0]["decision"] == "defer"


def test_extract_passage_material_issue_keeps_pronoun_deferred():
    _, tail = fieldwork.extract_passage(row("a:1-1", "Fire causes smoke.", 1), Verifier())
    flagged = row("a:2-2", "It causes haze.", 2, quality_flags=["duplicate_reference"])
    [record], new_tail = fieldwork.extract_passage(flagged, Verifier(), tail)
    assert (record["decision"], record["subject"], record["object"]) == ("defer", None, None)
    assert new_tail is None


def test_previous_and_rows_are_not_mutated():
    _, tail = fieldwork.extract_passage(row("a:1-1", "Fire causes smoke.", 1), Verifier())
    current = row("a:2-2", "It causes haze.", 2)
    before = copy.deepcopy((tail, current))
    records, _ = fieldwork.extract_passage(current, Verifier(), tail)
    assert (tail, current) == before
    records[0]["link"]["subject"] = "changed"
    assert tail["object"] == "smoke"


def test_repeated_passages_with_separate_provenance_stay_distinct():
    passages = world(row("a:1-1", "Fire causes smoke.", 1, reference="1.1"),
                     row("a:2-2", "Fire causes smoke.", 2, reference="1.2"),
                     row("z:1-1", "Fire causes smoke.", 1, source_id="other"))
    records = fieldwork.extract_all(passages, Verifier())
    assert [r["passage_id"] for r in records] == ["a:1-1", "a:2-2", "z:1-1"]
    assert len({r["id"] for r in records}) == 3
    assert [r["reference"] for r in records[:2]] == ["1.1", "1.2"]


def test_legacy_ids_and_fields_are_preserved_for_unlinked_records():
    passages = world(row("a:1-1", "Rain causes floods. Dew falls.", 1), row("a:3-3", "Ash is later than smoke.", 3))
    all_records = fieldwork.extract_all(passages, Verifier())
    for pid in passages:
        legacy = fieldwork.extract(passages[pid], Verifier())
        assert [r for r in all_records if r["passage_id"] == pid] == legacy
    assert all(set(r) == LEGACY_KEYS for r in all_records)


def test_errors_propagate_and_inputs_are_not_mutated():
    passages = world(row("a:1-1", "Fire causes smoke.", 1))
    with pytest.raises(ValueError):
        fieldwork.extract_all(passages, Verifier(ValueError("Unverified quotation")))
    assert fieldwork.extract_all(world(row("a:1-1", "Fire is hot.", 1)), Verifier(ValueError("boom"))) == []
    with pytest.raises(ValueError):
        fieldwork.extract_all({"a:1-1": {"id": "a:1-1"}}, Verifier())
    before = copy.deepcopy(passages)
    first = fieldwork.extract_all(passages, Verifier())
    assert passages == before and fieldwork.extract_all(passages, Verifier()) == first
    first[0]["reviews"].append("x")
    assert fieldwork.extract_all(passages, Verifier())[0]["reviews"] == []


def test_every_extract_all_quote_matches_its_offsets_and_is_verified():
    passages = world(row("a:1-1", "7. Fire causes smoke. It causes haze.\n\nSmoke is produced by fire.", 1))
    verifier = Verifier()
    records = fieldwork.extract_all(passages, verifier)
    for record in records:
        text = passages[record["passage_id"]]["text"]
        assert text[record["start"]:record["end"]] == record["quote"]
    assert {c[1] for c in verifier.calls} == {r["quote"] for r in records}
