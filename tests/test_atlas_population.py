"""Tests for research_engine.population using temporary miniature corpora and real build_index."""
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from research_engine import corpus as corpus_module
from research_engine import entities, ontology, population
from research_engine.corpus import build_index

RIG = "rigveda_griffith_rayudu"
REQUIRED = ["id", "source_id", "work", "collection", "translator", "edition", "language", "quality",
            "source_file", "source_url", "license", "reference", "reference_granularity", "content_type",
            "text", "text_sha256", "line_start", "line_end", "chunk_index", "word_count"]
SOURCES = {
    RIG: dict(lines=["Noon is later than dawn.", "Dusk is later than noon.",
                     "Atman is part of Brahman. Prakriti and purusha are not one.",
                     "Silence fills the hall.", "Rain causes floods.", "Rain causes floods."],
              quality="digital_transcription", content_type="translation", partition="chunks_text.jsonl"),
    "mini_text": dict(lines=["Fire causes smoke.", "Ash is later than smoke.",
                             "Rain causes floods. Rain does not cause drought. Fire causes smoke and ash."],
                      quality="digital_transcription", content_type="translation",
                      partition="chunks_text.jsonl"),
    "mini_commentary": dict(lines=["Water causes steam."], quality="digital_transcription",
                            content_type="translation_with_commentary", partition="chunks_text.jsonl"),
    "mini_ocr": dict(lines=["Wind causes dust."], quality="ocr_unverified", content_type="translation",
                     partition="chunks_ocr.jsonl"),
}
# (source, line, reference, granularity)
LAYOUT = [(RIG, 1, "1.1.1", "verse"), (RIG, 2, "1.1.2", "verse"), (RIG, 3, "1.1.3", "verse"),
          (RIG, 4, "lines 4", "source_lines"), (RIG, 5, "9.9", "verse"), (RIG, 6, "9.9", "verse"),
          ("mini_text", 1, "Chapter 1", "chapter"), ("mini_text", 2, "Chapter 2", "chapter"),
          ("mini_text", 3, "Chapter 3", "chapter"), ("mini_commentary", 1, "Chapter 1", "chapter"),
          ("mini_ocr", 1, "Page 1", "page")]
ELIGIBLE = ["mini_text:1-1", "mini_text:2-2", "mini_text:3-3", RIG + ":1-1", RIG + ":2-2", RIG + ":3-3",
            RIG + ":4-4"]
