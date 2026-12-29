"""T12: field_store.session / merge_votes with synthetic rows, a literal verifier and tmp_path databases."""
import copy
import json
import sqlite3

import pytest

from research_engine import fieldwork, field_store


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


def row(pid, text, start, end=None, **changes):
    item = dict(id=pid, source_id="src", work="Work", collection="Mini", translator="Some Translator",
                edition="Some Edition", language="en", quality="digital_transcription",
                content_type="translation", reference=pid, reference_granularity="verse", text=text,
                line_start=start, line_end=start if end is None else end, partition="chunks_text.jsonl",
                quality_flags=[])
    item.update(changes)
    return item


# Physical order (z1, y2, x5) differs from sorted ID order (x5, y2, z1); x5 is not contiguous.
Z1, Y2, X5 = "s:z1", "s:y2", "s:x5"


def make_passages(first="Fire causes smoke.", second="It causes haze.", third="Rain causes floods.", **third_changes):
    items = [row(Z1, first, 1), row(Y2, second, 2), row(X5, third, 5, **third_changes)]
    return {item["id"]: item for item in items}


def vote(record, reviewer="Amy", school="Advaita", decision="confirm", **extra):
    return dict(id=record["id"], quote=record["quote"], reviewer=reviewer, school=school, decision=decision,
                **extra)


def find(records, quote):
    [record] = [r for r in records if r["quote"] == quote]
    return record


@pytest.fixture
def log(monkeypatch):
    calls = []
    real = fieldwork.extract_passage

    def wrapper(item, verifier, previous=None):
        calls.append((item["id"], None if previous is None else previous["id"]))
        return real(item, verifier, previous)

    monkeypatch.setattr(fieldwork, "extract_passage", wrapper)
    return calls


def open_session(path, passages, verifier=None, votes=None, fail=None):
    verifier = verifier or Verifier()
    with field_store.session(path, passages, verifier) as state:
        records, saved = copy.deepcopy(state.records), copy.deepcopy(state.votes)
        if votes is not None:
            state.save(votes)
        if fail:
            raise fail
    return records, saved, verifier


def writable(path):
    connection = sqlite3.connect(path, timeout=0.2)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.rollback()
    finally:
        connection.close()


def test_fresh_session_records_match_extract_all_in_order(tmp_path):
    passages = make_passages()
    path = tmp_path / "atlas.db"
    records, saved, _ = open_session(path, passages, votes=[])
    assert records == fieldwork.extract_all(passages, Verifier())
    assert [r["passage_id"] for r in records] == [X5, Y2, Z1]
    assert saved == [] and path.is_file()
    writable(path)


def test_state_types_and_input_passages_are_not_mutated(tmp_path):
    passages = make_passages()
    before = copy.deepcopy(passages)
    with field_store.session(tmp_path / "a.db", passages, Verifier()) as state:
        assert type(state.records) is list and type(state.votes) is list
        state.save([])
    assert passages == before


def test_second_session_reuses_everything_without_extraction(tmp_path, log):
    passages = make_passages()
    path = tmp_path / "atlas.db"
    first, _, _ = open_session(path, passages, votes=[])
    assert log == [(Z1, None), (Y2, first_tail_id(first)), (X5, None)]
    log.clear()
    verifier = Verifier()
    second, _, _ = open_session(path, passages, verifier, votes=[])
    assert log == [] and second == first
    assert {call[1] for call in verifier.calls} >= {r["quote"] for r in first}


def first_tail_id(records):
    return find(records, "Fire causes smoke.")["id"]


def test_votes_round_trip_and_are_validated_by_adjudication(tmp_path):
    passages = make_passages()
    path = tmp_path / "atlas.db"
    records, _, _ = open_session(path, passages, votes=[])
    votes = [vote(find(records, "Fire causes smoke.")), vote(find(records, "Rain causes floods."), "Bob", "Nyaya")]
    _, _, _ = open_session(path, passages, votes=votes)
    _, saved, _ = open_session(path, passages)
    assert saved == votes
    with pytest.raises(ValueError):
        open_session(path, passages, votes=[vote(find(records, "Fire causes smoke."), decision="maybe")])
    with pytest.raises(ValueError):
        open_session(path, passages, votes=[dict(vote(find(records, "Fire causes smoke.")), quote="Other.")])
    with pytest.raises(ValueError):
        open_session(path, passages, votes=[dict(id="nope", quote="x", reviewer="A", school="S", decision="confirm")])
    _, saved, _ = open_session(path, passages)
    assert saved == votes, "failed saves must leave the stored votes untouched"


