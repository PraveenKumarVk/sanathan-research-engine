"""tests/field_reserve.json: schema, complete nonoverlapping groups and exclusion of development anchors."""
import json
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "hindu_scriptures_v1"
RESERVE = ROOT / "tests" / "field_reserve.json"
ID = re.compile(r"\b([a-z][a-z0-9_]*):(\d+)-(\d+)\b")
V2, V3, V4, RIG = "mahabharata_ganguli_v2", "mahabharata_ganguli_v3", "mahabharata_ganguli_v4", "rigveda_griffith_rayudu"
# Development anchors named in the handoff, as (source_id, first line, last line).
ANCHORS = [(V4, 9492, 9492), (V2, 36756, 36756), (V2, 37632, 37632), (V3, 45641, 45668),
           (RIG, 3058, 3058), (RIG, 13155, 13155)]


def eligible_rows():
    """Bundled digital text rows that a default Field Atlas run would scan and keep."""
    from research_engine import propositions
    from research_engine.corpus import quality_flags

    rows = [json.loads(line) for line in (CORPUS / "chunks_text.jsonl").read_text(encoding="utf-8").splitlines()]
    references = Counter((row["source_id"], row["reference"]) for row in rows
                         if row["reference_granularity"] in ("verse", "sutra"))
    kept = {}
    for row in rows:
        repeated = row["reference_granularity"] in ("verse", "sutra") and references[row["source_id"], row["reference"]] > 1
        row = dict(row, partition="chunks_text.jsonl", quality_flags=quality_flags(row, repeated))
        if not propositions._material_issue(row):
            kept[row["id"]] = row
    return rows, kept


@pytest.fixture(scope="module")
def reserve():
    assert RESERVE.is_file(), "tests/field_reserve.json has not been written"
    return json.loads(RESERVE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bundled():
    return eligible_rows()


def test_bundled_text_metadata_matches_the_documented_baseline_counts(bundled):
    rows, kept = bundled
    assert (len(rows), len(rows) - len(kept), len(kept)) == (28138, 6105, 22033)


def test_file_has_exactly_the_documented_schema(reserve):
    assert isinstance(reserve, dict) and set(reserve) == {"index_sha256", "groups"}
    assert isinstance(reserve["index_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", reserve["index_sha256"])
    groups = reserve["groups"]
    assert isinstance(groups, list) and groups
    for group in groups:
        assert isinstance(group, list) and group
        assert all(isinstance(pid, str) and pid.strip() for pid in group)


def test_file_is_canonical_utf8_json_with_sorted_groups():
    raw = RESERVE.read_bytes()
    raw.decode("utf-8")
    data = json.loads(raw)
    assert data["groups"] == sorted(sorted(group) for group in data["groups"])
    assert all(len(set(group)) == len(group) for group in data["groups"])


def test_groups_do_not_repeat_ids_across_groups(reserve):
    pids = [pid for group in reserve["groups"] for pid in group]
    assert len(pids) == len(set(pids))


def test_every_id_is_an_eligible_bundled_passage(reserve, bundled):
    _, kept = bundled
    unknown = [pid for group in reserve["groups"] for pid in group if pid not in kept]
    assert unknown == []


def test_groups_are_complete_components_of_the_eligible_passages(reserve, bundled):
    from research_engine import groups

    _, kept = bundled
    components = groups.components(kept)
    for group in reserve["groups"]:
        for pid in group:
            assert components[pid] == tuple(group), pid


def test_groups_are_nonoverlapping_in_source_lines(reserve, bundled):
    _, kept = bundled
    spans = {}
    for index, group in enumerate(reserve["groups"]):
        for pid in group:
            row = kept[pid]
            spans.setdefault(row["source_id"], []).append((row["line_start"], row["line_end"], index, pid))
    for source_id, items in spans.items():
        for start, end, index, pid in items:
            for other_start, other_end, other_index, other in items:
                if index != other_index:
                    assert end < other_start or other_end < start, (source_id, pid, other)


def development_ranges():
    """Anchors from the handoff plus every passage ID cited by benchmark files and the README."""
    ranges = list(ANCHORS)
    for path in [CORPUS.parent / "README.md", ROOT / "tests" / "anchors.jsonl", ROOT / "tests" / "field_gold.json",
                 ROOT / "tests" / "temporal_eval.jsonl"]:
        if path.is_file():
            for source_id, start, end in ID.findall(path.read_text(encoding="utf-8")):
                ranges.append((source_id, int(start), int(end)))
    return ranges


def test_development_anchors_are_found_in_the_bundled_text(bundled):
    rows, _ = bundled
    for source_id, line, _ in ANCHORS:
        assert any(row["source_id"] == source_id and row["line_start"] <= line <= row["line_end"] for row in rows)
    assert len(development_ranges()) > len(ANCHORS)


@pytest.mark.parametrize("anchor", ANCHORS)
def test_no_group_touches_a_named_development_anchor(reserve, bundled, anchor):
    _, kept = bundled
    source_id, first, last = anchor
    touching = [pid for group in reserve["groups"] for pid in group
                if kept[pid]["source_id"] == source_id and kept[pid]["line_start"] <= last
                and first <= kept[pid]["line_end"]]
    assert touching == []


def test_no_group_touches_any_benchmark_test_or_readme_anchor(reserve, bundled):
    _, kept = bundled
    ranges = development_ranges()
    for group in reserve["groups"]:
        for pid in group:
            row = kept[pid]
            for source_id, start, end in ranges:
                assert not (row["source_id"] == source_id and row["line_start"] <= end and start <= row["line_end"]), (
                    pid, source_id, start, end)
