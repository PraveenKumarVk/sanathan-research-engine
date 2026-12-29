"""Field Atlas duplicate-passage collapse and --reserve: fresh and cached runs over a miniature index and real line 9492."""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from research_engine import corpus as corpus_module
from research_engine.corpus import build_index, digest

ROOT = Path(__file__).resolve().parents[1]
BUNDLED = ROOT / "hindu_scriptures_v1"
REQUIRED = ["id", "source_id", "work", "collection", "translator", "edition", "language", "quality",
            "source_file", "source_url", "license", "reference", "reference_granularity", "content_type",
            "text", "text_sha256", "line_start", "line_end", "chunk_index", "word_count"]
SOURCES = {
    "mini_ov": ["Preface.", "   Fire causes smoke.", "Ash causes dust.", "Rain causes floods."],
    "mini_pron": ["Fire causes smoke.", "It causes haze.", "Wind causes dust."],
    "mini_none": ["Dawn breaks over the hills."],
}
LAYOUT = [("mini_ov", 1, 2), ("mini_ov", 2, 3), ("mini_ov", 4, 4), ("mini_pron", 1, 1), ("mini_pron", 2, 2),
          ("mini_pron", 3, 3), ("mini_none", 1, 1)]
A, B, C = "mini_ov:1-2", "mini_ov:2-3", "mini_ov:4-4"
Q1, Q2, Q3, N1 = "mini_pron:1-1", "mini_pron:2-2", "mini_pron:3-3", "mini_none:1-1"
FIRE = "Fire causes smoke."
V4_A, V4_B = "mahabharata_ganguli_v4:9468-9493", "mahabharata_ganguli_v4:9490-9516"
DRINK = "A gift of drink produces eternal happiness."
DRINK_A_ID = "c2284d519f659baefb0480683e0fae6cf3645eaf476ada04b15b26f2d3be3e48"
DRINK_B_ID = "013d4affee2f5077967351474c2c9a901786e8b43569cf11a07b9e6b0067a31b"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_corpus(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "sources").mkdir(exist_ok=True)
    manifest = []
    for source_id, lines in SOURCES.items():
        data = ("\n".join(lines) + "\n").encode("utf-8")
        (root / "sources" / (source_id + ".txt")).write_bytes(data)
        manifest.append(dict(
            source_id=source_id, work=source_id.replace("_", " ").title(), collection="Mini", translator="Test Translator",
            edition="Test Edition", language="en", source_url="https://example.invalid/" + source_id,
            license="Test license", quality="digital_transcription", source_file="sources/%s.txt" % source_id,
            content_type="translation", source_sha256=sha(data), source_line_count=len(lines)))
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (root / "schema.json").write_text(json.dumps({"type": "object", "required": REQUIRED}), encoding="utf-8")
    by_source = {item["source_id"]: item for item in manifest}
    partitions = {name: [] for name in corpus_module.PARTITIONS}
    for index, (source_id, start, end) in enumerate(LAYOUT, 1):
        item = by_source[source_id]
        text = "\n".join(SOURCES[source_id][start - 1:end]).strip()
        partitions["chunks_text.jsonl"].append(dict(
            id="%s:%d-%d" % (source_id, start, end), source_id=source_id, work=item["work"], collection="Mini",
            translator=item["translator"], edition=item["edition"], language="en", quality="digital_transcription",
            source_file=item["source_file"], source_url=item["source_url"], license=item["license"],
            reference="Section %d" % index, reference_granularity="section", content_type="translation", text=text,
            text_sha256=sha(text.encode()), line_start=start, line_end=end, chunk_index=index,
            word_count=len(text.split())))
    for name, items in partitions.items():
        (root / name).write_text("".join(json.dumps(row) + "\n" for row in items), encoding="utf-8")


