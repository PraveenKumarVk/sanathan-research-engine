"""End-to-end tests for research_engine.field_atlas: subprocess CLI over a temporary genuine index."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from research_engine import clause, fieldwork, speech
from research_engine import corpus as corpus_module
from research_engine.corpus import DEFAULT_CORPUS, build_index, digest
from research_engine.verify import Verifier

ROOT = Path(__file__).resolve().parents[1]
VEDA, PLAIN, DUP = "mini_veda", "mini_plain", "mini_dup"
REQUIRED = ["id", "source_id", "work", "collection", "translator", "edition", "language", "quality",
            "source_file", "source_url", "license", "reference", "reference_granularity", "content_type",
            "text", "text_sha256", "line_start", "line_end", "chunk_index", "word_count"]
KRSNA = "Kṛṣṇa"
SIVA = "Śiva"
SOURCES = {
    VEDA: dict(lines=["Krishna is later than Atman.", SIVA + " is later than " + KRSNA + ".",
                      "Fire causes smoke.", "Fire does not cause smoke.", "Rain possibly causes floods.",
                      "Wind causes dust. Dust causes haze."],
               quality="digital_transcription", content_type="translation", partition="chunks_text.jsonl"),
    PLAIN: dict(lines=["Dawn breaks over the hills."], quality="digital_transcription",
                content_type="translation", partition="chunks_text.jsonl"),
    DUP: dict(lines=["Dew causes mist.", "Dew causes mist."], quality="digital_transcription",
              content_type="translation", partition="chunks_text.jsonl"),
    "mini_commentary": dict(lines=["Water causes steam."], quality="digital_transcription",
                            content_type="translation_with_commentary", partition="chunks_text.jsonl"),
    "mini_ocr": dict(lines=["Soil causes crops."], quality="ocr_unverified", content_type="translation",
                     partition="chunks_ocr.jsonl"),
}
LAYOUT = [(VEDA, n, "1.%d" % n, "verse") for n in range(1, 7)] + [
    (PLAIN, 1, "Chapter 1", "chapter"), (DUP, 1, "9.9", "verse"), (DUP, 2, "9.9", "verse"),
    ("mini_commentary", 1, "Chapter 1", "chapter"), ("mini_ocr", 1, "Page 1", "page")]
ELIGIBLE = [VEDA + ":%d-%d" % (n, n) for n in range(1, 7)] + [PLAIN + ":1-1"]
SKIPPED = [DUP + ":1-1", DUP + ":2-2", "mini_commentary:1-1", "mini_ocr:1-1"]
P1, P2, P3, P4, P5, P6 = (VEDA + ":%d-%d" % (n, n) for n in range(1, 7))
WIND_TEXT = "Wind causes dust. Dust causes haze."


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_corpus(root):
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
            content_type=spec["content_type"], source_sha256=sha(data), source_line_count=len(spec["lines"])))
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (root / "schema.json").write_text(json.dumps({"type": "object", "required": REQUIRED}), encoding="utf-8")
    by_source = {m["source_id"]: m for m in manifest}
    partitions = {name: [] for name in corpus_module.PARTITIONS}
    for index, (source_id, line, reference, granularity) in enumerate(LAYOUT, 1):
        m, spec = by_source[source_id], SOURCES[source_id]
        text = spec["lines"][line - 1].strip()
        partitions[spec["partition"]].append(dict(
            id="%s:%d-%d" % (source_id, line, line), source_id=source_id, work=m["work"],
            collection=m["collection"], translator=m["translator"], edition=m["edition"], language="en",
            quality=m["quality"], source_file=m["source_file"], source_url=m["source_url"],
            license=m["license"], reference=reference, reference_granularity=granularity,
            content_type=m["content_type"], text=text, text_sha256=sha(text.encode()), line_start=line,
            line_end=line, chunk_index=index, word_count=len(text.split())))
    for name, items in partitions.items():
        (root / name).write_text("".join(json.dumps(r) + "\n" for r in items), encoding="utf-8")


def make_corpus(base):
    root, database = base / "corpus", base / "index.db"
    write_corpus(root)
    build_index(database, root, include_ocr=True)
    return root, database


def run(*args, stdin=None, cwd=ROOT):
    env = dict(os.environ, PYTHONHASHSEED="random")
    return subprocess.run([sys.executable, "-m", "research_engine.field_atlas"] + [str(a) for a in args],
                          cwd=cwd, input=None if stdin is None else stdin.encode("utf-8"),
                          capture_output=True, env=env, timeout=180)


def assert_sorted_keys(text):
    def hook(pairs):
        keys = [k for k, _ in pairs]
        assert keys == sorted(keys), keys
        return dict(pairs)
    return json.loads(text, object_pairs_hook=hook)


def parsed(proc):
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return assert_sorted_keys(proc.stdout.decode("utf-8"))


def assert_clean_failure(proc):
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 2, (proc.returncode, err)
    assert proc.stdout == b""
    assert err.strip() and "Traceback" not in err and len(err.strip().splitlines()) <= 6


def snapshot(base):
    return {str(p.relative_to(base)): (p.read_bytes() if p.is_file() else None)
            for p in sorted(Path(base).rglob("*")) if not p.is_symlink()}


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def change_id(rid, subject, relation, obj):
    return sha(json.dumps([rid, subject, relation, obj], ensure_ascii=False,
                          separators=(",", ":")).encode("utf-8"))


def vote(record, reviewer="Amy", school="Advaita", decision="confirm", **extra):
    return dict(id=record["id"], quote=record["quote"], reviewer=reviewer, school=school, decision=decision,
                **extra)


def frozen(world):
    """Bytes of every input the CLI could conceivably touch: the index and the whole corpus tree."""
    return dict(snapshot(world["root"]), index=world["db"].read_bytes())


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("field")
    root, database = make_corpus(base)
    work = base / "work"
    work.mkdir()
    plain = run(database, "--corpus", root)
    result = parsed(plain)
    records = result["graph"]["records"]

    def find(pid, quote=None, decision=None):
        found = [r for r in records if r["passage_id"] == pid and (quote is None or r["quote"] == quote)
                 and (decision is None or r["decision"] == decision)]
        assert len(found) == 1, (pid, quote, decision)
        return found[0]

    recs = dict(krishna=find(P1), siva=find(P2), fire=find(P3), notfire=find(P4), rain=find(P5),
                wind=find(P6, "Wind causes dust."), dust=find(P6, "Dust causes haze."))
    world = dict(base=base, root=root, db=database, work=work, plain=plain, result=result, recs=recs)
    world["snapshot"] = frozen(world)
    return world


def args_for(world, **files):
    args = [world["db"], "--corpus", world["root"]]
    for name, value in files.items():
        args += ["--" + name, value]
    return args


def votes_file(world, name, votes):
    return write_json(world["work"] / name, votes)


def amy_votes(world):
    r = world["recs"]
    return [vote(r["krishna"]), vote(r["siva"]), vote(r["fire"])]


# ---------------------------------------------------------------------- plain run

def test_plain_run_prints_exact_top_level_keys_and_replaces_baseline_records(world):
    proc, result = world["plain"], world["result"]
    assert proc.stderr == b""
    assert set(result) == {"graph", "votes", "proofs", "hypotheses", "evaluation"}
    assert (result["votes"], result["proofs"], result["hypotheses"], result["evaluation"]) == ([], [], [], None)
    graph = result["graph"]
    assert {"index", "passages", "records", "edges", "coverage"} <= set(graph)
    assert graph["edges"] == []
    assert sorted(graph["passages"]) == sorted(ELIGIBLE)
    assert [(r["passage_id"], r["quote"], r["decision"]) for r in graph["records"]] == [
        (P1, "Krishna is later than Atman.", "accept"), (P2, SIVA + " is later than " + KRSNA + ".", "accept"),
        (P3, "Fire causes smoke.", "accept"), (P4, "Fire does not cause smoke.", "reject"),
        (P5, "Rain possibly causes floods.", "defer"), (P6, "Wind causes dust.", "accept"),
        (P6, "Dust causes haze.", "accept")]
    assert {r["rule_id"] for r in graph["records"]} == {"clause-v1"}
    assert all(r["review_status"] == "unreviewed" and r["reviews"] == [] for r in graph["records"])
    first, second = graph["records"][:2]
    assert (first["subject"], first["relation"], first["object"]) == ("Atman", "PRECEDES", "Krishna")
    assert (second["subject"], second["object"]) == (KRSNA, SIVA)
    assert graph["records"][4]["modality"] == "uncertain" and graph["records"][3]["polarity"] == "negative"
    for record in graph["records"]:
        text = graph["passages"][record["passage_id"]]["text"]
        assert text[record["start"]:record["end"]] == record["quote"]


def test_plain_run_coverage_counts_skipped_material_and_eligible_denominators(world):
    coverage = world["result"]["graph"]["coverage"]
    assert (coverage["scanned"], coverage["skipped"]) == (11, 4)
    assert coverage["total"] == dict(eligible=7, matched=6, accepted=4, reviewed=0, confirmed=0, fraction=0.0,
                                     relations={})
    assert set(coverage["by_source"]) == {VEDA, PLAIN}
    assert coverage["by_source"][PLAIN] == dict(eligible=1, matched=0, accepted=0, reviewed=0, confirmed=0,
                                                fraction=0.0, relations={})
    assert coverage["by_source"][VEDA]["eligible"] == 6 and coverage["by_source"][VEDA]["matched"] == 6
    assert not set(SKIPPED) & set(world["result"]["graph"]["passages"])


def test_output_is_utf8_with_raw_characters_and_sorted_keys(world):
    assert KRSNA.encode("utf-8") in world["plain"].stdout and b"\\u1e5b" not in world["plain"].stdout
    assert world["plain"].stdout.endswith(b"\n")


def test_reviewer_free_runs_ignore_stdin_and_never_write_inputs(world):
    proc = run(*args_for(world), stdin="confirm\nconfirm\n")
    assert proc.stdout == world["plain"].stdout and proc.stderr == b""
    assert frozen(world) == world["snapshot"]


def test_module_entry_is_byte_deterministic_across_hash_seeds(world):
    again = run(*args_for(world))
    assert again.stdout == world["plain"].stdout


# ---------------------------------------------------------------------- votes and proofs

def test_votes_confirm_edges_and_two_hop_proof_through_sanskrit_variants(world):
    votes = amy_votes(world)
    result = parsed(run(*args_for(world, votes=votes_file(world, "votes.json", votes))))
    r = world["recs"]
    assert result["votes"] == votes
    edges = result["graph"]["edges"]
    assert edges == [
        dict(id=r["krishna"]["id"], relation="PRECEDES", original_id=r["krishna"]["id"], source_id=VEDA,
             passage_id=P1, school="Advaita", review_status="confirmed", subject="entity:atman",
             object="entity:krishna"),
        dict(id=r["siva"]["id"], relation="PRECEDES", original_id=r["siva"]["id"], source_id=VEDA,
             passage_id=P2, school="Advaita", review_status="confirmed", subject="entity:krishna",
             object="entity:shiva"),
        dict(id=r["fire"]["id"], relation="CAUSES", original_id=r["fire"]["id"], source_id=VEDA,
             passage_id=P3, school="Advaita", review_status="confirmed", subject="entity:fire",
             object="entity:smoke")]
    assert [x["review_status"] for x in result["graph"]["records"]].count("confirmed") == 3
    proofs = result["proofs"]
    assert len(proofs) == 4 and sorted(len(p["steps"]) for p in proofs) == [1, 1, 1, 2]
    [chain] = [p for p in proofs if len(p["steps"]) == 2]
    assert (chain["source_id"], chain["school"], chain["subject"], chain["relation"], chain["object"]) == (
        VEDA, "Advaita", "entity:atman", "PRECEDES", "entity:shiva")
    assert chain["steps"] == [r["krishna"]["id"], r["siva"]["id"]] and chain["passages"] == [P1, P2]
    assert chain["evidence"] == [
        dict(original_id=r["krishna"]["id"], quote="Krishna is later than Atman.", reference="1.1", speaker=None,
             reviews=[votes[0]], effective=dict(id=r["krishna"]["id"], subject="Atman", relation="PRECEDES",
                                                object="Krishna")),
        dict(original_id=r["siva"]["id"], quote=SIVA + " is later than " + KRSNA + ".", reference="1.2",
             speaker=None, reviews=[votes[1]],
             effective=dict(id=r["siva"]["id"], subject=KRSNA, relation="PRECEDES", object=SIVA))]
    for proof in proofs:
        assert [e["original_id"] for e in proof["evidence"]] == proof["steps"]


def test_coverage_reflects_reviews_and_confirmed_edges(world):
    result = parsed(run(*args_for(world, votes=votes_file(world, "votes.json", amy_votes(world)))))
    coverage = result["graph"]["coverage"]
    assert coverage["total"]["eligible"] == 7 and coverage["total"]["matched"] == 6
    assert (coverage["total"]["accepted"], coverage["total"]["reviewed"], coverage["total"]["confirmed"]) == (4, 3, 3)
    assert coverage["total"]["fraction"] == pytest.approx(3 / 7)
    assert coverage["total"]["relations"] == {"PRECEDES": 2, "CAUSES": 1}
    assert coverage["by_source"][VEDA] == dict(eligible=6, matched=6, accepted=4, reviewed=3, confirmed=3,
                                               fraction=0.5, relations={"PRECEDES": 2, "CAUSES": 1})
    assert coverage["by_source"][PLAIN]["fraction"] == 0.0


def test_hypotheses_attach_contrary_textual_leads_without_changing_status(world):
    result = parsed(run(*args_for(world, votes=votes_file(world, "votes.json", amy_votes(world)))))
    r = world["recs"]
    hypotheses = result["hypotheses"]
    assert [(h["lead"]["subject"], h["lead"]["relation"], h["lead"]["object"]) for h in hypotheses] == [
        ("entity:atman", "PRECEDES", "entity:shiva"), ("entity:atman", "PRECEDES", "entity:krishna"),
        ("entity:fire", "CAUSES", "entity:smoke"), ("entity:krishna", "PRECEDES", "entity:shiva")]
    assert all(set(h) == {"lead", "assessment", "negative_leads"} for h in hypotheses)
    assert [h["negative_leads"] for h in hypotheses] == [[], [], [r["notfire"]["id"]], []]
    assert [h["assessment"]["status"] for h in hypotheses] == ["supported"] * 4
    assert hypotheses[0]["lead"]["question"] == (
        "What evidence challenges entity:atman PRECEDES entity:shiva in mini_veda (Advaita)?")
    [chain] = [p for p in result["proofs"] if len(p["steps"]) == 2]
    assert hypotheses[0]["assessment"]["support"] == [chain]
    assert hypotheses[2]["assessment"]["support"] == [p for p in result["proofs"] if p["object"] == "entity:smoke"]
    # The contrary record is only a lead; it is not reviewed and creates no edge or alternative.
    assert hypotheses[2]["assessment"]["alternatives"] == []
    assert all(e["original_id"] != r["notfire"]["id"] for e in result["graph"]["edges"])


def test_correction_votes_change_the_effective_edge_and_direction_of_leads(world):
    r = world["recs"]
    fix = vote(r["fire"], correction=dict(subject="smoke", relation="CAUSES", object="Fire"))
    result = parsed(run(*args_for(world, votes=votes_file(world, "fix.json", [fix]))))
    [edge] = result["graph"]["edges"]
    assert edge == dict(id=change_id(r["fire"]["id"], "smoke", "CAUSES", "Fire"), relation="CAUSES",
                        original_id=r["fire"]["id"], source_id=VEDA, passage_id=P3, school="Advaita",
                        review_status="confirmed", subject="entity:smoke", object="entity:fire")
    [proof] = result["proofs"]
    assert proof["steps"] == [edge["id"]] and proof["evidence"][0]["reviews"] == [fix]
    assert proof["evidence"][0]["effective"]["id"] == edge["id"]
    assert proof["evidence"][0]["original_id"] == r["fire"]["id"]
    [hypothesis] = result["hypotheses"]
    assert (hypothesis["lead"]["subject"], hypothesis["lead"]["object"]) == ("entity:smoke", "entity:fire")
    assert hypothesis["negative_leads"] == []          # the textual denial is for Fire -> smoke
    record = next(x for x in result["graph"]["records"] if x["id"] == r["fire"]["id"])
    assert (record["subject"], record["object"]) == ("Fire", "smoke") and record["review_status"] == "confirmed"


def test_rejected_and_disputed_reviews_create_no_edges(world):
    r = world["recs"]
    votes = [vote(r["fire"], "Amy"), vote(r["fire"], "Bo", decision="reject"),
             vote(r["krishna"], "Amy", decision="reject")]
    result = parsed(run(*args_for(world, votes=votes_file(world, "mixed.json", votes))))
    statuses = {x["id"]: x["review_status"] for x in result["graph"]["records"]}
    assert (statuses[r["fire"]["id"]], statuses[r["krishna"]["id"]]) == ("disputed", "rejected")
    assert result["graph"]["edges"] == [] and result["proofs"] == [] and result["hypotheses"] == []
    assert result["graph"]["coverage"]["total"]["reviewed"] == 2 and result["graph"]["coverage"]["total"]["confirmed"] == 0
    assert result["votes"] == votes


# ---------------------------------------------------------------------- interactive review

SCRIPT = "confirm\nreject\ncorrect\nsmoke\nCAUSES\nFire\nquit\n"


def interactive(world, script=SCRIPT, *extra):
    return run(*args_for(world), "--reviewer", "Bo", "--school", "Madhva", *extra, stdin=script)


def test_interactive_review_uses_stderr_and_returns_standard_votes(world):
    r = world["recs"]
    proc = interactive(world)
    result = parsed(proc)
    expected = [vote(r["krishna"], "Bo", "Madhva"), vote(r["siva"], "Bo", "Madhva", decision="reject"),
                vote(r["fire"], "Bo", "Madhva", correction=dict(subject="smoke", relation="CAUSES", object="Fire"))]
    assert result["votes"] == expected
    prompts = proc.stderr.decode("utf-8")
    for needle in ("Krishna is later than Atman.", SIVA + " is later than " + KRSNA + ".", "Fire causes smoke.",
                   WIND_TEXT, r["krishna"]["id"], "1.1", VEDA):
        assert needle in prompts
    assert "Traceback" not in prompts
    statuses = {x["id"]: x["review_status"] for x in result["graph"]["records"]}
    assert (statuses[r["krishna"]["id"]], statuses[r["siva"]["id"]], statuses[r["fire"]["id"]]) == (
        "confirmed", "rejected", "confirmed")
    edges = {e["original_id"]: e for e in result["graph"]["edges"]}
    assert set(edges) == {r["krishna"]["id"], r["fire"]["id"]}
    assert edges[r["fire"]["id"]]["id"] == change_id(r["fire"]["id"], "smoke", "CAUSES", "Fire")
    assert edges[r["krishna"]["id"]]["school"] == "Madhva"
    assert frozen(world) == world["snapshot"]


def test_saved_votes_replay_deterministically_without_interaction(world):
    first = interactive(world)
    again = interactive(world)
    assert first.stdout == again.stdout
    saved = votes_file(world, "saved.json", json.loads(first.stdout)["votes"])
    replay = run(*args_for(world, votes=saved))
    assert replay.returncode == 0 and replay.stdout == first.stdout and replay.stderr == b""


def test_replaying_the_same_reviewer_skips_what_was_already_voted(world):
    r = world["recs"]
    prior = [vote(r["krishna"], "Bo", "Madhva")]
    proc = run(*args_for(world, votes=votes_file(world, "prior.json", prior)), "--reviewer", " Bo ",
               "--school", "Madhva", stdin="confirm\nquit\n")
    result = parsed(proc)
    assert result["votes"][0] == prior[0] and len(result["votes"]) == 2
    assert result["votes"][1]["id"] == r["siva"]["id"] and result["votes"][1]["decision"] == "confirm"
    assert "Krishna is later than Atman." not in proc.stderr.decode("utf-8")


def test_other_reviewers_votes_do_not_hide_records(world):
    r = world["recs"]
    prior = [vote(r["krishna"], "Amy", "Madhva")]
    proc = run(*args_for(world, votes=votes_file(world, "other.json", prior)), "--reviewer", "Bo",
               "--school", "Madhva", stdin="reject\nquit\n")
    result = parsed(proc)
    assert [v["reviewer"] for v in result["votes"]] == ["Amy", "Bo"] and result["votes"][1]["id"] == r["krishna"]["id"]
    assert next(x for x in result["graph"]["records"] if x["id"] == r["krishna"]["id"])["review_status"] == "disputed"


@pytest.mark.parametrize("script,count", [("", 0), ("quit\n", 0), ("skip\nskip\nskip\nskip\nskip\n", 0),
                                          ("bogus\n", 0), ("bogus\nconfirm\n", 1), ("correct\nsmoke\n", 0),
                                          ("confirm\nconfirm\nconfirm\nconfirm\nconfirm\nconfirm\nconfirm\n", 5)])
def test_scripted_sessions_end_cleanly(world, script, count):
    result = parsed(interactive(world, script))
    assert len(result["votes"]) == count
    assert all(v["reviewer"] == "Bo" and v["school"] == "Madhva" for v in result["votes"])


def test_invalid_correction_is_retried_not_fatal(world):
    r = world["recs"]
    result = parsed(interactive(world, "correct\nwater\nCAUSES\nFire\nreject\nquit\n"))
    assert result["votes"] == [vote(r["krishna"], "Bo", "Madhva", decision="reject")]


def test_conflicting_school_for_a_voted_record_is_retried_until_eof(world):
    r = world["recs"]
    prior = [vote(r["krishna"], "Amy", "Advaita")]
    proc = run(*args_for(world, votes=votes_file(world, "school.json", prior)), "--reviewer", "Bo",
               "--school", "Madhva", stdin="confirm\n")
    assert parsed(proc)["votes"] == prior


# ---------------------------------------------------------------------- held-out isolation and evaluation

def heldout_file(world, ids=None):
    return write_json(world["work"] / "heldout.json", ids or [world["recs"]["wind"]["id"]])


def rating_rows(world, labels=("valid", "valid"), reviewers=("Cy", "Di")):
    return [dict(id=world["recs"]["wind"]["id"], reviewer=reviewer, label=label, note="clear in source")
            for reviewer, label in zip(reviewers, labels)]


def test_heldout_prints_blind_packet_and_null_scores_without_ratings(world):
    r = world["recs"]
    result = parsed(run(*args_for(world, heldout=heldout_file(world))))
    assert result["evaluation"] == dict(packet=[dict(
        id=r["wind"]["id"], quote="Wind causes dust.", source_id=VEDA, passage_id=P6, reference="1.6",
        edition="Test Edition", attribution="Test Translator", subject="Wind", relation="CAUSES",
        object="dust")], overall=None, by_relation=None)


def test_ratings_are_scored_overall_and_by_relation(world):
    ratings = write_json(world["work"] / "ratings.json", rating_rows(world))
    result = parsed(run(*args_for(world, heldout=heldout_file(world), ratings=ratings)))
    score = dict(total=1, agreements=1, excluded=0, tp=1, fp=0, fn=0, precision=1.0, recall=1.0)
    assert result["evaluation"]["overall"] == score and result["evaluation"]["by_relation"] == {"CAUSES": score}
    disagreement = write_json(world["work"] / "ratings2.json", rating_rows(world, ("valid", "invalid")))
    result = parsed(run(*args_for(world, heldout=heldout_file(world), ratings=disagreement)))
    assert result["evaluation"]["overall"]["excluded"] == 1 and result["evaluation"]["overall"]["precision"] is None


def test_heldout_passages_are_excluded_from_the_interview_and_never_reviewed(world):
    r = world["recs"]
    proc = interactive(world, "confirm\n" * 6, "--heldout", heldout_file(world))
    result = parsed(proc)
    assert [v["id"] for v in result["votes"]] == [r["krishna"]["id"], r["siva"]["id"], r["fire"]["id"]]
    shown = proc.stderr.decode("utf-8")
    assert "Wind causes dust" not in shown and "Dust causes haze" not in shown and "Fire causes smoke." in shown
    held = {x["id"]: x for x in result["graph"]["records"] if x["passage_id"] == P6}
    assert set(held) == {r["wind"]["id"], r["dust"]["id"]}
    assert all(x["reviews"] == [] and x["review_status"] == "unreviewed" for x in held.values())
    assert [i["id"] for i in result["evaluation"]["packet"]] == [r["wind"]["id"]]


def test_heldout_validation_runs_before_prompting(world):
    r = world["recs"]
    for reviewed in ("wind", "dust"):         # the selected record itself, or a sibling in its passage
        votes = votes_file(world, "bad.json", [vote(r[reviewed])])
        proc = run(*args_for(world, votes=votes, heldout=heldout_file(world)), "--reviewer", "Bo",
                   "--school", "Madhva", stdin="confirm\n")
        assert_clean_failure(proc)
        assert "Krishna is later than Atman." not in proc.stderr.decode("utf-8")


def test_reviews_in_other_passages_do_not_block_heldout(world):
    votes = votes_file(world, "ok.json", amy_votes(world))
    result = parsed(run(*args_for(world, votes=votes, heldout=heldout_file(world))))
    assert [i["id"] for i in result["evaluation"]["packet"]] == [world["recs"]["wind"]["id"]]
    assert len(result["graph"]["edges"]) == 3


def test_evaluation_uses_final_records_after_interview(world):
    r = world["recs"]
    ratings = write_json(world["work"] / "ratings.json", rating_rows(world))
    proc = interactive(world, "confirm\nquit\n", "--heldout", heldout_file(world), "--ratings", ratings)
    result = parsed(proc)
    assert [v["id"] for v in result["votes"]] == [r["krishna"]["id"]]
    assert result["evaluation"]["overall"]["tp"] == 1


# ---------------------------------------------------------------------- invalid options, files and reviews

def test_argument_errors_exit_2_without_output(world):
    for args in ([], ["--corpus", world["root"]], [world["db"], "--unknown"], [world["db"], "--votes"],
                 [world["db"], "--queries", world["work"] / "q.json"], [world["db"], "--html", "x.html"],
                 [world["db"], world["db"]]):
        proc = run(*args)
        assert proc.returncode == 2 and proc.stdout == b"" and proc.stderr.strip()


@pytest.mark.parametrize("flags", [["--reviewer", "Bo"], ["--school", "Madhva"], ["--reviewer", "", "--school", "Madhva"],
                                   ["--reviewer", "Bo", "--school", "  "], ["--reviewer", " ", "--school", " "]])
def test_reviewer_and_school_must_be_paired_and_nonblank(world, flags):
    assert_clean_failure(run(*args_for(world), *flags, stdin="confirm\n"))


def test_ratings_require_heldout(world):
    ratings = write_json(world["work"] / "ratings.json", rating_rows(world))
    assert_clean_failure(run(*args_for(world, ratings=ratings)))


def test_missing_or_wrong_inputs_exit_2(world, tmp_path):
    garbage = tmp_path / "garbage.db"
    garbage.write_text("not a database", encoding="utf-8")
    for args in ([tmp_path / "missing.db", "--corpus", world["root"]], [garbage, "--corpus", world["root"]],
                 [world["db"], "--corpus", tmp_path / "no-corpus"], [world["db"]],
                 [world["db"], "--corpus", world["root"], "--votes", tmp_path / "missing.json"],
                 [world["db"], "--corpus", world["root"], "--heldout", tmp_path / "missing.json"],
                 [world["db"], "--corpus", world["root"], "--heldout", heldout_file(world), "--ratings",
                  tmp_path / "missing.json"]):
        assert_clean_failure(run(*args))
    assert not (tmp_path / "missing.db").exists()


@pytest.mark.parametrize("name,content", [
    ("votes", "{not json"), ("votes", "{}"), ("votes", '"text"'), ("votes", "[1]"), ("votes", '[{"id": "x"}]'),
    ("votes", "[NaN]"), ("votes", b"\xff\xfe[]"), ("votes", ""),
    ("heldout", "{}"), ("heldout", "[1]"), ("heldout", '["nope"]'), ("heldout", "[bad"), ("heldout", "[NaN]"),
    ("ratings", "{}"), ("ratings", "[1]"), ("ratings", '[{"id": "x"}]'), ("ratings", "[Infinity]"),
])
def test_invalid_input_files_exit_2_without_output(world, name, content):
    bad = world["work"] / ("bad_" + name + ".json")
    bad.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    files = dict(votes=votes_file(world, "good_votes.json", []), heldout=heldout_file(world),
                 ratings=write_json(world["work"] / "good_ratings.json", rating_rows(world)))
    files[name] = bad
    assert_clean_failure(run(*args_for(world, **files)))


def test_semantic_review_errors_exit_2(world):
    r = world["recs"]
    good = vote(r["fire"])
    cases = [
        [dict(good, quote="Other.")],
        [good, good],
        [vote(r["rain"])],                                  # deferred record is not reviewable
        [vote(r["notfire"])],                               # rejected record is not reviewable
        [dict(good, id="missing")],
        [dict(good, decision="maybe")],
        [dict(good, reviewer=" ")],
        [vote(r["fire"], "Amy", "Advaita"), vote(r["fire"], "Bo", "Madhva")],
        [vote(r["fire"], correction=None)],
        [vote(r["fire"], correction=dict(subject="water", relation="CAUSES", object="Fire"))],
        [vote(r["fire"], correction=dict(subject="smoke", relation="LIKES", object="Fire"))],
        [vote(r["fire"], correction=dict(subject="Fire", relation="CAUSES", object="Fire"))],
        [vote(r["fire"], decision="reject", correction=dict(subject="smoke", relation="CAUSES", object="Fire"))],
        [vote(r["fire"], correction=dict(subject="smoke", relation="CAUSES"))],
    ]
    for index, votes in enumerate(cases):
        assert_clean_failure(run(*args_for(world, votes=votes_file(world, "case%d.json" % index, votes))))


def test_semantic_heldout_and_rating_errors_exit_2(world):
    r = world["recs"]
    good = rating_rows(world)
    cases = [
        dict(heldout=["missing"]), dict(heldout=[r["wind"]["id"]] * 2),
        dict(heldout=[r["wind"]["id"]], ratings=good[:1]),
        dict(heldout=[r["wind"]["id"]], ratings=[dict(x, label="maybe") for x in good]),
        dict(heldout=[r["wind"]["id"]], ratings=[dict(x, id=r["fire"]["id"]) for x in good]),
        dict(heldout=[r["wind"]["id"]], ratings=good + [dict(good[0], reviewer="Ev")]),
        dict(heldout=[r["wind"]["id"]], ratings=[dict(x, note=" ") for x in good]),
        dict(heldout=[r["wind"]["id"], r["fire"]["id"]], ratings=good),
    ]
    for index, case in enumerate(cases):
        files = {name: write_json(world["work"] / ("sem%d_%s.json" % (index, name)), value)
                 for name, value in case.items()}
        assert_clean_failure(run(*args_for(world, **files)))


def test_failures_never_write_inputs(world):
    run(*args_for(world, votes=world["work"] / "missing.json"))
    run(*args_for(world), "--reviewer", "Bo")
    assert frozen(world) == world["snapshot"]


def test_tampered_inputs_exit_2(tmp_path):
    for target, mutate in (("chunks_text.jsonl", b"\n"), ("manifest.json", b" "), ("schema.json", b" ")):
        base = tmp_path / target.replace(".", "_")
        root, database = make_corpus(base)
        with (root / target).open("ab") as stream:
            stream.write(mutate)
        assert_clean_failure(run(database, "--corpus", root))
    base = tmp_path / "source"
    root, database = make_corpus(base)
    with (root / "sources" / (VEDA + ".txt")).open("ab") as stream:
        stream.write(b"extra\n")
    assert_clean_failure(run(database, "--corpus", root))


def test_default_corpus_is_the_bundled_one_and_does_not_match_a_mini_index(world):
    assert_clean_failure(run(world["db"]))


# ---------------------------------------------------------------------- bundled-corpus development regression

BUNDLED_ID = "mahabharata_ganguli_v1:58473-58510"
HOMA = "The Homa is the cause of the clouds."


def bundled_row():
    marker = b'"' + BUNDLED_ID.encode() + b'"'
    with (DEFAULT_CORPUS / "chunks_text.jsonl").open("rb") as stream:
        for line in stream:
            if marker in line and json.loads(line)["id"] == BUNDLED_ID:
                row = json.loads(line)
                row["partition"] = "chunks_text.jsonl"
                row["quality_flags"] = corpus_module.quality_flags(row)
                return row
    raise AssertionError("bundled passage is missing")


def test_bundled_homa_sentence_candidate_cue_and_slice():
    row = bundled_row()
    text = row["text"]
    contexts = [c for c in speech.contexts(text) if HOMA in c["quote"]]
    assert len(contexts) == 1
    [context] = contexts
    assert text[context["start"]:context["end"]] == context["quote"] == HOMA
    analysis = clause.parse(context["body"])
    assert analysis == dict(left="The Homa", predicate="is the cause of", right="the clouds", relation="CAUSES",
                            reverse=False, negative=False, simple=True)

    manifest = (DEFAULT_CORPUS / "manifest.json").read_bytes()
    verifier = Verifier(DEFAULT_CORPUS, {"input_sha256": {"manifest.json": digest(manifest)}})
    records = fieldwork.extract(row, verifier)
    assert records and all(text[r["start"]:r["end"]] == r["quote"] for r in records)
    assert [r["start"] for r in records] == sorted(r["start"] for r in records)
    [record] = [r for r in records if r["quote"] == HOMA]
    assert (record["relation"], record["rule_id"], record["passage_id"]) == ("CAUSES", "clause-v1", BUNDLED_ID)
    assert record["analysis"] == analysis and record["checks"]["transcription_match"] is True
    assert (record["reference"], record["source_id"]) == ("Book 3, Section 313", "mahabharata_ganguli_v1")
    # A candidate only: no assumption about acceptance, and nothing is reviewed or confirmed.
    assert record["decision"] in ("accept", "reject", "defer")
    assert record["reviews"] == [] and record["review_status"] == "unreviewed"
    if record["decision"] == "accept":
        assert (record["subject"], record["object"]) == ("The Homa", "the clouds")
    else:
        assert record["subject"] is None and record["object"] is None
