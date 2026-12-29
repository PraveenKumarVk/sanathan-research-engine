"""occurrences.collapse: merge duplicate sentences found in overlapping passages by exact source span."""
import copy

import pytest

LINES = [
    "Preface.",                                   # 1
    "   Fire causes smoke.",                      # 2 (indented)
    "Tail.",                                      # 3
    "Dew causes mist. Dew causes mist.",          # 4 (same-line repeat)
    "Rain causes floods.",                        # 5
]
DIGEST = "digest-src"


class FakeVerifier:
    """Fills sources lazily on check(), like the real Verifier; some sources can stay unavailable."""

    def __init__(self, sources, hidden=(), overrides=None):
        self._available = dict(sources)
        self.hidden = set(hidden)
        self.overrides = overrides or {}
        self.sources = {}
        self.calls = []

    def check(self, row, quote):
        self.calls.append((row["id"], quote))
        if row["source_id"] in self._available and row["source_id"] not in self.hidden:
            self.sources[row["source_id"]] = list(self._available[row["source_id"]])
        if row["id"] in self.overrides:
            return dict(self.overrides[row["id"]])
        return dict(quote_start=row["line_start"], quote_end=row["line_end"], source_sha256="digest-" + row["source_id"],
                    transcription_match=True)


def passage(start, end, lines=LINES, source_id="src", **changes):
    text = "\n".join(lines[start - 1:end]).strip()
    row = dict(id="%s:%d-%d" % (source_id, start, end), source_id=source_id, work="Work", edition="Ed",
               translator="Tr", line_start=start, line_end=end, text=text, reference="1.%d" % start,
               partition="chunks_text.jsonl", quality_flags=[])
    row.update(changes)
    return row


def make_record(row, quote, rid, occurrence=0, **changes):
    start = -1
    for _ in range(occurrence + 1):
        start = row["text"].index(quote, start + 1)
    record = dict(
        id=rid, passage_id=row["id"], source_id=row["source_id"], edition=row["edition"], attribution=row["translator"],
        reference=row["reference"], quote=quote, start=start, end=start + len(quote), subject=quote.split()[0],
        relation="CAUSES", object=quote.split()[2].rstrip("."), decision="accept", polarity="positive",
        modality="asserted", reason="The sentence directly affirms the relation.", speaker=None,
        analysis=dict(left=quote.split()[0], predicate="causes", right=quote.split()[2].rstrip("."),
                      relation="CAUSES", reverse=False, negative=False, simple=True),
        checks=dict(quote_start=row["line_start"], quote_end=row["line_end"], source_sha256="digest-" + row["source_id"],
                    transcription_match=True),
        reviews=[], review_status="unreviewed", rule_id="clause-v1", rule_version=1, version=1,
    )
    record.update(changes)
    return record


def collapse(records, passages, verifier=None):
    from research_engine import occurrences

    verifier = verifier or FakeVerifier({"src": LINES})
    return occurrences.collapse(records, passages, verifier)


def occ(record, passage_id, start=None):
    return dict(id=record["id"], passage_id=passage_id, start=record["start"] if start is None else start,
                end=record["end"])


def fire_pair():
    p1, p2 = passage(1, 2), passage(2, 3)
    first = make_record(p1, "Fire causes smoke.", "b-fire")
    second = make_record(p2, "Fire causes smoke.", "a-fire")
    return {p1["id"]: p1, p2["id"]: p2}, first, second


def test_empty_input_returns_empty_list():
    assert collapse([], {}) == []


def test_records_in_unrelated_passages_pass_through_unchanged_without_new_fields():
    p1, p5 = passage(1, 1), passage(5, 5)
    records = [make_record(p5, "Rain causes floods.", "r1")]
    result = collapse(records, {p1["id"]: p1, p5["id"]: p5})
    assert result == records
    assert "occurrences" not in result[0]


def test_duplicate_in_overlapping_passages_collapses_with_leading_whitespace_stripped_spans():
    passages, first, second = fire_pair()
    # The first passage sees the sentence after a stripped-in preface, the second at local offset 0.
    assert first["start"] > 0 and second["start"] == 0
    result = collapse([first, second], passages)
    assert len(result) == 1
    [merged] = result
    # Smallest (passage_id, id) wins: passage ids are "src:1-2" < "src:2-3".
    assert merged["id"] == "b-fire" and merged["passage_id"] == "src:1-2"
    assert merged["occurrences"] == [occ(first, "src:1-2"), occ(second, "src:2-3")]
    assert {key: value for key, value in merged.items() if key != "occurrences"} == first