def run(*args, stdin=None):
    env = dict(os.environ, PYTHONHASHSEED="random")
    return subprocess.run([sys.executable, "-m", "research_engine.field_atlas"] + [str(arg) for arg in args], cwd=ROOT,
                          input=None if stdin is None else stdin.encode("utf-8"), capture_output=True, env=env, timeout=300)


def parsed(proc):
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


def assert_clean_failure(proc):
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 2, (proc.returncode, err)
    assert proc.stdout == b""
    assert err.strip() and "Traceback" not in err and len(err.strip().splitlines()) <= 6


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def index_digest(index):
    return sha(json.dumps(index, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def vote(record, reviewer="Amy", school="Advaita", decision="confirm", rid=None):
    return dict(id=rid or record["id"], quote=record["quote"], reviewer=reviewer, school=school, decision=decision)


@pytest.fixture(scope="module")
def mini(tmp_path_factory):
    base = tmp_path_factory.mktemp("overlap")
    root, database = base / "corpus", base / "index.db"
    write_corpus(root)
    build_index(database, root)
    plain = run(database, "--corpus", root)
    result = parsed(plain)
    records = result["graph"]["records"]

    def find(source, quote):
        found = [r for r in records if r["passage_id"].startswith(source + ":") and r["quote"] == quote]
        assert len(found) == 1, (source, quote, [r["quote"] for r in records])
        return found[0]

    recs = dict(fire=find("mini_ov", FIRE), ash=find("mini_ov", "Ash causes dust."), rain=find("mini_ov", "Rain causes floods."),
                pfire=find("mini_pron", FIRE), it=find("mini_pron", "It causes haze."), wind=find("mini_pron", "Wind causes dust."))
    (base / "work").mkdir()
    return dict(base=base, root=root, db=database, work=base / "work", plain=plain, result=result, recs=recs,
                digest=index_digest(result["graph"]["index"]))


def args_for(mini, **files):
    args = [mini["db"], "--corpus", mini["root"]]
    for name, value in files.items():
        args += ["--" + name, value]
    return args


def reserve_file(mini, name, groups, digest_value=None):
    return write_json(mini["work"] / name, dict(index_sha256=digest_value or mini["digest"], groups=groups))


def votes_file(mini, name, votes):
    return write_json(mini["work"] / name, votes)


def prompted(proc):
    """IDs of the records the interview offered, in order (prompts end without newlines, so search the stream)."""
    return re.findall(r"Record ([0-9a-f]{64}) \(", proc.stderr.decode("utf-8"))


# ------------------------------------------------------------------ fresh run

def test_fresh_run_collapses_the_overlapping_duplicate_and_keeps_distinct_sources(mini):
    result, recs = mini["result"], mini["recs"]
    records = result["graph"]["records"]
    assert sorted(r["quote"] for r in records) == sorted([
        FIRE, "Ash causes dust.", "Rain causes floods.", FIRE, "It causes haze.", "Wind causes dust."])
    fire = recs["fire"]
    assert fire["passage_id"] == A and fire["start"] == len("Preface.\n   ")
    assert [(o["passage_id"], o["start"], o["end"]) for o in fire["occurrences"]] == [(A, 12, 30), (B, 0, 18)]
    assert fire["occurrences"][0]["id"] == fire["id"]
    assert all(set(o) == {"id", "passage_id", "start", "end"} for o in fire["occurrences"])
    alias = fire["occurrences"][1]["id"]
    assert alias != fire["id"] and alias not in {r["id"] for r in records}
    for key in ("ash", "rain", "pfire", "it", "wind"):
        assert "occurrences" not in recs[key], key
    assert recs["pfire"]["source_id"] == "mini_pron" and recs["pfire"]["id"] != fire["id"]


def test_fresh_coverage_counts_every_linked_eligible_passage_once(mini):
    graph = mini["result"]["graph"]
    assert sorted(graph["passages"]) == sorted([A, B, C, Q1, Q2, Q3, N1])
    assert graph["coverage"]["total"] == dict(eligible=7, matched=6, accepted=6, reviewed=0, confirmed=0,
                                              fraction=0.0, relations={})
    by_source = graph["coverage"]["by_source"]
    assert by_source["mini_ov"] == dict(eligible=3, matched=3, accepted=3, reviewed=0, confirmed=0, fraction=0.0, relations={})
    assert by_source["mini_none"]["matched"] == 0 and by_source["mini_none"]["eligible"] == 1
    assert graph["edges"] == [] and mini["result"]["votes"] == []


def test_cold_and_warm_cached_runs_match_the_fresh_run_byte_for_byte(mini, tmp_path):
    store = tmp_path / "field.db"
    cold = run(*args_for(mini, store=store))
    warm = run(*args_for(mini, store=store))
    assert cold.returncode == warm.returncode == 0
    assert cold.stdout == mini["plain"].stdout == warm.stdout
    assert store.is_file() and store.read_bytes()[:16] == b"SQLite format 3\x00"


def test_dashboard_keeps_access_to_every_duplicate_passage_and_is_deterministic(mini, tmp_path):
    first, second = tmp_path / "one.html", tmp_path / "two.html"
    store = tmp_path / "field.db"
    assert run(*args_for(mini, store=store)).returncode == 0
    assert run(*args_for(mini, store=store, html=first)).returncode == 0
    assert run(*args_for(mini, store=store, html=second)).returncode == 0
    assert first.read_bytes() == second.read_bytes()
    page = first.read_text(encoding="utf-8")
    alias = mini["recs"]["fire"]["occurrences"][1]
    assert A in page and B in page and alias["id"] in page and alias["passage_id"] == B


# ------------------------------------------------------------------ interview, edge, retained replay

def test_the_duplicate_is_one_queue_item_and_one_edge(mini, tmp_path):
    fire = mini["recs"]["fire"]
    proc = run(*args_for(mini), "--reviewer", "Amy", "--school", "Advaita", stdin="confirm\n" + "skip\n" * 8)
    result = parsed(proc)
    shown = prompted(proc)
    assert len(shown) == 6 and shown.count(fire["id"]) == 1 and shown[0] == fire["id"]
    assert [(v["id"], v["decision"]) for v in result["votes"]] == [(fire["id"], "confirm")]
    graph = result["graph"]
    assert [(e["original_id"], e["relation"]) for e in graph["edges"]] == [(fire["id"], "CAUSES")]
    assert graph["coverage"]["total"]["reviewed"] == 2 and graph["coverage"]["total"]["confirmed"] == 2
    assert graph["coverage"]["total"]["relations"] == {"CAUSES": 1}
    assert graph["coverage"]["by_source"]["mini_ov"]["confirmed"] == 2
    assert len(result["proofs"]) == 1 and result["proofs"][0]["steps"] == [graph["edges"][0]["id"]]


def test_a_legacy_vote_on_the_old_alias_id_is_replayed_on_the_representative(mini, tmp_path):
    fire = mini["recs"]["fire"]
    alias = fire["occurrences"][1]["id"]
    legacy = votes_file(mini, "alias.json", [vote(fire, rid=alias)])
    modern = votes_file(mini, "rep.json", [vote(fire)])
    aliased = parsed(run(*args_for(mini, votes=legacy)))
    direct = parsed(run(*args_for(mini, votes=modern)))
    record = next(r for r in aliased["graph"]["records"] if r["id"] == fire["id"])
    assert record["review_status"] == "confirmed" and record["school"] == "Advaita"
    assert [r["reviewer"] for r in record["reviews"]] == ["Amy"]
    assert aliased["graph"]["edges"] == direct["graph"]["edges"] and len(aliased["graph"]["edges"]) == 1
    assert aliased["graph"]["coverage"] == direct["graph"]["coverage"]
    assert [p["steps"] for p in aliased["proofs"]] == [p["steps"] for p in direct["proofs"]]
    assert len(aliased["votes"]) == 1 and aliased["votes"][0]["id"] in {alias, fire["id"]}
    assert aliased["votes"][0]["reviewer"] == "Amy"


def test_a_legacy_alias_vote_is_retained_through_the_store_and_replayed_warm(mini, tmp_path):
    fire = mini["recs"]["fire"]
    alias = fire["occurrences"][1]["id"]
    legacy = votes_file(mini, "alias-store.json", [vote(fire, rid=alias)])
    store = tmp_path / "field.db"
    cold = run(*args_for(mini, store=store, votes=legacy))
    warm = run(*args_for(mini, store=store))
    again = run(*args_for(mini, store=store, votes=legacy))
    assert cold.returncode == warm.returncode == again.returncode == 0
    assert cold.stdout == warm.stdout == again.stdout
    assert len(parsed(warm)["graph"]["edges"]) == 1


def test_distinct_reviewers_may_vote_through_the_representative_and_the_alias(mini):
    fire = mini["recs"]["fire"]
    alias = fire["occurrences"][1]["id"]
    both = votes_file(mini, "two-reviewers.json", [vote(fire, "Amy"), vote(fire, "Bob", rid=alias)])
    result = parsed(run(*args_for(mini, votes=both)))
    record = next(r for r in result["graph"]["records"] if r["id"] == fire["id"])
    assert sorted(r["reviewer"] for r in record["reviews"]) == ["Amy", "Bob"]
    assert record["review_status"] == "confirmed" and len(result["graph"]["edges"]) == 1


# ------------------------------------------------------------------ invalid collisions and rollback

def collisions(mini):
    fire = mini["recs"]["fire"]
    alias = fire["occurrences"][1]["id"]
    return {
        "conflicting-decisions": [vote(fire), vote(fire, decision="reject", rid=alias)],
        "reversed-order": [vote(fire, decision="reject", rid=alias), vote(fire)],
        "conflicting-schools": [vote(fire, "Amy", "Advaita"), vote(fire, "Bob", "Samkhya", rid=alias)],
        "quote-mismatch": [dict(vote(fire, rid=alias), quote="Fire causes smoke")],
    }


@pytest.mark.parametrize("name", ["conflicting-decisions", "reversed-order", "conflicting-schools", "quote-mismatch"])
def test_invalid_alias_collisions_fail_cleanly(mini, name):
    bad = votes_file(mini, "bad-%s.json" % name, collisions(mini)[name])
    assert_clean_failure(run(*args_for(mini, votes=bad)))


def test_a_vote_for_an_unknown_id_still_fails(mini):
    bad = votes_file(mini, "unknown.json", [vote(mini["recs"]["fire"], rid="0" * 64)])
    assert_clean_failure(run(*args_for(mini, votes=bad)))


def test_collision_rolls_back_the_store_and_the_dashboard(mini, tmp_path):
    fire = mini["recs"]["fire"]
    store, html = tmp_path / "field.db", tmp_path / "page.html"
    good = votes_file(mini, "good.json", [vote(fire, "Amy")])
    assert run(*args_for(mini, store=store, html=html, votes=good)).returncode == 0
    store_before, html_before = store.read_bytes(), html.read_bytes()

    bad = votes_file(mini, "rollback.json", collisions(mini)["conflicting-decisions"] + [vote(mini["recs"]["rain"], "Zed")])
    assert_clean_failure(run(*args_for(mini, store=store, html=html, votes=bad)))
    assert store.read_bytes() == store_before and html.read_bytes() == html_before

    fresh_store = tmp_path / "fresh.db"
    assert_clean_failure(run(*args_for(mini, store=fresh_store, votes=bad)))
    clean = run(*args_for(mini, store=fresh_store))
    assert clean.stdout == mini["plain"].stdout


# ------------------------------------------------------------------ reservations

def test_reserved_overlap_component_is_never_offered_to_the_interview(mini):
    reserve = reserve_file(mini, "ov.json", [[A, B]])
    proc = run(*args_for(mini, reserve=reserve), "--reviewer", "Amy", "--school", "Advaita", stdin="skip\n" * 10)
    result = parsed(proc)
    shown = prompted(proc)
    assert len(shown) == 4
    for key in ("fire", "ash"):
        assert mini["recs"][key]["id"] not in shown
    assert result["votes"] == []


@pytest.mark.parametrize("key, blocked", [("fire", True), ("ash", True), ("rain", False)])
def test_votes_in_reserved_passages_are_refused_even_without_packet_matches(mini, key, blocked):
    reserve = reserve_file(mini, "ov-votes.json", [[A, B]])
    votes = votes_file(mini, "vote-%s.json" % key, [vote(mini["recs"][key])])
    proc = run(*args_for(mini, reserve=reserve, votes=votes))
    if blocked:
        assert_clean_failure(proc)
    else:
        assert len(parsed(proc)["graph"]["edges"]) == 1


def test_a_legacy_alias_vote_in_a_reserved_component_is_refused(mini):
    fire = mini["recs"]["fire"]
    reserve = reserve_file(mini, "ov-alias.json", [[A, B]])
    votes = votes_file(mini, "alias-reserved.json", [vote(fire, rid=fire["occurrences"][1]["id"])])
    assert_clean_failure(run(*args_for(mini, reserve=reserve, votes=votes)))


def test_pronoun_successor_passages_are_reserved_with_their_antecedent(mini):
    reserve = reserve_file(mini, "pron.json", [[Q1]])
    proc = run(*args_for(mini, reserve=reserve), "--reviewer", "Amy", "--school", "Advaita", stdin="skip\n" * 10)
    parsed(proc)
    shown = prompted(proc)
    assert len(shown) == 4
    for key in ("pfire", "it"):
        assert mini["recs"][key]["id"] not in shown
    votes = votes_file(mini, "successor.json", [vote(mini["recs"]["it"])])
    assert_clean_failure(run(*args_for(mini, reserve=reserve, votes=votes)))
    free = votes_file(mini, "free.json", [vote(mini["recs"]["wind"])])
    assert len(parsed(run(*args_for(mini, reserve=reserve, votes=free)))["graph"]["edges"]) == 1


def test_reservation_with_no_matches_changes_nothing(mini):
    for name, groups in (("none.json", [[N1]]), ("empty.json", [])):
        proc = run(*args_for(mini, reserve=reserve_file(mini, name, groups)))
        assert proc.returncode == 0 and proc.stdout == mini["plain"].stdout


def test_empty_votes_file_and_no_reserve_match_the_plain_run(mini):
    empty = votes_file(mini, "empty-votes.json", [])
    assert run(*args_for(mini, votes=empty)).stdout == mini["plain"].stdout


def test_heldout_selection_is_unioned_with_reservations_and_expanded_across_overlaps(mini):
    recs = mini["recs"]
    heldout = write_json(mini["work"] / "heldout-fire.json", [recs["fire"]["id"]])
    # No --reserve: the held-out passage A pulls in the overlapping passage B.
    ash_vote = votes_file(mini, "ash-vote.json", [vote(recs["ash"])])
    assert_clean_failure(run(*args_for(mini, heldout=heldout, votes=ash_vote)))
    rain_vote = votes_file(mini, "rain-vote.json", [vote(recs["rain"])])
    assert parsed(run(*args_for(mini, heldout=heldout, votes=rain_vote)))["graph"]["edges"]

    union = write_json(mini["work"] / "heldout-rain.json", [recs["rain"]["id"]])
    reserve = reserve_file(mini, "union.json", [[A, B]])
    proc = run(*args_for(mini, heldout=union, reserve=reserve), "--reviewer", "Amy", "--school", "Advaita",
               stdin="skip\n" * 10)
    result = parsed(proc)
    assert len(prompted(proc)) == 3 and result["evaluation"]["packet"][0]["id"] == recs["rain"]["id"]


@pytest.mark.parametrize("name, groups", [
    ("partial", [[A]]), ("superset", [[A, B, C]]), ("other-component", [[B]]), ("unknown", [["mini_ov:9-9"]]),
    ("duplicate-group", [[A, B], [A, B]]), ("repeated-id", [[A, A, B]]), ("overlapping-groups", [[A, B], [B]]),
    ("empty-group", [[]]), ("not-lists", [A]), ("string", A), ("mapping", {"a": [A]}),
    ("non-string", [[A, 1]]), ("ineligible-null", [[None]]),
])
def test_partial_unknown_duplicate_or_malformed_groups_are_rejected(mini, name, groups):
    assert_clean_failure(run(*args_for(mini, reserve=reserve_file(mini, "bad-%s.json" % name, groups))))


def test_digest_mismatch_and_schema_errors_are_rejected(mini):
    wrong = reserve_file(mini, "wrong-digest.json", [[A, B]], digest_value="0" * 64)
    assert_clean_failure(run(*args_for(mini, reserve=wrong)))
    loose = sha(json.dumps(mini["result"]["graph"]["index"]).encode())
    assert loose != mini["digest"]
    assert_clean_failure(run(*args_for(mini, reserve=reserve_file(mini, "loose-digest.json", [[A, B]], digest_value=loose))))
    for name, value in (("list.json", []), ("no-groups.json", dict(index_sha256=mini["digest"])),
                        ("no-digest.json", dict(groups=[])), ("digest-type.json", dict(index_sha256=7, groups=[])),
                        ("null.json", None)):
        assert_clean_failure(run(*args_for(mini, reserve=write_json(mini["work"] / name, value))))
    broken = mini["work"] / "broken.json"
    broken.write_text("{nope", encoding="utf-8")
    assert_clean_failure(run(*args_for(mini, reserve=broken)))
    assert_clean_failure(run(*args_for(mini, reserve=mini["work"] / "does-not-exist.json")))


def test_reserve_file_is_protected_from_output_aliases_and_never_modified(mini, tmp_path):
    reserve = reserve_file(mini, "protected.json", [[A, B]])
    before = reserve.read_bytes()
    assert_clean_failure(run(*args_for(mini, reserve=reserve, store=reserve)))
    assert_clean_failure(run(*args_for(mini, reserve=reserve, html=reserve)))
    assert reserve.read_bytes() == before
    ok = run(*args_for(mini, reserve=reserve, store=tmp_path / "s.db", html=tmp_path / "p.html"))
    assert ok.returncode == 0 and reserve.read_bytes() == before


def test_reserved_store_runs_are_stable_cold_and_warm(mini, tmp_path):
    reserve = reserve_file(mini, "stable.json", [[A, B]])
    store = tmp_path / "field.db"
    plain = run(*args_for(mini, reserve=reserve))
    cold = run(*args_for(mini, reserve=reserve, store=store))
    warm = run(*args_for(mini, reserve=reserve, store=store))
    assert plain.stdout == cold.stdout == warm.stdout and plain.returncode == 0


# ------------------------------------------------------------------ real Ganguli v4 line 9492

@pytest.fixture(scope="module")
def real(tmp_path_factory):
    base = tmp_path_factory.mktemp("real")
    database = base / "corpus.db"
    build = subprocess.run([sys.executable, "-m", "research_engine", "build", str(database), "--corpus", str(BUNDLED)],
                           cwd=ROOT, capture_output=True, timeout=300)
    assert build.returncode == 0, build.stderr
    args = [database, "--corpus", BUNDLED]
    fresh = run(*args)
    store = base / "field.db"
    cold = run(*args, "--store", store)
    warm = run(*args, "--store", store)
    assert fresh.returncode == cold.returncode == warm.returncode == 0
    return dict(fresh=fresh, cold=cold, warm=warm, result=json.loads(fresh.stdout.decode("utf-8")))


def test_real_line_9492_is_one_record_with_both_passage_links(real):
    records = [r for r in real["result"]["graph"]["records"]
               if r["source_id"] == "mahabharata_ganguli_v4" and r["quote"] == DRINK]
    assert len(records) == 1
    [record] = records
    assert (record["id"], record["passage_id"]) == (DRINK_A_ID, V4_A)
    assert record["occurrences"] == [
        dict(id=DRINK_A_ID, passage_id=V4_A, start=1719, end=1762),
        dict(id=DRINK_B_ID, passage_id=V4_B, start=174, end=217)]
    assert (record["subject"], record["relation"], record["object"]) == ("A gift of drink", "CAUSES", "eternal happiness")
    graph = real["result"]["graph"]
    assert V4_A in graph["passages"] and V4_B in graph["passages"]
    assert DRINK_B_ID not in {r["id"] for r in graph["records"]}


def test_real_cached_runs_equal_the_fresh_run_byte_for_byte(real):
    assert real["fresh"].stdout == real["cold"].stdout == real["warm"].stdout


def test_real_occurrence_lists_are_consistent_for_every_collapsed_record(real):
    graph = real["result"]["graph"]
    collapsed = [r for r in graph["records"] if "occurrences" in r]
    assert collapsed
    seen = set()
    for record in collapsed:
        occurrences = record["occurrences"]
        assert len(occurrences) >= 2
        assert occurrences == sorted(occurrences, key=lambda o: (o["passage_id"], o["id"]))
        assert (occurrences[0]["id"], occurrences[0]["passage_id"]) == (record["id"], record["passage_id"])
        assert (occurrences[0]["start"], occurrences[0]["end"]) == (record["start"], record["end"])
        for item in occurrences:
            assert item["passage_id"] in graph["passages"]
            text = graph["passages"][item["passage_id"]]["text"]
            assert text[item["start"]:item["end"]] == record["quote"]
            assert item["id"] not in seen
            seen.add(item["id"])


def test_real_line_9492_is_one_interview_item_one_edge_and_counts_both_passages(real):
    from research_engine import adjudication, fieldwork, interview, occurrences, reach, traces
    from research_engine.verify import Verifier

    raw = (BUNDLED / "manifest.json").read_bytes()
    verifier = Verifier(BUNDLED, {"input_sha256": {"manifest.json": digest(raw)}})
    wanted = {V4_A: None, V4_B: None}
    with (BUNDLED / "chunks_text.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["id"] in wanted:
                wanted[row["id"]] = dict(row, partition="chunks_text.jsonl", quality_flags=[])
    passages = wanted
    extracted = [r for pid in sorted(passages) for r in fieldwork.extract(passages[pid], verifier)]
    assert len(extracted) == 2
    records = occurrences.collapse(extracted, passages, verifier)
    assert [(r["id"], len(r["occurrences"])) for r in records] == [(DRINK_A_ID, 2)]

    out = io.StringIO()
    votes = interview.review(adjudication.apply(records, []), passages, [], "Amy", "Advaita", io.StringIO("confirm\nconfirm\n"), out)
    assert re.findall(r"Record ([0-9a-f]{64}) \(", out.getvalue()) == [DRINK_A_ID] and [v["id"] for v in votes] == [DRINK_A_ID]
    applied = adjudication.apply(records, votes)
    measured = reach.measure(passages, applied, 2)
    assert len(measured["edges"]) == 1
    assert measured["coverage"]["total"] == dict(eligible=2, matched=2, accepted=2, reviewed=2, confirmed=2,
                                                 fraction=1.0, relations={"CAUSES": 1})
    proofs = traces.trace(measured["edges"], applied)
    assert len(proofs) == 1 and proofs[0]["steps"] == [measured["edges"][0]["id"]]
    assert len(proofs[0]["evidence"]) == 1
