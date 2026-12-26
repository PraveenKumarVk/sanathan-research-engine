"""End-to-end tests for research_engine.atlas: temporary miniature corpus, real build_index, no network."""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from research_engine import atlas, discovery, evaluation, hypotheses, inference, population
from research_engine import corpus as corpus_module
from research_engine.corpus import build_index

ROOT = Path(__file__).resolve().parents[1]
RIG = "rigveda_griffith_rayudu"
REQUIRED = ["id", "source_id", "work", "collection", "translator", "edition", "language", "quality",
            "source_file", "source_url", "license", "reference", "reference_granularity", "content_type",
            "text", "text_sha256", "line_start", "line_end", "chunk_index", "word_count"]
SOURCES = {
    RIG: dict(lines=["Noon is later than dawn.", "Dusk is later than noon.",
                     "Atman is part of Brahman. Prakriti and purusha are not one.",
                     "\u015a\u0101nti fills the hall.", "Rain causes floods.", "Rain causes floods."],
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
_UNUSED = ["mini_text:1-1", "mini_text:2-2", "mini_text:3-3", RIG + ":1-1", RIG + ":2-2", RIG + ":3-3",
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
            for p in sorted(Path(base).rglob("*")) if not p.is_symlink()}


def cli(*args):
    """Run atlas.main in-process, returning (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = atlas.main([str(a) for a in args])
        except SystemExit as exit_:
            code = exit_.code
    return code, out.getvalue(), err.getvalue()


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def assert_sorted_keys(text):
    def hook(pairs):
        keys = [k for k, _ in pairs]
        assert keys == sorted(keys), keys
        return dict(pairs)
    return json.loads(text, object_pairs_hook=hook)


def assert_clean_failure(result):
    code, out, err = result
    assert code == 2, (code, err)
    assert out == ""
    assert err.strip() and "Traceback" not in err and len(err.strip().splitlines()) <= 6


@pytest.fixture
def scenario(tmp_path):
    root = tmp_path / "corpus"
    write_corpus(root)
    database = tmp_path / "index.db"
    build_index(database, root, include_ocr=True)
    work = tmp_path / "work"
    work.mkdir()
    first = dict(graph=population.populate(database, root))
    records = first["graph"]["records"]

    def find(pid, decision="accept"):
        return next(r for r in records if r["passage_id"] == pid and r["decision"] == decision)

    confirm = [find(RIG + ":1-1"), find(RIG + ":2-2"), find("mini_text:1-1"), find("mini_text:2-2")]
    votes = [dict(id=r["id"], quote=r["quote"], reviewer="Amy", school="Advaita", decision="confirm")
             for r in confirm]
    held = [find("mini_text:3-3"), find(RIG + ":3-3"), find("mini_text:3-3", "defer")]
    queries = [
        dict(source_id=RIG, school="Advaita", subject="entity:dawn", relation="PRECEDES", object="entity:dusk"),
        dict(source_id=RIG, school="Advaita", subject="entity:dusk", relation="PRECEDES", object="entity:dawn"),
        dict(source_id=RIG, school="Advaita", subject="entity:noon", relation="PRECEDES", object="entity:dusk"),
        dict(source_id="mini_text", school="Advaita", subject="entity:fire", relation="CAUSE_THEN_ORDER",
             object="entity:ash"),
        dict(source_id="mini_text", school="Advaita", subject="entity:ash", relation="CAUSES", object="entity:fire"),
    ]
    heldout = [r["id"] for r in held]
    ratings = []
    for r in held:
        for reviewer in ("Cy", "Di"):
            ratings.append(dict(id=r["id"], reviewer=reviewer, label="valid", note="clear in source"))
    files = dict(votes=write_json(work / "votes.json", votes), queries=write_json(work / "queries.json", queries),
                 heldout=write_json(work / "heldout.json", heldout),
                 ratings=write_json(work / "ratings.json", ratings))
    return dict(tmp=tmp_path, root=root, db=database, work=work, files=files, votes=votes, queries=queries,
                heldout=heldout, ratings=ratings, first=first, confirm=confirm, held=held)


def full_args(s, html=None):
    args = [s["db"], "--corpus", s["root"], "--votes", s["files"]["votes"], "--queries", s["files"]["queries"],
            "--heldout", s["files"]["heldout"], "--ratings", s["files"]["ratings"]]
    if html is not None:
        args += ["--html", html]
    return args


def test_plain_run_prints_graph_and_empty_downstream(scenario):
    code, out, err = cli(scenario["db"], "--corpus", scenario["root"])
    assert (code, err) == (0, "")
    result = assert_sorted_keys(out)
    assert {"graph", "proofs", "results", "leads", "evaluation"} <= set(result)
    assert result["graph"] == json.loads(json.dumps(population.populate(scenario["db"], scenario["root"])))
    assert (result["proofs"], result["results"], result["leads"], result["evaluation"]) == ([], [], [], None)
    assert result["graph"]["scanned"] == 11 and result["graph"]["skipped"] == 4
    assert all(e["review_status"] == "unreviewed" for e in result["graph"]["edges"])


def test_review_round_trip_derives_proofs_and_questions(scenario):
    code, out, err = cli(scenario["db"], "--corpus", scenario["root"], "--votes", scenario["files"]["votes"])
    assert (code, err) == (0, "")
    result = assert_sorted_keys(out)
    statuses = {e["id"]: e["review_status"] for e in result["graph"]["edges"]}
    assert [statuses[v["id"]] for v in scenario["votes"]] == ["confirmed"] * 4
    assert sum(1 for s in statuses.values() if s == "confirmed") == 4
    assert result["proofs"] == json.loads(json.dumps(inference.derive(result["graph"]["edges"])))
    ids = [v["id"] for v in scenario["votes"]]
    joined = [p for p in result["proofs"] if len(p["steps"]) == 2]
    assert sorted((p["subject"], p["relation"], p["object"]) for p in joined) == [
        ("entity:dawn", "PRECEDES", "entity:dusk"), ("entity:fire", "CAUSE_THEN_ORDER", "entity:ash")]
    dawn = next(p for p in joined if p["subject"] == "entity:dawn")
    assert dawn["steps"] == ids[:2] and dawn["passages"] == [RIG + ":1-1", RIG + ":2-2"]
    assert dawn["source_id"] == RIG and dawn["school"] == "Advaita"
    assert len(result["proofs"]) == 6
    assert result["leads"] == json.loads(json.dumps(discovery.questions(result["proofs"])))
    assert result["leads"][0]["relation"] == "CAUSE_THEN_ORDER"
    assert result["leads"][0]["question"] == (
        "What evidence challenges entity:fire CAUSE_THEN_ORDER entity:ash in mini_text (Advaita)?")
    assert result["results"] == [] and result["evaluation"] is None


def test_queries_are_assessed_in_order(scenario):
    code, out, err = cli(scenario["db"], "--corpus", scenario["root"], "--votes", scenario["files"]["votes"],
                         "--queries", scenario["files"]["queries"])
    assert (code, err) == (0, "")
    result = assert_sorted_keys(out)
    assert [r["query"] for r in result["results"]] == scenario["queries"]
    assert [set(r) for r in result["results"]] == [{"query", "assessment"}] * 5
    assert [r["assessment"]["status"] for r in result["results"]] == [
        "supported", "counterevidence", "supported", "supported", "unresolved"]
    for item in result["results"]:
        q = item["query"]
        assert item["assessment"] == json.loads(json.dumps(hypotheses.assess(
            result["proofs"], q["source_id"], q["school"], q["subject"], q["relation"], q["object"])))
    assert [p["steps"] for p in result["results"][0]["assessment"]["support"]] == [
        [v["id"] for v in scenario["votes"][:2]]]
    assert [p["steps"] for p in result["results"][1]["assessment"]["alternatives"]] == [
        [v["id"] for v in scenario["votes"][:2]]]


def test_heldout_packet_and_scoring(scenario):
    s = scenario
    code, out, err = cli(s["db"], "--corpus", s["root"], "--votes", s["files"]["votes"],
                         "--heldout", s["files"]["heldout"])
    assert (code, err) == (0, "")
    result = assert_sorted_keys(out)
    records = result["graph"]["records"]
    assert result["evaluation"]["packet"] == json.loads(json.dumps(evaluation.packet(records, s["heldout"])))
    assert [p["id"] for p in result["evaluation"]["packet"]] == s["heldout"]
    assert not result["evaluation"].get("score")

    code, out, err = cli(*full_args(s))
    assert (code, err) == (0, "")
    result = assert_sorted_keys(out)
    score = result["evaluation"]["score"]
    assert score == json.loads(json.dumps(evaluation.score(result["graph"]["records"], s["heldout"], s["ratings"])))
    assert (score["total"], score["agreements"], score["excluded"]) == (3, 3, 0)
    assert (score["tp"], score["fp"], score["fn"], score["precision"]) == (2, 0, 1, 1.0)
    assert score["recall"] == pytest.approx(2 / 3)
    assert result["evaluation"]["packet"] == json.loads(json.dumps(
        evaluation.packet(result["graph"]["records"], s["heldout"])))


def test_complete_reruns_are_deterministic(scenario, tmp_path):
    first = cli(*full_args(scenario, tmp_path / "a.html"))
    second = cli(*full_args(scenario, tmp_path / "b.html"))
    assert first[0] == second[0] == 0 and first[1] == second[1] and first[2] == second[2] == ""
    assert (tmp_path / "a.html").read_bytes() == (tmp_path / "b.html").read_bytes()
    assert cli(*full_args(scenario, tmp_path / "a.html"))[1] == first[1]


def test_html_workspace_is_written_without_changing_inputs(scenario, tmp_path):
    html_path = tmp_path / "out" / "workspace.html"
    html_path.parent.mkdir()
    before = snapshot(scenario["tmp"])
    code, out, err = cli(*full_args(scenario, html_path))
    assert (code, err) == (0, "")
    html = html_path.read_text(encoding="utf-8")
    assert html.lstrip().lower().startswith("<!doctype html") and "<script" in html
    result = assert_sorted_keys(out)
    for edge in result["graph"]["edges"]:
        assert edge["id"] in html
    assert "http://" not in html.replace("http://www.w3.org/2000/svg", "")
    after = snapshot(scenario["tmp"])
    after.pop(str(html_path.relative_to(scenario["tmp"])))
    assert after == before


def test_html_overwrites_an_existing_non_input_file(scenario, tmp_path):
    target = tmp_path / "report.html"
    target.write_text("old", encoding="utf-8")
    assert cli(*full_args(scenario, target))[0] == 0
    assert target.read_text(encoding="utf-8") != "old"


@pytest.mark.parametrize("kind", ["same", "symlink", "hardlink"])
@pytest.mark.parametrize("victim", ["db", "votes", "queries", "heldout", "ratings", "manifest", "partition"])
def test_html_refuses_input_aliases(scenario, tmp_path, kind, victim):
    targets = dict(scenario["files"], db=scenario["db"], manifest=scenario["root"] / "manifest.json",
                   partition=scenario["root"] / "chunks_text.jsonl")
    target = targets[victim]
    if kind == "same":
        html = target
    elif kind == "symlink":
        html = tmp_path / "link.html"
        html.symlink_to(target)
    else:
        html = tmp_path / "hard.html"
        os.link(target, html)
    before = snapshot(scenario["tmp"])
    assert_clean_failure(cli(*full_args(scenario, html)))
    assert snapshot(scenario["tmp"]) == before


def test_html_symlink_chain_to_input_is_refused(scenario, tmp_path):
    middle, outer = tmp_path / "middle", tmp_path / "outer.html"
    middle.symlink_to(scenario["files"]["votes"])
    outer.symlink_to(middle)
    before = snapshot(scenario["tmp"])
    assert_clean_failure(cli(*full_args(scenario, outer)))
    assert snapshot(scenario["tmp"]) == before


def test_missing_or_wrong_inputs_exit_2_without_output(scenario, tmp_path):
    s = scenario
    garbage = tmp_path / "garbage.db"
    garbage.write_text("not a database", encoding="utf-8")
    for args in ([tmp_path / "missing.db", "--corpus", s["root"]], [garbage, "--corpus", s["root"]],
                 [s["db"], "--corpus", tmp_path / "no-corpus"],
                 [s["db"]],                                   # default corpus does not match the mini index
                 [s["db"], "--corpus", s["root"], "--votes", tmp_path / "missing.json"],
                 [s["db"], "--corpus", s["root"], "--queries", tmp_path / "missing.json"],
                 [s["db"], "--corpus", s["root"], "--heldout", tmp_path / "missing.json"]):
        assert_clean_failure(cli(*args))
    assert not (tmp_path / "missing.db").exists()


def test_argument_errors_exit_2(scenario):
    assert cli()[0] == 2
    assert cli(scenario["db"], "--unknown")[0] == 2
    assert cli(scenario["db"], "--html")[0] == 2


@pytest.mark.parametrize("name,content", [
    ("votes", "{not json"), ("votes", "{}"), ("votes", '"text"'), ("votes", '[1]'),
    ("votes", '[{"id": "x"}]'), ("votes", b"\xff\xfe[]"),
    ("queries", "{}"), ("queries", "[1]"), ("queries", '[{"source_id": "s"}]'), ("queries", "nope"),
    ("queries", json.dumps([dict(source_id="s", school="A", subject="x", relation="LIKES", object="y")])),
    ("queries", json.dumps([dict(source_id="s", school="A", subject="x", relation="CAUSES", object="x")])),
    ("queries", json.dumps([dict(source_id="s", school="", subject="x", relation="CAUSES", object="y")])),
    ("queries", json.dumps([dict(source_id="s", school="A", subject="x", relation="CAUSES")])),
    ("heldout", "{}"), ("heldout", "[1]"), ("heldout", '["nope"]'), ("heldout", "[bad"),
    ("ratings", "{}"), ("ratings", "[1]"), ("ratings", '[{"id": "x"}]'),
])
def test_invalid_input_files_exit_2_with_no_partial_output(scenario, tmp_path, name, content):
    bad = tmp_path / ("bad_" + name + ".json")
    bad.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    files = dict(scenario["files"])
    files[name] = bad
    args = [scenario["db"], "--corpus", scenario["root"], "--votes", files["votes"],
            "--queries", files["queries"], "--heldout", files["heldout"], "--ratings", files["ratings"],
            "--html", tmp_path / "never.html"]
    assert_clean_failure(cli(*args))
    assert not (tmp_path / "never.html").exists()


def test_semantic_validation_failures_exit_2(scenario, tmp_path):
    s = scenario
    quote_mismatch = [dict(s["votes"][0], quote="Other.")]
    reviewed_heldout = [s["votes"][0]["id"]]
    for flag, value, extra in [
        ("--votes", write_json(tmp_path / "v.json", quote_mismatch), []),
        ("--votes", write_json(tmp_path / "v.json", s["votes"] + [s["votes"][0]]), []),
        ("--heldout", write_json(tmp_path / "h.json", reviewed_heldout), ["--votes", s["files"]["votes"]]),
        ("--heldout", write_json(tmp_path / "h.json", s["heldout"] + s["heldout"][:1]), []),
        ("--ratings", s["files"]["ratings"], []),                       # ratings without heldout
        ("--ratings", write_json(tmp_path / "r.json", s["ratings"][:-1]), ["--heldout", s["files"]["heldout"]]),
        ("--ratings", write_json(tmp_path / "r.json", [dict(r, label="maybe") for r in s["ratings"]]),
         ["--heldout", s["files"]["heldout"]]),
    ]:
        assert_clean_failure(cli(s["db"], "--corpus", s["root"], flag, value, *extra,
                                 "--html", tmp_path / "never.html"))
    assert not (tmp_path / "never.html").exists()


def test_tampered_index_inputs_exit_2(scenario, tmp_path):
    with (scenario["root"] / "chunks_text.jsonl").open("ab") as stream:
        stream.write(b"\n")
    assert_clean_failure(cli(scenario["db"], "--corpus", scenario["root"], "--html", tmp_path / "never.html"))
    assert not (tmp_path / "never.html").exists()


def test_failed_run_leaves_existing_html_untouched(scenario, tmp_path):
    target = tmp_path / "keep.html"
    target.write_text("keep me", encoding="utf-8")
    bad = write_json(tmp_path / "q.json", {"not": "a list"})
    assert_clean_failure(cli(scenario["db"], "--corpus", scenario["root"], "--queries", bad, "--html", target))
    assert target.read_text(encoding="utf-8") == "keep me"


def test_module_entry_point_runs_headless_and_is_byte_deterministic(scenario):
    args = [sys.executable, "-m", "research_engine.atlas"] + [str(a) for a in full_args(scenario)]
    env = dict(os.environ, PYTHONHASHSEED="random")
    runs = [subprocess.run(args, cwd=ROOT, capture_output=True, env=env, timeout=120) for _ in range(2)]
    for run in runs:
        assert run.returncode == 0, run.stderr.decode("utf-8", "replace")
        assert run.stderr == b""
    assert runs[0].stdout == runs[1].stdout
    text = runs[0].stdout.decode("utf-8")
    assert_sorted_keys(text)
    assert json.loads(text)["evaluation"]["score"]["total"] == 3
    failure = subprocess.run([sys.executable, "-m", "research_engine.atlas", str(scenario["tmp"] / "none.db")],
                             cwd=ROOT, capture_output=True, timeout=120)
    assert failure.returncode == 2 and failure.stdout == b"" and failure.stderr.strip()


def test_readme_documents_workflow_formats_scope_and_p13_protocol():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    lowered = text.lower()
    for needle in ("python3 -m research_engine.atlas", "--corpus", "--votes", "--queries", "--html",
                   "--heldout", "--ratings", "P13", "python3 -m research_engine build", "confirm", "reject",
                   "coordinator", "unseen", "two independent", "disagree", "exclu", "per-relation", "recall",
                   "limit"):
        assert needle.lower() in lowered, needle
    assert re.search(r"candidate[- ]only", lowered)
    assert re.search(r"qualification", lowered)
    assert re.search(r"never invent|do not invent|no participants|not invent", lowered)