SKIPPED = [RIG + ":5-5", RIG + ":6-6", "mini_commentary:1-1", "mini_ocr:1-1"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_corpus(root, layout=LAYOUT):
    """Write a miniature corpus (manifest, schema, sources, partitions) and return its row dicts."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "sources").mkdir(exist_ok=True)
    manifest = []
    for source_id, spec in SOURCES.items():
        data = ("\n".join(spec["lines"]) + "\n").encode("utf-8")
        (root / "sources" / (source_id + ".txt")).write_bytes(data)
        manifest.append(dict(
            source_id=source_id, work=source_id.replace("_", " ").title(), collection="Mini",
            translator="Test Translator", edition="Test Edition", language="en",
            source_url="https://example.invalid/" + source_id, license="Test license",
            quality=spec["quality"], source_file="sources/%s.txt" % source_id,
            content_type=spec["content_type"], source_sha256=sha(data),
            source_line_count=len(spec["lines"])))
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (root / "schema.json").write_text(json.dumps({"type": "object", "required": REQUIRED}), encoding="utf-8")
    by_source = {m["source_id"]: m for m in manifest}
    partitions = {name: [] for name in corpus_module.PARTITIONS}
    rows = []
    for index, (source_id, line, reference, granularity) in enumerate(layout, 1):
        m, spec = by_source[source_id], SOURCES[source_id]
        text = spec["lines"][line - 1].strip()
        row = dict(id="%s:%d-%d" % (source_id, line, line), source_id=source_id, work=m["work"],
                   collection=m["collection"], translator=m["translator"], edition=m["edition"],
                   language="en", quality=m["quality"], source_file=m["source_file"],
                   source_url=m["source_url"], license=m["license"], reference=reference,
                   reference_granularity=granularity, content_type=m["content_type"], text=text,
                   text_sha256=sha(text.encode()), line_start=line, line_end=line, chunk_index=index,
                   word_count=len(text.split()))
        partitions[spec["partition"]].append(row)
        rows.append(row)
    for name, items in partitions.items():
        (root / name).write_text("".join(json.dumps(r) + "\n" for r in items), encoding="utf-8")
    return rows


@pytest.fixture
def mini(tmp_path):
    root = tmp_path / "corpus"
    rows = write_corpus(root)
    database = tmp_path / "index.db"
    metadata = build_index(database, root, include_ocr=True)
    return dict(root=root, db=database, rows=rows, metadata=metadata, tmp=tmp_path)


def snapshot(base):
    return {str(p.relative_to(base)): (p.read_bytes() if p.is_file() else None)
            for p in sorted(Path(base).rglob("*"))}


def by_id(items):
    return {item["id"]: item for item in items}


def test_counts_collections_and_json_ready(mini):
    graph = population.populate(mini["db"], mini["root"])
    assert set(graph) == {"index", "scanned", "skipped", "passages", "mentions", "records", "edges"}
    assert (graph["scanned"], graph["skipped"]) == (11, 4)
    assert graph["index"] == json.loads(json.dumps(mini["metadata"]))
    assert json.loads(json.dumps(graph)) == graph
    assert sorted(graph["passages"]) == sorted(ELIGIBLE) and list(graph["passages"]) == sorted(ELIGIBLE)
    assert list(graph["mentions"]) == sorted(ELIGIBLE)
    for pid in SKIPPED:
        assert pid not in graph["passages"] and pid not in graph["mentions"]
        assert all(r["passage_id"] != pid for r in graph["records"])


def test_passages_are_full_rows_with_flags_and_partition(mini):
    graph = population.populate(str(mini["db"]), str(mini["root"]))
    rows = by_id(mini["rows"])
    for pid in ELIGIBLE:
        row = dict(rows[pid])
        expected = dict(row, partition="chunks_text.jsonl",
                        quality_flags=corpus_module.quality_flags(row, False))
        assert graph["passages"][pid] == expected
    assert graph["passages"][RIG + ":4-4"]["quality_flags"] == ["source_line_reference"]
    assert graph["passages"][RIG + ":1-1"]["quality_flags"] == []


def test_isolated_passages_are_included_with_empty_mentions(mini):
    graph = population.populate(mini["db"], mini["root"])
    isolated = RIG + ":4-4"
    assert isolated in graph["passages"] and graph["mentions"][isolated] == []
    assert not [r for r in graph["records"] if r["passage_id"] == isolated]


def test_mentions_are_possible_senses_not_merged(mini):
    graph = population.populate(mini["db"], mini["root"])
    row = graph["passages"][RIG + ":3-3"]
    assert graph["mentions"][RIG + ":3-3"] == ontology.senses(row["text"])
    assert [s["id"] for s in graph["mentions"][RIG + ":3-3"]] == [
        "concept:atman:advaita", "concept:atman:vishishtadvaita", "concept:brahman:advaita",
        "concept:brahman:vishishtadvaita", "concept:prakriti:samkhya", "concept:purusha:samkhya"]
    assert graph["mentions"]["mini_text:1-1"] == []


def test_records_are_in_passage_order_and_unreviewed_without_votes(mini):
    graph = population.populate(mini["db"], mini["root"])
    assert [r["passage_id"] for r in graph["records"]] == sorted(r["passage_id"] for r in graph["records"])
    triples = [(r["passage_id"], r["relation"], r["decision"], r["subject"], r["object"])
              for r in graph["records"]]
    assert triples == [
        ("mini_text:1-1", "CAUSES", "accept", "Fire", "smoke"),
        ("mini_text:2-2", "PRECEDES", "accept", "smoke", "Ash"),
        ("mini_text:3-3", "CAUSES", "accept", "Rain", "floods"),
        ("mini_text:3-3", "CAUSES", "reject", None, None),
        ("mini_text:3-3", "CAUSES", "defer", None, None),
        (RIG + ":1-1", "PRECEDES", "accept", "dawn", "Noon"),
        (RIG + ":2-2", "PRECEDES", "accept", "noon", "Dusk"),
        (RIG + ":3-3", "PART_OF", "accept", "Atman", "Brahman"),
    ]
    assert all(r["review_status"] == "unreviewed" and r["reviews"] == [] and r["school"] == ""
               for r in graph["records"])
    assert all(r["checks"]["transcription_match"] is True for r in graph["records"])
    assert len({r["id"] for r in graph["records"]}) == len(graph["records"])


def test_edges_are_accepted_records_only_projected_with_entity_ids(mini):
    graph = population.populate(mini["db"], mini["root"])
    accepted = [r for r in graph["records"] if r["decision"] == "accept"]
    assert len(accepted) == 6 and len(graph["edges"]) == 6
    keys = {"id", "source_id", "passage_id", "relation", "review_status", "school", "subject", "object"}
    assert all(set(e) == keys for e in graph["edges"])
    for rec, edge in zip(accepted, graph["edges"]):
        assert edge == dict(id=rec["id"], source_id=rec["source_id"], passage_id=rec["passage_id"],
                            relation=rec["relation"], review_status="unreviewed", school="",
                            subject=entities.entity_id(rec["subject"]), object=entities.entity_id(rec["object"]))
    assert {(e["subject"], e["relation"], e["object"]) for e in graph["edges"]} == {
        ("entity:fire", "CAUSES", "entity:smoke"), ("entity:smoke", "PRECEDES", "entity:ash"),
        ("entity:rain", "CAUSES", "entity:floods"), ("entity:dawn", "PRECEDES", "entity:noon"),
        ("entity:noon", "PRECEDES", "entity:dusk"), ("entity:atman", "PART_OF", "entity:brahman")}


def test_duplicate_flags_are_recomputed_and_skip_both_rows(mini):
    graph = population.populate(mini["db"], mini["root"])
    assert RIG + ":5-5" not in graph["passages"] and RIG + ":6-6" not in graph["passages"]
    assert not any("floods" in r["quote"] and r["source_id"] == RIG for r in graph["records"])


def test_votes_are_applied_without_auto_confirming(mini):
    first = population.populate(mini["db"], mini["root"])
    by_pair = {(r["passage_id"], r["decision"]): r for r in first["records"]}
    dawn, noon = by_pair[(RIG + ":1-1", "accept")], by_pair[(RIG + ":2-2", "accept")]
    fire = by_pair[("mini_text:1-1", "accept")]

    def vote(rec, reviewer, decision, school="Advaita"):
        return dict(id=rec["id"], quote=rec["quote"], reviewer=reviewer, school=school, decision=decision)

    votes = [vote(dawn, "Amy", "confirm"), vote(noon, "Amy", "confirm"), vote(noon, "Bo", "reject"),
             vote(fire, "Amy", "reject")]
    graph = population.populate(mini["db"], mini["root"], votes)
    status = {e["id"]: (e["review_status"], e["school"]) for e in graph["edges"]}
    assert status[dawn["id"]] == ("confirmed", "Advaita")
    assert status[noon["id"]] == ("disputed", "Advaita")
    assert status[fire["id"]] == ("rejected", "Advaita")
    assert sum(1 for v in status.values() if v[0] == "unreviewed") == 3
    assert len(graph["edges"]) == len(first["edges"])
    assert [r["id"] for r in graph["records"]] == [r["id"] for r in first["records"]]
    assert next(r for r in graph["records"] if r["id"] == dawn["id"])["reviews"] == [votes[0]]
    assert population.populate(mini["db"], mini["root"], tuple(votes)) == graph


def test_invalid_votes_fail_closed(mini):
    first = population.populate(mini["db"], mini["root"])
    rec = first["records"][0]
    good = dict(id=rec["id"], quote=rec["quote"], reviewer="Amy", school="Advaita", decision="confirm")
    for bad in (dict(good, quote="Other."), dict(good, id="missing"), dict(good, decision="maybe"),
                dict(good, school=" ")):
        with pytest.raises(ValueError):
            population.populate(mini["db"], mini["root"], [bad])
    deferred = next(r for r in first["records"] if r["decision"] != "accept")
    with pytest.raises(ValueError):
        population.populate(mini["db"], mini["root"], [dict(good, id=deferred["id"], quote=deferred["quote"])])


def test_rerun_is_deterministic_and_input_files_are_untouched(mini):
    before = snapshot(mini["tmp"])
    one = population.populate(mini["db"], mini["root"])
    two = population.populate(mini["db"], mini["root"])
    assert json.dumps(one, sort_keys=True) == json.dumps(two, sort_keys=True)
    assert snapshot(mini["tmp"]) == before


def test_database_is_opened_read_only(mini):
    mini["db"].chmod(0o444)
    try:
        before = snapshot(mini["tmp"])
        graph = population.populate(mini["db"], mini["root"])
        assert graph["scanned"] == 11
        assert snapshot(mini["tmp"]) == before
        assert not list(mini["tmp"].glob("*.db-*"))
    finally:
        mini["db"].chmod(0o644)


def test_missing_database_is_not_created(tmp_path, mini):
    missing = tmp_path / "missing.db"
    with pytest.raises((ValueError, OSError, sqlite3.Error)):
        population.populate(missing, mini["root"])
    assert not missing.exists()


def test_empty_valid_index_gives_zero_counts_and_empty_collections(tmp_path):
    root = tmp_path / "corpus"
    write_corpus(root, layout=[])
    database = tmp_path / "empty.db"
    metadata = build_index(database, root)
    graph = population.populate(database, root)
    assert graph == dict(index=json.loads(json.dumps(metadata)), scanned=0, skipped=0, passages={},
                         mentions={}, records=[], edges=[])


def test_index_with_only_ineligible_rows(tmp_path):
    root = tmp_path / "corpus"
    write_corpus(root, layout=[(RIG, 5, "9.9", "verse"), (RIG, 6, "9.9", "verse"),
                               ("mini_commentary", 1, "Chapter 1", "chapter")])
    database = tmp_path / "x.db"
    build_index(database, root)
    graph = population.populate(database, root)
    assert (graph["scanned"], graph["skipped"], graph["passages"], graph["records"], graph["edges"]) == (
        3, 3, {}, [], [])


# ---- tampering ---------------------------------------------------------------------------------

def edit_db(path, statement, params=()):
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(statement, params)


def read_metadata(path):
    with closing(sqlite3.connect(path)) as connection:
        return json.loads(connection.execute("SELECT metadata FROM index_metadata").fetchone()[0])


def write_metadata(path, metadata):
    edit_db(path, "UPDATE index_metadata SET metadata = ?", (json.dumps(metadata, sort_keys=True),))


def tamper_partition(mini):
    path = mini["root"] / "chunks_text.jsonl"
    path.write_bytes(path.read_bytes().replace(b"Fire causes smoke.", b"Fire causes smoky."))


def tamper_partition_append(mini):
    with (mini["root"] / "chunks_text.jsonl").open("ab") as stream:
        stream.write(b"\n")


def tamper_source(mini):
    path = mini["root"] / "sources" / "mini_text.txt"
    path.write_bytes(path.read_bytes() + b"extra line\n")


def tamper_manifest(mini):
    path = mini["root"] / "manifest.json"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def tamper_record_text(mini):
    edit_db(mini["db"], "UPDATE passages SET record = replace(record, 'Fire causes smoke.', 'Fire causes smoky.')"
            " WHERE id = 'mini_text:1-1'")


def tamper_record_field(mini):
    edit_db(mini["db"], "UPDATE passages SET record = replace(record, 'Test Edition', 'Other Edition')"
            " WHERE id = ?", (RIG + ":1-1",))


def tamper_row_id(mini):
    edit_db(mini["db"], "UPDATE passages SET id = 'renamed' WHERE id = 'mini_text:1-1'")


def tamper_delete_row(mini):
    edit_db(mini["db"], "DELETE FROM passages WHERE id = ?", (RIG + ":4-4",))


def tamper_delete_skipped_row(mini):
    edit_db(mini["db"], "DELETE FROM passages WHERE id = 'mini_ocr:1-1'")


def tamper_extra_row(mini):
    edit_db(mini["db"], "INSERT INTO passages SELECT 'extra:1-1', source_id, work, reference, line_start, "
            "line_end, partition, replace(record, 'mini_text:1-1', 'extra:1-1') FROM passages "
            "WHERE id = 'mini_text:1-1'")


def tamper_partition_column(mini):
    edit_db(mini["db"], "UPDATE passages SET partition = 'chunks_noncommercial.jsonl' WHERE id = 'mini_text:2-2'")


def tamper_partition_swap(mini):
    edit_db(mini["db"], "UPDATE passages SET partition = 'chunks_ocr.jsonl' WHERE id = 'mini_text:2-2'")


def tamper_hash(mini):
    meta = read_metadata(mini["db"])
    meta["input_sha256"]["chunks_text.jsonl"] = "0" * 64
    write_metadata(mini["db"], meta)


def tamper_counts(mini):
    meta = read_metadata(mini["db"])
    meta["partitions"]["chunks_text.jsonl"] += 1
    write_metadata(mini["db"], meta)


def tamper_total(mini):
    meta = read_metadata(mini["db"])
    meta["passages"] += 1
    write_metadata(mini["db"], meta)


@pytest.mark.parametrize("tamper", [
    tamper_partition, tamper_partition_append, tamper_source, tamper_manifest, tamper_record_text,
    tamper_record_field, tamper_row_id, tamper_delete_row, tamper_delete_skipped_row, tamper_extra_row,
    tamper_partition_column, tamper_partition_swap, tamper_hash, tamper_counts, tamper_total,
], ids=lambda f: f.__name__)
def test_tampering_fails_closed_with_value_error(mini, tamper):
    tamper(mini)
    before = snapshot(mini["tmp"])
    with pytest.raises(ValueError):
        population.populate(mini["db"], mini["root"])
    assert snapshot(mini["tmp"]) == before


def test_wrong_corpus_directory_fails_closed(mini, tmp_path):
    other = tmp_path / "other"
    write_corpus(other)
    manifest = json.loads((other / "manifest.json").read_text())
    manifest[0]["edition"] = "Different"
    (other / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError):
        population.populate(mini["db"], other)


def test_missing_corpus_files_fail_closed(mini):
    (mini["root"] / "chunks_text.jsonl").unlink()
    with pytest.raises((ValueError, OSError)):
        population.populate(mini["db"], mini["root"])