def test_correction_votes_are_persisted(tmp_path):
    passages = make_passages()
    path = tmp_path / "atlas.db"
    records, _, _ = open_session(path, passages, votes=[])
    fire = find(records, "Fire causes smoke.")
    corrected = vote(fire, correction=dict(subject="Fire", relation="DEPENDS_ON", object="smoke"))
    open_session(path, passages, votes=[corrected])
    assert open_session(path, passages)[1] == [corrected]


def test_changed_row_reextracts_only_it_and_dependants(tmp_path, log):
    path = tmp_path / "atlas.db"
    open_session(path, make_passages(), votes=[])
    log.clear()
    changed = make_passages(first="Wind causes smoke.")
    records, _, _ = open_session(path, changed, votes=[])
    called = [pid for pid, _ in log]
    assert Z1 in called and Y2 in called and X5 not in called
    assert called.index(Z1) < called.index(Y2)
    assert records == fieldwork.extract_all(changed, Verifier())
    assert find(records, "It causes haze.")["subject"] == "smoke"
    assert find(records, "It causes haze.")["link"]["previous_id"] == find(records, "Wind causes smoke.")["id"]


def test_changing_only_a_later_row_leaves_earlier_rows_cached(tmp_path, log):
    path = tmp_path / "atlas.db"
    open_session(path, make_passages(), votes=[])
    log.clear()
    changed = make_passages(second="Haze causes rain.")
    records, _, _ = open_session(path, changed, votes=[])
    assert [pid for pid, _ in log] == [Y2]
    assert records == fieldwork.extract_all(changed, Verifier())


def test_any_row_field_change_invalidates_that_row(tmp_path, log):
    path = tmp_path / "atlas.db"
    open_session(path, make_passages(), votes=[])
    log.clear()
    changed = make_passages(reference="9.9")
    records, _, _ = open_session(path, changed, votes=[])
    assert [pid for pid, _ in log] == [X5]
    assert find(records, "Rain causes floods.")["reference"] == "9.9"


def test_removed_rows_disappear_and_return_as_new(tmp_path, log):
    path = tmp_path / "atlas.db"
    full = make_passages()
    open_session(path, full, votes=[])
    smaller = {k: v for k, v in full.items() if k != X5}
    log.clear()
    records, _, _ = open_session(path, smaller, votes=[])
    assert log == [] and {r["passage_id"] for r in records} == {Y2, Z1}
    log.clear()
    records, _, _ = open_session(path, full, votes=[])
    assert [pid for pid, _ in log] == [X5]
    assert records == fieldwork.extract_all(full, Verifier())