def test_representative_is_smallest_passage_id_then_id_regardless_of_input_order():
    passages, first, second = fire_pair()
    result = collapse([second, first], passages)
    assert [item["id"] for item in result] == ["b-fire"]
    assert [item["passage_id"] for item in result[0]["occurrences"]] == ["src:1-2", "src:2-3"]


def test_occurrences_are_sorted_by_passage_then_id_and_include_representative():
    p1, p2, p3 = passage(1, 2), passage(2, 3), passage(2, 2)
    records = [make_record(p3, "Fire causes smoke.", "c"), make_record(p2, "Fire causes smoke.", "a"),
               make_record(p1, "Fire causes smoke.", "z")]
    result = collapse(records, {p["id"]: p for p in (p1, p2, p3)})
    assert len(result) == 1
    assert [(o["passage_id"], o["id"]) for o in result[0]["occurrences"]] == [
        ("src:1-2", "z"), ("src:2-2", "c"), ("src:2-3", "a")]
    assert all(set(o) == {"id", "passage_id", "start", "end"} for o in result[0]["occurrences"])
    assert (result[0]["id"], result[0]["passage_id"]) == ("z", "src:1-2")


def test_local_offsets_are_kept_per_occurrence():
    passages, first, second = fire_pair()
    [merged] = collapse([first, second], passages)
    assert [(o["start"], o["end"]) for o in merged["occurrences"]] == [(first["start"], first["end"]), (0, 18)]
    assert first["start"] == len("Preface.\n   ")


def test_same_line_repeats_are_distinct_spans_and_pair_up_by_column():
    p1, p2 = passage(3, 4), passage(4, 5)
    records = [make_record(p1, "Dew causes mist.", "d1a", 0), make_record(p1, "Dew causes mist.", "d1b", 1),
               make_record(p2, "Dew causes mist.", "d2a", 0), make_record(p2, "Dew causes mist.", "d2b", 1)]
    result = collapse(records, {p1["id"]: p1, p2["id"]: p2})
    assert [item["id"] for item in result] == ["d1a", "d1b"]
    assert [[o["id"] for o in item["occurrences"]] for item in result] == [["d1a", "d2a"], ["d1b", "d2b"]]


def test_first_quote_search_is_never_used():
    p1, p2 = passage(4, 4), passage(4, 5)
    # Only the second repeat is a record in the second passage; it must not merge with the first one.
    first = make_record(p1, "Dew causes mist.", "d1a", 0)
    second = make_record(p2, "Dew causes mist.", "d2b", 1)
    result = collapse([first, second], {p1["id"]: p1, p2["id"]: p2})
    assert [item["id"] for item in result] == ["d1a", "d2b"]
    assert all("occurrences" not in item for item in result)


@pytest.mark.parametrize("field", ["edition", "work", "translator"])
def test_different_edition_work_or_translator_never_merges(field):
    p1, p2 = passage(1, 2), passage(2, 3, **{field: "Other"})
    records = [make_record(p1, "Fire causes smoke.", "a"), make_record(p2, "Fire causes smoke.", "b")]
    result = collapse(records, {p1["id"]: p1, p2["id"]: p2})
    assert [item["id"] for item in result] == ["a", "b"]
    assert all("occurrences" not in item for item in result)


def test_different_source_identity_or_digest_never_merges():
    other_lines = list(LINES)
    p1, p2 = passage(1, 2), passage(1, 2, lines=other_lines, source_id="other")
    verifier = FakeVerifier({"src": LINES, "other": other_lines})
    records = [make_record(p1, "Fire causes smoke.", "a"), make_record(p2, "Fire causes smoke.", "b")]
    result = collapse(records, {p1["id"]: p1, p2["id"]: p2}, verifier)
    assert [item["id"] for item in result] == ["a", "b"]

    p3 = passage(2, 3)
    first = make_record(p1, "Fire causes smoke.", "c")
    second = make_record(p3, "Fire causes smoke.", "d")
    second["checks"] = dict(second["checks"], source_sha256="a-different-digest")
    verifier = FakeVerifier({"src": LINES}, overrides={p3["id"]: second["checks"]})
    result = collapse([first, second], {p1["id"]: p1, p3["id"]: p3}, verifier)
    assert [item["id"] for item in result] == ["c", "d"]


def test_verifier_check_runs_before_sources_are_read():
    passages, first, second = fire_pair()
    verifier = FakeVerifier({"src": LINES})
    assert verifier.sources == {}
    collapse([first, second], passages, verifier)
    assert verifier.calls and {call[1] for call in verifier.calls} == {"Fire causes smoke."}


