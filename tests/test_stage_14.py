"""T14: Field Atlas --store/--html, link-aware review and held-out dependency isolation (genuine mini indexes)."""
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
from research_engine import field_atlas, field_dashboard, field_store, fieldwork, interview, population, relations
from research_engine.corpus import build_index

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["id", "source_id", "work", "collection", "translator", "edition", "language", "quality",
            "source_file", "source_url", "license", "reference", "reference_granularity", "content_type",
            "text", "text_sha256", "line_start", "line_end", "chunk_index", "word_count"]
CHAIN, FREE, HELD = "mini_chain", "mini_free", "mini_held"
C1, C2, C3 = CHAIN + ":1-1", CHAIN + ":2-2", CHAIN + ":3-3"
F1 = FREE + ":1-1"
H1, H2 = HELD + ":1-1", HELD + ":2-2"
DEFAULT_LINES = ["Fire causes smoke.", "It causes haze.", "Haze causes rain."]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_corpus(root, chain_lines=DEFAULT_LINES, held_first="Dust causes grit. Grit causes pain."):
    sources = {
        CHAIN: (list(chain_lines), ["1.1", "1.2", "1.3"]),
        FREE: (["Wind causes dust."], ["3.1"]),
        HELD: ([held_first, "It causes soil."], ["2.1", "2.2"]),
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "sources").mkdir(exist_ok=True)
    manifest = []
    for source_id, (lines, _) in sources.items():
        data = ("\n".join(lines) + "\n").encode("utf-8")
        (root / "sources" / (source_id + ".txt")).write_bytes(data)
        manifest.append(dict(
            source_id=source_id, work=source_id.replace("_", " ").title(), collection="Mini",
            translator="Test Translator", edition="Test Edition", language="en",
            source_url="https://example.invalid/" + source_id, license="Test license",
            quality="digital_transcription", source_file="sources/%s.txt" % source_id,
            content_type="translation", source_sha256=sha(data), source_line_count=len(lines)))
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (root / "schema.json").write_text(json.dumps({"type": "object", "required": REQUIRED}), encoding="utf-8")
    by_source = {m["source_id"]: m for m in manifest}
    rows, index = [], 0
    for source_id, (lines, references) in sources.items():
        for number, (line, reference) in enumerate(zip(lines, references), 1):
            index += 1
            m = by_source[source_id]
            rows.append(dict(
                id="%s:%d-%d" % (source_id, number, number), source_id=source_id, work=m["work"],
                collection="Mini", translator=m["translator"], edition=m["edition"], language="en",
                quality="digital_transcription", source_file=m["source_file"], source_url=m["source_url"],
                license="Test license", reference=reference, reference_granularity="verse",
                content_type="translation", text=line.strip(), text_sha256=sha(line.strip().encode()),
                line_start=number, line_end=number, chunk_index=index, word_count=len(line.split())))
    (root / "chunks_text.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    for name in corpus_module.PARTITIONS[1:]:
        (root / name).write_text("", encoding="utf-8")


def make_world(base, **kwargs):
    root, database = base / "corpus", base / "index.db"
    write_corpus(root, **kwargs)
    build_index(database, root)
    return root, database


def run(*args, stdin=None):
    env = dict(os.environ, PYTHONHASHSEED="random")
    return subprocess.run([sys.executable, "-m", "research_engine.field_atlas"] + [str(a) for a in args],
                          cwd=ROOT, input=None if stdin is None else stdin.encode("utf-8"),
                          capture_output=True, env=env, timeout=240)


def parsed(proc):
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


def assert_clean_failure(proc):
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 2, (proc.returncode, err)
    assert proc.stdout == b"" and err.strip() and "Traceback" not in err


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def rec(result, quote):
    [found] = [r for r in result["graph"]["records"] if r["quote"] == quote]
    return found


def vote(record, reviewer="Amy", school="Advaita", decision="confirm", **extra):
    return dict(id=record["id"], quote=record["quote"], reviewer=reviewer, school=school, decision=decision, **extra)


def tree(base):
    return {str(p.relative_to(base)): p.read_bytes() for p in sorted(Path(base).rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    base = tmp_path_factory.mktemp("stage14")
    root, database = make_world(base)
    plain = parsed(run(database, "--corpus", root))
    chain = [vote(rec(plain, q)) for q in DEFAULT_LINES]
    work = base / "work"
    work.mkdir()
    return dict(base=base, root=root, db=database, plain=plain, chain=chain, work=work)


def args_for(world, *extra):
    return [world["db"], "--corpus", world["root"], *extra]


# ----------------------------------------------------------------------------- extraction and proofs

def test_plain_run_uses_extract_all_links_and_keeps_the_five_keys(world):
    result = world["plain"]
    assert set(result) == {"graph", "votes", "proofs", "hypotheses", "evaluation"}
    assert [r["passage_id"] for r in result["graph"]["records"]] == sorted(
        r["passage_id"] for r in result["graph"]["records"])
    two, three = rec(result, "It causes haze."), rec(result, "Haze causes rain.")
    assert (two["decision"], two["subject"], two["object"]) == ("accept", "smoke", "haze")
    assert two["link"]["kind"] == "pronoun" and two["link"]["across"] is True
    assert two["link"]["previous_id"] == rec(result, "Fire causes smoke.")["id"]
    assert three["link"]["kind"] == "shared" and three["link"]["previous_id"] == two["id"]
    assert "link" not in rec(result, "Fire causes smoke.") and "link" not in rec(result, "Wind causes dust.")


def test_three_confirmed_steps_give_a_causal_path_not_a_direct_cause(world):
    path = world["work"] / "chain.json"
    result = parsed(run(*args_for(world, "--votes", write_json(path, world["chain"]))))
    ids = [rec(result, q)["id"] for q in DEFAULT_LINES]
    [chain] = [p for p in result["proofs"] if len(p["steps"]) == 3]
    assert (chain["source_id"], chain["school"], chain["subject"], chain["relation"], chain["object"]) == (
        CHAIN, "Advaita", "entity:fire", "CAUSAL_PATH", "entity:rain")
    assert chain["steps"] == ids and chain["passages"] == [C1, C2, C3]
    assert [e["quote"] for e in chain["evidence"]] == DEFAULT_LINES
    assert all(not (p["subject"] == "entity:fire" and p["object"] == "entity:rain" and p["relation"] == "CAUSES")
               for p in result["proofs"])
    assert sorted(len(p["steps"]) for p in result["proofs"]) == [1, 1, 1, 3]
    leads = [(h["lead"]["relation"], h["lead"]["subject"], h["lead"]["object"]) for h in result["hypotheses"]]
    assert ("CAUSAL_PATH", "entity:fire", "entity:rain") in leads
    [path_lead] = [h for h in result["hypotheses"] if h["lead"]["relation"] == "CAUSAL_PATH"]
    assert path_lead["assessment"]["status"] == "supported" and path_lead["assessment"]["support"] == [chain]


def test_mixed_school_votes_do_not_form_a_path(world):
    votes = [world["chain"][0], dict(world["chain"][1], school="Samkhya"), world["chain"][2]]
    result = parsed(run(*args_for(world, "--votes", write_json(world["work"] / "mixed.json", votes))))
    assert all(len(p["steps"]) == 1 for p in result["proofs"])


def test_unconfirmed_or_missing_middle_step_blocks_the_path(world):
    for votes in ([world["chain"][0], world["chain"][2]],
                  [world["chain"][0], dict(world["chain"][1], decision="reject"), world["chain"][2]]):
        result = parsed(run(*args_for(world, "--votes", write_json(world["work"] / "gap.json", votes))))
        assert all(len(p["steps"]) == 1 for p in result["proofs"])


def test_legacy_population_extraction_is_not_run_by_field_atlas(world, monkeypatch, capsysbinary):
    def boom(*args, **kwargs):
        raise AssertionError("legacy relations.extract must not run in Field Atlas")
    monkeypatch.setattr(relations, "extract", boom)
    assert field_atlas.main([str(world["db"]), "--corpus", str(world["root"])]) == 0
    out = capsysbinary.readouterr()
    assert json.loads(out.out)["graph"]["records"] and out.err == b""


def test_populate_still_works_for_existing_callers(world):
    graph = population.populate(world["db"], world["root"])
    assert sorted(graph["passages"]) == sorted([C1, C2, C3, F1, H1, H2])
    assert graph["scanned"] == 6 and graph["skipped"] == 0


def test_store_session_is_not_used_without_store(world, monkeypatch, capsysbinary):
    def boom(*args, **kwargs):
        raise AssertionError("field_store must not be used without --store")
    monkeypatch.setattr(field_store, "session", boom)
    monkeypatch.setattr(field_store, "merge_votes", boom)
    assert field_atlas.main([str(world["db"]), "--corpus", str(world["root"])]) == 0
    capsysbinary.readouterr()


# ------------------------------------------------------------------------------- store parity

def test_fresh_and_store_runs_are_byte_identical_and_repeat_is_stable(world, tmp_path):
    votes = write_json(tmp_path / "v.json", world["chain"])
    fresh = run(*args_for(world, "--votes", votes))
    store = tmp_path / "atlas.db"
    first = run(*args_for(world, "--votes", votes, "--store", store))
    assert first.returncode == 0 and first.stdout == fresh.stdout and first.stderr == b""
    assert store.is_file()
    again = run(*args_for(world, "--votes", votes, "--store", store))
    assert again.stdout == fresh.stdout
    replay = run(*args_for(world, "--store", store))
    assert replay.stdout == fresh.stdout, "saved votes must replay without --votes"
    assert run(*args_for(world)).stdout != fresh.stdout


def test_store_merges_new_votes_with_saved_ones_and_ignores_exact_repeats(world, tmp_path):
    store = tmp_path / "atlas.db"
    first, second = world["chain"][:1], world["chain"][1:]
    assert run(*args_for(world, "--votes", write_json(tmp_path / "a.json", first), "--store", store)).returncode == 0
    merged = parsed(run(*args_for(world, "--votes", write_json(tmp_path / "b.json", first + second),
                                  "--store", store)))
    assert merged["votes"] == first + second
    assert [len(p["steps"]) for p in merged["proofs"]].count(3) == 1


def test_conflicting_vote_against_saved_one_is_rejected_and_rolled_back(world, tmp_path):
    store = tmp_path / "atlas.db"
    saved = write_json(tmp_path / "a.json", world["chain"])
    assert run(*args_for(world, "--votes", saved, "--store", store)).returncode == 0
    conflict = write_json(tmp_path / "c.json", [dict(world["chain"][0], decision="reject")])
    assert_clean_failure(run(*args_for(world, "--votes", conflict, "--store", store)))
    replay = parsed(run(*args_for(world, "--store", store)))
    assert replay["votes"] == world["chain"]


def test_changed_evidence_drops_only_dependent_votes(tmp_path):
    base = tmp_path / "one"
    root, database = make_world(base)
    plain = parsed(run(database, "--corpus", root))
    wind = vote(rec(plain, "Wind causes dust."))
    votes = [vote(rec(plain, q)) for q in DEFAULT_LINES] + [wind]
    store = tmp_path / "atlas.db"
    assert run(database, "--corpus", root, "--votes", write_json(tmp_path / "v.json", votes),
               "--store", store).returncode == 0
    base2 = tmp_path / "two"
    root2, database2 = make_world(base2, chain_lines=["Ash causes smoke.", "It causes haze.", "Haze causes rain."])
    after = parsed(run(database2, "--corpus", root2, "--store", store))
    assert after["votes"] == [wind]
    fresh = parsed(run(database2, "--corpus", root2, "--votes", write_json(tmp_path / "w.json", [wind])))
    assert after == fresh
    assert all(len(p["steps"]) == 1 for p in after["proofs"])


def test_correction_votes_replay_through_store(world, tmp_path):
    fire = rec(world["plain"], "Fire causes smoke.")
    fix = vote(fire, correction=dict(subject="Fire", relation="DEPENDS_ON", object="smoke"))
    store = tmp_path / "atlas.db"
    first = parsed(run(*args_for(world, "--votes", write_json(tmp_path / "f.json", [fix]), "--store", store)))
    [edge] = first["graph"]["edges"]
    assert edge["relation"] == "DEPENDS_ON" and (edge["subject"], edge["object"]) == ("entity:fire", "entity:smoke")
    assert edge["id"] != fire["id"]
    again = parsed(run(*args_for(world, "--store", store)))
    assert again == first


def test_empty_graph_runs_with_store_and_html(tmp_path):
    base = tmp_path / "empty"
    root, database = make_world(base, chain_lines=["Dawn breaks.", "Birds sing.", "Day goes on."],
                                held_first="Night falls.")
    plain = parsed(run(database, "--corpus", root))
    assert [r for r in plain["graph"]["records"] if r["passage_id"].startswith(CHAIN)] == []
    store, page = tmp_path / "e.db", tmp_path / "e.html"
    out = run(database, "--corpus", root, "--store", store, "--html", page)
    assert out.returncode == 0 and page.read_text(encoding="utf-8").lstrip().lower().startswith("<!doctype html>")
    assert json.loads(out.stdout)["graph"]["edges"] == []
    assert run(database, "--corpus", root, "--store", store, "--html", page).stdout == out.stdout


# ----------------------------------------------------------------------------------- html output

def test_html_is_written_from_dashboard_render_with_reserved_ids(world, tmp_path, monkeypatch, capsysbinary):
    seen = {}

    def fake(result, reserved=()):
        seen["result"], seen["reserved"] = result, sorted(reserved)
        return "<!DOCTYPE html><html><body>SENTINEL ṛ</body></html>"

    monkeypatch.setattr(field_dashboard, "render", fake)
    held = rec(world["plain"], "Dust causes grit.")
    heldout = write_json(tmp_path / "h.json", [held["id"]])
    page = tmp_path / "out.html"
    assert field_atlas.main([str(world["db"]), "--corpus", str(world["root"]), "--heldout", str(heldout),
                             "--html", str(page)]) == 0
    stdout = json.loads(capsysbinary.readouterr().out)
    assert page.read_text(encoding="utf-8") == "<!DOCTYPE html><html><body>SENTINEL ṛ</body></html>"
    assert seen["reserved"] == [H1, H2], "held-out passage and the pronoun-dependent passage must be reserved"
    assert seen["result"]["graph"]["records"] == stdout["graph"]["records"]
    assert set(seen["result"]) == {"graph", "votes", "proofs", "hypotheses", "evaluation"}
    assert sorted(os.listdir(tmp_path)) == ["h.json", "out.html"]


def test_real_dashboard_page_is_written_and_stdout_is_unchanged(world, tmp_path):
    page = tmp_path / "out.html"
    with_html = run(*args_for(world, "--html", page, "--votes", write_json(tmp_path / "v.json", world["chain"])))
    without = run(*args_for(world, "--votes", tmp_path / "v.json"))
    assert with_html.stdout == without.stdout
    text = page.read_text(encoding="utf-8")
    for name in ("graph", "records", "export-votes"):
        assert re.search(rf"""\bid\s*=\s*["']{name}["']""", text)
    assert "Haze causes rain." in text


def test_html_write_is_atomic_and_failures_keep_the_previous_page(world, tmp_path):
    page = tmp_path / "out.html"
    page.write_text("OLD PAGE", encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert_clean_failure(run(*args_for(world, "--votes", bad, "--html", page)))
    assert page.read_text(encoding="utf-8") == "OLD PAGE"
    assert sorted(os.listdir(tmp_path)) == ["bad.json", "out.html"]
    assert run(*args_for(world, "--html", page)).returncode == 0
    assert page.read_text(encoding="utf-8") != "OLD PAGE"
    assert sorted(os.listdir(tmp_path)) == ["bad.json", "out.html"]


def test_render_failure_rolls_back_store_and_keeps_page(world, tmp_path, monkeypatch, capsys):
    store, page = tmp_path / "atlas.db", tmp_path / "out.html"
    first = write_json(tmp_path / "a.json", world["chain"][:1])
    assert run(*args_for(world, "--votes", first, "--store", store, "--html", page)).returncode == 0
    old_page = page.read_bytes()

    def boom(result, reserved=()):
        raise ValueError("render failed")

    monkeypatch.setattr(field_dashboard, "render", boom)
    more = write_json(tmp_path / "b.json", world["chain"])
    assert field_atlas.main([str(world["db"]), "--corpus", str(world["root"]), "--votes", str(more),
                             "--store", str(store), "--html", str(page)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.strip() and "Traceback" not in captured.err
    assert page.read_bytes() == old_page
    monkeypatch.undo()
    assert parsed(run(*args_for(world, "--store", store)))["votes"] == world["chain"][:1]


def test_html_write_error_rolls_back_the_store(world, tmp_path):
    store = tmp_path / "atlas.db"
    target = tmp_path / "is_a_directory"
    target.mkdir()
    votes = write_json(tmp_path / "v.json", world["chain"])
    assert_clean_failure(run(*args_for(world, "--votes", votes, "--store", store, "--html", target)))
    assert parsed(run(*args_for(world, "--store", store)))["votes"] == []


# ------------------------------------------------------------------------------- path protection

def test_outputs_may_not_alias_inputs_by_path_symlink_or_hardlink(world, tmp_path):
    votes = write_json(tmp_path / "votes.json", world["chain"][:1])
    before, votes_before = tree(world["base"]), votes.read_bytes()
    link = tmp_path / "votes_symlink.json"
    link.symlink_to(votes)
    hard = tmp_path / "votes_hardlink.json"
    os.link(votes, hard)
    for flag in ("--html", "--store"):
        for target in (votes, link, hard):
            assert_clean_failure(run(*args_for(world, "--votes", votes, flag, target)))
    assert votes.read_bytes() == votes_before and tree(world["base"]) == before
    assert sorted(os.listdir(tmp_path)) == ["votes.json", "votes_hardlink.json", "votes_symlink.json"]


def test_outputs_may_not_overwrite_index_corpus_heldout_or_each_other(world, tmp_path):
    held = write_json(tmp_path / "heldout.json", [rec(world["plain"], "Dust causes grit.")["id"]])
    before = tree(world["base"])
    manifest_link = tmp_path / "manifest_link.json"
    manifest_link.symlink_to(world["root"] / "manifest.json")
    index_link = tmp_path / "index_link.db"
    index_link.symlink_to(world["db"])
    for flag in ("--html", "--store"):
        for target in (world["db"], world["root"] / "manifest.json", world["root"] / "chunks_text.jsonl",
                       manifest_link, index_link, held):
            assert_clean_failure(run(*args_for(world, "--heldout", held, flag, target)))
    same = tmp_path / "same.out"
    assert_clean_failure(run(*args_for(world, "--store", same, "--html", same)))
    twin = tmp_path / "twin"
    twin.write_bytes(b"x")
    twin_link = tmp_path / "twin_link"
    os.link(twin, twin_link)
    assert_clean_failure(run(*args_for(world, "--store", twin, "--html", twin_link)))
    assert tree(world["base"]) == before and held.exists()
    assert twin.read_bytes() == b"x"


def test_incompatible_stores_are_rejected_without_damage(world, tmp_path):
    import sqlite3
    other = tmp_path / "other.db"
    connection = sqlite3.connect(other)
    connection.execute("CREATE TABLE notes (body TEXT)")
    connection.commit()
    connection.close()
    garbage = tmp_path / "garbage.db"
    garbage.write_bytes(b"not a database" * 100)
    for target in (other, garbage):
        before = target.read_bytes()
        assert_clean_failure(run(*args_for(world, "--store", target)))
        assert target.read_bytes() == before


# ------------------------------------------------------------------------- held-out isolation

def heldout_args(world, tmp_path, ids=None):
    held = rec(world["plain"], "Dust causes grit.")["id"]
    return write_json(tmp_path / "heldout.json", ids or [held])


def test_heldout_and_pronoun_dependent_records_are_excluded_from_review(world, tmp_path):
    heldout = heldout_args(world, tmp_path)
    proc = run(*args_for(world, "--heldout", heldout, "--reviewer", "Bo", "--school", "Madhva"),
               stdin="confirm\n" * 10)
    result = parsed(proc)
    prompts = proc.stderr.decode("utf-8")
    voted = {v["quote"] for v in result["votes"]}
    assert voted == {"Fire causes smoke.", "It causes haze.", "Haze causes rain.", "Wind causes dust."}
    for hidden in ("Dust causes grit.", "Grit causes pain.", "It causes soil."):
        assert hidden not in prompts and hidden not in voted
    assert [item["id"] for item in result["evaluation"]["packet"]] == [rec(world["plain"], "Dust causes grit.")["id"]]


def test_prior_votes_on_heldout_dependants_are_blocked(world, tmp_path):
    heldout = heldout_args(world, tmp_path)
    for quote in ("It causes soil.", "Dust causes grit.", "Grit causes pain."):
        votes = write_json(tmp_path / "prior.json", [vote(rec(world["plain"], quote))])
        assert_clean_failure(run(*args_for(world, "--heldout", heldout, "--votes", votes)))
    ok = write_json(tmp_path / "ok.json", world["chain"])
    assert run(*args_for(world, "--heldout", heldout, "--votes", ok)).returncode == 0


def test_heldout_reserved_ids_and_store_parity(world, tmp_path):
    heldout = heldout_args(world, tmp_path)
    votes = write_json(tmp_path / "v.json", world["chain"])
    fresh = run(*args_for(world, "--heldout", heldout, "--votes", votes))
    stored = run(*args_for(world, "--heldout", heldout, "--votes", votes, "--store", tmp_path / "s.db",
                           "--html", tmp_path / "p.html"))
    assert fresh.returncode == 0 and stored.stdout == fresh.stdout
    page = (tmp_path / "p.html").read_text(encoding="utf-8")
    assert H1 in page and H2 in page


# ----------------------------------------------------------------------------- terminal review

def test_terminal_review_shows_link_antecedent_quote_and_resolved_subject(world, tmp_path):
    proc = run(*args_for(world, "--reviewer", "Bo", "--school", "Madhva"), stdin="skip\n" * 12)
    assert proc.returncode == 0
    segments = proc.stderr.decode("utf-8").split("Record ")[1:]
    by_quote = {}
    for segment in segments:
        for quote in DEFAULT_LINES:
            if f"Quote: {quote}" in segment:
                by_quote[quote] = segment
    assert "Fire causes smoke." in by_quote["It causes haze."] and "smoke" in by_quote["It causes haze."]
    assert by_quote["Haze causes rain."].count("It causes haze.") >= 1


def test_interview_review_prints_antecedent_for_linked_records():
    first = dict(id="r1", passage_id="p1", source_id="s", reference="1.1", quote="Fire causes smoke.",
                 decision="accept", subject="Fire", relation="CAUSES", object="smoke", speaker=None,
                 reviews=[], review_status="unreviewed")
    second = dict(id="r2", passage_id="p2", source_id="s", reference="1.2", quote="It causes haze.",
                  decision="accept", subject="smoke", relation="CAUSES", object="haze", speaker=None,
                  reviews=[], review_status="unreviewed",
                  link=dict(previous_id="r1", subject="smoke", kind="pronoun", across=True))
    passages = {"p1": dict(text="Fire causes smoke."), "p2": dict(text="It causes haze.")}
    out = io.StringIO()
    votes = interview.review([first, second], passages, [], "Bo", "Madhva", io.StringIO("skip\nskip\n"), out)
    assert votes == []
    shown = out.getvalue().split("Record r2")[1]
    assert shown.count("Fire causes smoke.") >= 1, "the antecedent quote must be shown"
    assert "smoke" in shown and "It causes haze." in shown
    before_second = out.getvalue().split("Record r2")[0]
    assert "pronoun" not in before_second


# ------------------------------------------------------------------------------- input errors

def test_store_and_html_argument_errors_exit_2(world, tmp_path):
    assert run(*args_for(world, "--store")).returncode == 2
    assert run(*args_for(world, "--html")).returncode == 2
    assert_clean_failure(run(*args_for(world, "--store", tmp_path / "missing_dir" / "s.db")))
    assert_clean_failure(run(*args_for(world, "--html", tmp_path / "missing_dir" / "p.html")))
    assert not (tmp_path / "missing_dir").exists()


def test_legacy_runs_create_no_extra_files_and_are_deterministic(world, tmp_path):
    before = set(os.listdir(tmp_path))
    first, second = run(*args_for(world)), run(*args_for(world))
    assert first.stdout == second.stdout and set(os.listdir(tmp_path)) == before
    def hook(pairs):
        keys = [k for k, _ in pairs]
        assert keys == sorted(keys), keys
        return dict(pairs)
    json.loads(first.stdout.decode("utf-8"), object_pairs_hook=hook)