def test_changed_evidence_drops_only_affected_votes(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    records, _, _ = open_session(path, passages, votes=[])
    fire, rain = find(records, "Fire causes smoke."), find(records, "Rain causes floods.")
    haze = find(records, "It causes haze.")
    votes = [vote(fire), vote(haze), vote(rain)]
    open_session(path, passages, votes=votes)
    _, saved, _ = open_session(path, make_passages(first="Wind causes smoke."), votes=None)
    assert saved == [vote(rain)]
    _, again, _ = open_session(path, make_passages(first="Wind causes smoke."))
    assert again == [vote(rain)]


def test_shared_dependency_change_drops_vote_even_when_identity_is_unchanged(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages(second="Smoke causes haze.")
    records, _, _ = open_session(path, passages, votes=[])
    shared = find(records, "Smoke causes haze.")
    assert shared["link"]["kind"] == "shared"
    open_session(path, passages, votes=[vote(shared), vote(find(records, "Rain causes floods."))])
    changed = make_passages(first="Wind causes smoke.", second="Smoke causes haze.")
    new_records, saved, _ = open_session(path, changed)
    new_shared = find(new_records, "Smoke causes haze.")
    assert new_shared["id"] == shared["id"]
    assert new_shared["link"]["previous_id"] != shared["link"]["previous_id"]
    assert [v["quote"] for v in saved] == ["Rain causes floods."]


def test_unchanged_dependency_keeps_contextual_votes(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    records, _, _ = open_session(path, passages, votes=[])
    votes = [vote(find(records, "It causes haze."))]
    open_session(path, passages, votes=votes)
    assert open_session(path, copy.deepcopy(passages))[1] == votes


def test_removed_row_drops_its_votes(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    records, _, _ = open_session(path, passages, votes=[])
    open_session(path, passages, votes=[vote(find(records, "Rain causes floods.")), vote(find(records, "Fire causes smoke."))])
    smaller = {k: v for k, v in passages.items() if k != X5}
    assert [v["quote"] for v in open_session(path, smaller)[1]] == ["Fire causes smoke."]


def test_empty_passages_clear_active_state(tmp_path, log):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    records, _, _ = open_session(path, passages, votes=[])
    open_session(path, passages, votes=[vote(find(records, "Fire causes smoke."))])
    empty_records, empty_votes, _ = open_session(path, {}, votes=[])
    assert empty_records == [] and empty_votes == []
    expected = fieldwork.extract_all(passages, Verifier())
    log.clear()
    again, saved, _ = open_session(path, passages)
    assert len(log) == 3
    assert saved == [] and again == expected


def test_exception_inside_context_rolls_everything_back(tmp_path, log):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    records, _, _ = open_session(path, passages, votes=[])
    good = [vote(find(records, "Fire causes smoke."))]
    open_session(path, passages, votes=good)
    with pytest.raises(RuntimeError):
        open_session(path, passages, votes=[], fail=RuntimeError("boom"))
    writable(path)
    assert open_session(path, passages)[1] == good
    changed = make_passages(first="Wind causes smoke.")
    with pytest.raises(RuntimeError):
        open_session(path, changed, votes=[], fail=RuntimeError("boom"))
    writable(path)
    log.clear()
    open_session(path, passages, votes=None)
    assert log == [], "the failed session must not have replaced the cache"


def test_failed_first_session_leaves_no_cache(tmp_path, log):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    with pytest.raises(RuntimeError):
        open_session(path, passages, votes=[], fail=RuntimeError("boom"))
    log.clear()
    open_session(path, passages, votes=[])
    assert len(log) == 3


def test_verification_error_propagates_and_store_stays_usable(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    open_session(path, passages, votes=[])
    with pytest.raises(ValueError):
        open_session(path, passages, Verifier(ValueError("Unverified quotation")), votes=[])
    writable(path)
    assert open_session(path, passages)[0] == fieldwork.extract_all(passages, Verifier())


def test_unrelated_database_is_rejected_without_modification(tmp_path):
    path = tmp_path / "other.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE notes (body TEXT)")
    connection.execute("INSERT INTO notes VALUES ('keep me')")
    connection.commit()
    connection.close()
    before = path.read_bytes()
    with pytest.raises(ValueError):
        open_session(path, make_passages(), votes=[])
    assert path.read_bytes() == before


def test_garbage_file_and_directory_are_rejected(tmp_path):
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"this is definitely not an sqlite database" * 50)
    with pytest.raises(ValueError):
        open_session(garbage, make_passages(), votes=[])
    assert garbage.read_bytes() == b"this is definitely not an sqlite database" * 50
    directory = tmp_path / "dir.db"
    directory.mkdir()
    with pytest.raises(ValueError):
        open_session(directory, make_passages(), votes=[])


def corrupt_cached_records(path):
    """Shift the stored start offset of every cached raw record, whatever the table layout."""
    connection = sqlite3.connect(path)
    changed = 0
    try:
        tables = [r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for table in tables:
            columns = [r[1] for r in connection.execute(f'PRAGMA table_info("{table}")')]
            if "start" in columns and "quote" in columns:
                changed += connection.execute(f'UPDATE "{table}" SET start = start + 1').rowcount
            for column in columns:
                for rowid, value in connection.execute(f'SELECT rowid, "{column}" FROM "{table}"').fetchall():
                    if not isinstance(value, str) or '"quote"' not in value:
                        continue
                    try:
                        data = json.loads(value)
                    except ValueError:
                        continue
                    items = data if isinstance(data, list) else [data]
                    for item in items:
                        if isinstance(item, dict) and "quote" in item and isinstance(item.get("start"), int):
                            item["start"] += 1
                            changed += 1
                    connection.execute(f'UPDATE "{table}" SET "{column}" = ? WHERE rowid = ?',
                                       (json.dumps(data, ensure_ascii=False), rowid))
        connection.commit()
    finally:
        connection.close()
    return changed


def test_corrupt_cached_quote_spans_are_rejected(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    open_session(path, passages, votes=[])
    assert corrupt_cached_records(path) > 0, "raw records must be stored as JSON or start/quote columns"
    with pytest.raises(ValueError):
        open_session(path, passages, votes=[])


def test_atomic_save_failure_keeps_previous_votes(tmp_path):
    path = tmp_path / "atlas.db"
    passages = make_passages()
    records, _, _ = open_session(path, passages, votes=[])
    good = [vote(find(records, "Fire causes smoke."))]
    open_session(path, passages, votes=good)
    bad = good + [dict(good[0], reviewer="Bob", school="Nyaya")]
    with pytest.raises(ValueError):
        open_session(path, passages, votes=bad)
    assert open_session(path, passages)[1] == good


# ------------------------------------------------------------------------------- merge_votes

def v(rid="r1", reviewer="Amy", decision="confirm", school="Advaita", **extra):
    return dict(id=rid, quote="Q", reviewer=reviewer, school=school, decision=decision, **extra)


def test_merge_preserves_order_and_appends_new_votes():
    saved = [v("b"), v("a")]
    incoming = [v("c"), v("a", "Bob")]
    assert field_store.merge_votes(saved, incoming) == [v("b"), v("a"), v("c"), v("a", "Bob")]


def test_merge_ignores_exact_saved_repeats():
    saved = [v("a"), v("b", "Bob")]
    assert field_store.merge_votes(saved, [v("b", "Bob"), v("a"), v("c")]) == [v("a"), v("b", "Bob"), v("c")]
    assert field_store.merge_votes(saved, saved) == saved
    correction = dict(correction=dict(subject="x", relation="CAUSES", object="y"))
    assert field_store.merge_votes([v("a", **correction)], [v("a", **correction)]) == [v("a", **correction)]


def test_merge_rejects_conflicts_with_saved_votes():
    saved = [v("a", "Amy", "confirm")]
    for bad in (v("a", "Amy", "reject"), v("a", " Amy ", "confirm"), v("a", "Amy ", "reject"),
                v("a", "Amy", "confirm", school="Nyaya")):
        with pytest.raises(ValueError):
            field_store.merge_votes(saved, [bad])
    with pytest.raises(ValueError):
        field_store.merge_votes(saved, [v("a", "Amy", "confirm", correction=dict(subject="x", relation="CAUSES", object="y"))])


def test_merge_rejects_duplicates_within_incoming():
    with pytest.raises(ValueError):
        field_store.merge_votes([], [v("a"), v("a")])
    with pytest.raises(ValueError):
        field_store.merge_votes([], [v("a", "Amy"), v("a", " Amy ", "reject")])
    with pytest.raises(ValueError):
        field_store.merge_votes([v("z")], [v("a"), v("b"), v("a")])


def test_merge_empty_cases_and_distinct_reviewers():
    assert field_store.merge_votes([], []) == []
    assert field_store.merge_votes([v("a")], []) == [v("a")]
    assert field_store.merge_votes([], [v("a")]) == [v("a")]
    assert field_store.merge_votes([v("a", "Amy")], [v("a", "Bob", "reject")]) == [v("a", "Amy"), v("a", "Bob", "reject")]


def test_merge_does_not_mutate_and_returns_fresh_list():
    saved, incoming = [v("a")], [v("a"), v("b")]
    before = copy.deepcopy((saved, incoming))
    result = field_store.merge_votes(saved, incoming)
    assert (saved, incoming) == before and result is not saved and result is not incoming
    result[0]["reviewer"] = "changed"
    result.append(v("zz"))
    assert (saved, incoming) == before