def test_unavailable_source_lines_leave_rows_separate():
    passages, first, second = fire_pair()
    for verifier in (FakeVerifier({"src": LINES}, hidden={"src"}), FakeVerifier({"src": LINES[:2]})):
        result = collapse([first, second], passages, verifier)
        assert [item["id"] for item in result] == ["b-fire", "a-fire"]
        assert all("occurrences" not in item for item in result)


@pytest.mark.parametrize("change", [
    dict(edition=""), dict(edition="  "), dict(translator=None), dict(work=""), dict(source_id=""),
    dict(line_start=None), dict(line_end="2"), dict(line_start=0), dict(line_start=True),
])
def test_insufficient_provenance_leaves_rows_separate(change):
    p1, p2 = passage(1, 2), passage(2, 3)
    p2 = dict(p2, **change)
    first = make_record(p1, "Fire causes smoke.", "a")
    second = make_record(p2, "Fire causes smoke.", "b")
    result = collapse([first, second], {p1["id"]: p1, p2["id"]: p2})
    assert [item["id"] for item in result] == ["a", "b"]
    assert all("occurrences" not in item for item in result)


@pytest.mark.parametrize("change", ["no-checks", "no-match", "no-digest"])
def test_unverified_records_stay_separate(change):
    passages, first, second = fire_pair()
    if change == "no-checks":
        del second["checks"]
        result_checks = {}
    elif change == "no-match":
        second["checks"] = dict(second["checks"], transcription_match=False)
        result_checks = second["checks"]
    else:
        second["checks"] = {key: value for key, value in second["checks"].items() if key != "source_sha256"}
        result_checks = second["checks"]
    verifier = FakeVerifier({"src": LINES}, overrides={"src:2-3": result_checks})
    result = collapse([first, second], passages, verifier)
    assert [item["id"] for item in result] == ["b-fire", "a-fire"]
    assert all("occurrences" not in item for item in result)


@pytest.mark.parametrize("change", [
    dict(quote="Fire causes smoke"), dict(quote="Fire causes smokes."), dict(start=1, end=19),
    dict(end=40), dict(start=-1),
])
def test_mismatched_local_slice_raises_value_error(change):
    passages, first, second = fire_pair()
    second.update(change)
    with pytest.raises(ValueError):
        collapse([first, second], passages)


def test_mismatched_slice_raises_even_for_a_singleton():
    p5 = passage(5, 5)
    record = make_record(p5, "Rain causes floods.", "r", start=1, end=20)
    with pytest.raises(ValueError):
        collapse([record], {p5["id"]: p5})


def test_conflicting_decision_defers_with_null_arguments_and_keeps_both_occurrences():
    passages, first, second = fire_pair()
    second.update(decision="defer", subject=None, object=None, polarity="unknown", reason="Other reason.")
    [merged] = collapse([first, second], passages)
    assert merged["id"] == "b-fire"
    assert merged["decision"] == "defer" and merged["subject"] is None and merged["object"] is None
    assert merged["polarity"] == "unknown"
    assert isinstance(merged["reason"], str) and merged["reason"].strip()
    assert merged["reason"] not in (first["reason"], second["reason"])
    assert merged.get("link") is None
    assert [o["id"] for o in merged["occurrences"]] == ["b-fire", "a-fire"]
    assert merged["relation"] == "CAUSES" and merged["quote"] == "Fire causes smoke."


@pytest.mark.parametrize("change", [
    dict(object="steam"), dict(subject="Flame"), dict(speaker="Arjuna"), dict(modality="reported"),
])
def test_conflicting_triple_speaker_or_modality_defers(change):
    passages, first, second = fire_pair()
    second.update(change)
    [merged] = collapse([first, second], passages)
    assert merged["decision"] == "defer" and merged["subject"] is None and merged["object"] is None
    assert merged["polarity"] == "unknown" and merged["reason"].strip()
    assert len(merged["occurrences"]) == 2


def test_conflicting_resolved_antecedents_defer_and_infer_no_link():
    p1, p2, p5 = passage(1, 2), passage(2, 3), passage(5, 5)
    antecedent_a = make_record(p5, "Rain causes floods.", "ante-a")
    antecedent_b = make_record(passage(4, 4), "Dew causes mist.", "ante-b")
    first = make_record(p1, "Fire causes smoke.", "b", link=dict(previous_id="ante-a", subject="Fire", kind="shared", across=False))
    second = make_record(p2, "Fire causes smoke.", "a", link=dict(previous_id="ante-b", subject="Fire", kind="shared", across=False))
    passages = {p["id"]: p for p in (p1, p2, p5, passage(4, 4))}
    result = collapse([antecedent_a, antecedent_b, first, second], passages)
    merged = next(item for item in result if item["quote"] == "Fire causes smoke.")
    assert merged["decision"] == "defer" and merged["subject"] is None and merged["object"] is None
    assert "link" not in merged or merged["link"] is None
    assert len(merged["occurrences"]) == 2


def test_compatible_duplicates_keep_the_representatives_fields():
    passages, first, second = fire_pair()
    second.update(reason="A different but compatible reason.", reference="9.9")
    [merged] = collapse([first, second], passages)
    assert merged["decision"] == "accept" and merged["subject"] == "Fire" and merged["object"] == "smoke"
    assert merged["reason"] == first["reason"] and merged["reference"] == first["reference"]


def test_link_previous_ids_are_redirected_to_representative_ids():
    passages, first, second = fire_pair()
    p5 = passage(5, 5)
    passages[p5["id"]] = p5
    follower = make_record(p5, "Rain causes floods.", "follower", subject="smoke", link=dict(
        previous_id="a-fire", subject="smoke", kind="pronoun", across=False))
    untouched = make_record(passage(4, 4), "Dew causes mist.", "untouched", link=dict(
        previous_id="elsewhere", subject="Dew", kind="shared", across=False))
    passages[passage(4, 4)["id"]] = passage(4, 4)
    result = collapse([first, second, follower, untouched], passages)
    by_id = {item["id"]: item for item in result}
    assert set(by_id) == {"b-fire", "follower", "untouched"}
    assert by_id["follower"]["link"] == dict(previous_id="b-fire", subject="smoke", kind="pronoun", across=False)
    assert by_id["untouched"]["link"]["previous_id"] == "elsewhere"
    assert "occurrences" not in by_id["follower"]


def test_duplicate_followers_with_aliased_antecedents_stay_compatible():
    lines = LINES[:2] + ["Smoke causes haze."] + LINES[3:]
    p1, p2 = passage(1, 2, lines=lines), passage(2, 3, lines=lines)
    q1, q2 = passage(1, 3, lines=lines), passage(2, 4, lines=lines)
    antecedent_1 = make_record(p1, "Fire causes smoke.", "ante-1")
    antecedent_2 = make_record(p2, "Fire causes smoke.", "ante-2")
    # The same follower sentence is seen from two passages; each links to its own copy of the antecedent.
    one = make_record(q1, "Smoke causes haze.", "f-1", link=dict(previous_id="ante-1", subject="Smoke", kind="shared", across=False))
    two = make_record(q2, "Smoke causes haze.", "f-2", link=dict(previous_id="ante-2", subject="Smoke", kind="shared", across=False))
    passages = {p["id"]: p for p in (p1, p2, q1, q2)}
    result = collapse([antecedent_1, antecedent_2, one, two], passages, FakeVerifier({"src": lines}))
    by_id = {item["id"]: item for item in result}
    assert set(by_id) == {"ante-1", "f-1"}
    assert by_id["f-1"]["decision"] == "accept"
    assert by_id["f-1"]["link"]["previous_id"] == "ante-1"
    assert [o["id"] for o in by_id["f-1"]["occurrences"]] == ["f-1", "f-2"]


def test_representatives_keep_their_own_input_order():
    p1, p2, p5 = passage(1, 2), passage(2, 3), passage(5, 5)
    rain = make_record(p5, "Rain causes floods.", "rain")
    late_duplicate = make_record(p2, "Fire causes smoke.", "z-late")
    mist = make_record(passage(4, 4), "Dew causes mist.", "mist", 1)
    representative = make_record(p1, "Fire causes smoke.", "a-early")
    passages = {p["id"]: p for p in (p1, p2, p5, passage(4, 4))}
    result = collapse([rain, late_duplicate, mist, representative], passages)
    assert [item["id"] for item in result] == ["rain", "mist", "a-early"]


def test_inputs_are_never_mutated_and_output_is_independent():
    passages, first, second = fire_pair()
    p5 = passage(5, 5)
    passages[p5["id"]] = p5
    follower = make_record(p5, "Rain causes floods.", "follower", link=dict(
        previous_id="a-fire", subject="smoke", kind="pronoun", across=False))
    records = [first, second, follower]
    before = copy.deepcopy((records, passages))
    result = collapse(records, passages)
    assert (records, passages) == before
    result[0]["occurrences"].append("junk")
    result[0]["analysis"]["left"] = "changed"
    result[1]["link"]["previous_id"] = "changed"
    assert (records, passages) == before


def test_collapse_is_deterministic():
    passages, first, second = fire_pair()
    once = collapse([first, second], passages)
    assert collapse([first, second], passages) == once
