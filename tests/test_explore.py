"""CLI tests for research_engine.explore against a freshly built local index (no network, no windows)."""
import json
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import pytest

from research_engine.corpus import build_index
from research_engine.explore import main
from research_engine.knowledge import snapshot
from research_engine.workflow import study

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "Does the Rigveda express uncertainty about creation?"
P6 = "rigveda_griffith_rayudu:13155-13155"
P7 = "rigveda_griffith_rayudu:13156-13156"
SECTIONS = ["graph", "history", "proofs", "conflicts", "patterns", "comparisons", "passages"]
FOLLOW_QUESTION = "Concerning creation, does the text question who knows the origin?"
QUEUE_REASONS = ["H2 had 2 leads. Check the less represented reading first.",
                 "Compare recurring wording across available works."]


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.ids, self.hrefs, self.tags, self.parts = [], [], [], []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        if "href" in values:
            self.hrefs.append(values["href"])

    def handle_data(self, data):
        self.parts.append(data)

    @property
    def text(self):
        return " ".join(self.parts)


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    root = tmp_path_factory.mktemp("explore-index")
    db = root / "index.db"
    build_index(db)
    run = study(db, QUESTION, work="Rigveda", limit=3, reference="10.129.6")
    prop = next(p for p in run["analysis"]["propositions"] if p["decision"] == "accept")
    return dict(db=db, prop=prop)


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return path


def review(env, decision="confirm", reviewer="Reviewer A", school="Advaita", **over):
    prop = env["prop"]
    item = dict(kind="proposition", question=QUESTION, proposition_id=prop["id"], passage_id=prop["passage_id"],
                quote=prop["quote"], decision=decision, reviewer=reviewer, version="r1",
                note="Synthetic test fixture", school=school)
    item.update(over)
    return item


def argv(env, tmp_path, *extra, question=QUESTION, graph=None, out=None, scope=True):
    graph = graph or tmp_path / "graph.sqlite"
    out = out or tmp_path / "explorer.html"
    base = [str(env["db"]), str(graph), question, "--output", str(out)]
    if scope:
        base += ["--work", "Rigveda", "--reference", "10.129.6", "--limit", "3"]
    return base + [str(item) for item in extra]


def run_main(args):
    with patch("socket.socket", side_effect=AssertionError("unexpected network call")):
        return main(args)


def exits_with_usage_error(args, capsys):
    with pytest.raises(SystemExit) as caught:
        run_main(args)
    assert caught.value.code == 2
    assert capsys.readouterr().err.strip()


# Success paths -----------------------------------------------------------------------------------------

def test_basic_run_writes_standalone_html_and_populates_the_graph(env, tmp_path):
    out, graph = tmp_path / "explorer.html", tmp_path / "graph.sqlite"
    assert run_main(argv(env, tmp_path)) == 0
    page = Page(out.read_text(encoding="utf-8"))
    assert QUESTION in page.text
    assert all(name in page.ids for name in SECTIONS)
    assert len(page.ids) == len(set(page.ids))
    assert all(h.startswith("#") and h[1:] in page.ids for h in page.hrefs)
    assert "script" not in page.tags and "img" not in page.tags
    assert "Stopped at the configured follow-up budget (0)." in page.text
    snap = snapshot(graph)
    assert P6 in snap["passages"] and snap["claims"] == []
    assert any(item["passage_id"] == P6 for item in snap["mentions"])
    assert len(snap["history"]) == 1 and snap["history"][0]["record"]["review_status"] == "unreviewed"


def test_reviews_turn_the_verse_six_proposition_into_a_visible_claim(env, tmp_path):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    assert run_main(argv(env, tmp_path, "--reviews", reviews)) == 0
    snap = snapshot(tmp_path / "graph.sqlite")
    (claim,) = snap["claims"]
    assert claim["id"] == env["prop"]["id"] and claim["school"] == "Advaita"
    assert (claim["subject"], claim["object"]) == ("entity:this world's production", "entity:the gods")
    page = Page((tmp_path / "explorer.html").read_text(encoding="utf-8"))
    assert claim["id"] in page.text and env["prop"]["quote"] in page.text and "Reviewer A" in page.text


def test_bounded_followup_shows_questions_and_stop_reason(env, tmp_path):
    assert run_main(argv(env, tmp_path, "--follow", 1)) == 0
    page = Page((tmp_path / "explorer.html").read_text(encoding="utf-8"))
    assert FOLLOW_QUESTION in page.text
    assert all(reason in page.text for reason in QUEUE_REASONS)
    assert "Stopped at the configured follow-up budget (1)." in page.text


def test_filters_are_forwarded_to_the_study(env, tmp_path):
    args = argv(env, tmp_path, scope=False) + ["--work", "Rigveda", "--reference", "10.129.7", "--limit", "3"]
    assert run_main(args) == 0
    assert P7 in snapshot(tmp_path / "graph.sqlite")["passages"]


def test_annotations_are_ingested_as_confirmed_claims(env, tmp_path):
    prop = env["prop"]
    note = dict(passage_id=P6, quote=prop["quote"], start=prop["start"], subject=prop["subject"],
                object=prop["object"], relation="PRECEDES", school="Samkhya", reviewer="Annotator",
                version="a1", note="Manual reading")
    annotations = write_jsonl(tmp_path / "annotations.jsonl", [note])
    assert run_main(argv(env, tmp_path, "--annotations", annotations)) == 0
    (claim,) = snapshot(tmp_path / "graph.sqlite")["claims"]
    assert claim["school"] == "Samkhya" and claim["record"]["rule_id"] == "manual"
    page = Page((tmp_path / "explorer.html").read_text(encoding="utf-8"))
    assert "Samkhya" in page.text and "Annotator" in page.text


def test_papers_and_comparisons_are_attributed_in_the_page(env, tmp_path):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    paper = dict(id="paper-1", version="v1", title="Staged emergence", authors="A. Author",
                 citation="Author, A. (2020). Staged emergence. Journal of Tests.",
                 abstract="We describe staged emergence in early structure.", study_type="observational")
    papers = write_jsonl(tmp_path / "papers.jsonl", [paper])
    entry = dict(claim_id=env["prop"]["id"], paper_id="paper-1", paper_version="v1", excerpt="staged emergence",
                 method="Survey method text", finding="Ordering finding text", limitation="Limit text here",
                 reviewer="Reviewer Dana", note="Comparison note", category="analogy")
    comparisons = write_jsonl(tmp_path / "comparisons.jsonl", [entry])
    assert run_main(argv(env, tmp_path, "--reviews", reviews, "--papers", papers, "--comparisons", comparisons)) == 0
    text = Page((tmp_path / "explorer.html").read_text(encoding="utf-8")).text
    for needle in (paper["citation"], "Survey method text", "Ordering finding text", "Limit text here", "Reviewer Dana"):
        assert needle in text, needle


def test_repeated_runs_are_idempotent(env, tmp_path):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    args = argv(env, tmp_path, "--reviews", reviews)
    assert run_main(args) == 0
    first_graph, first_html = snapshot(tmp_path / "graph.sqlite"), (tmp_path / "explorer.html").read_bytes()
    assert run_main(args) == 0
    assert snapshot(tmp_path / "graph.sqlite") == first_graph
    assert (tmp_path / "explorer.html").read_bytes() == first_html
    assert len(first_graph["claims"]) == 1 and len(first_graph["claims"][0]["studies"]) == 1


def test_output_is_utf8_and_hostile_review_text_is_escaped(env, tmp_path):
    reviews = write_jsonl(tmp_path / "reviews.jsonl",
                          [review(env, reviewer="Ṛṣi <i>&</i> <script>alert(1)</script>")])
    assert run_main(argv(env, tmp_path, "--reviews", reviews)) == 0
    html = (tmp_path / "explorer.html").read_bytes().decode("utf-8")
    assert "<script" not in html.lower() and "<i>&</i>" not in html
    assert "Ṛṣi <i>&</i> <script>alert(1)</script>" in Page(html).text


def test_module_entry_point_runs_in_a_subprocess(env, tmp_path):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    command = [sys.executable, "-m", "research_engine.explore", *argv(env, tmp_path, "--reviews", reviews)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120,
                            env=dict(os.environ, PYTHONPATH=str(ROOT)))
    assert result.returncode == 0, result.stderr
    assert env["prop"]["id"] in Page((tmp_path / "explorer.html").read_text(encoding="utf-8")).text
    bad = subprocess.run([sys.executable, "-m", "research_engine.explore", "--follow", "9"], cwd=ROOT,
                         capture_output=True, text=True, timeout=60, env=dict(os.environ, PYTHONPATH=str(ROOT)))
    assert bad.returncode == 2 and bad.stderr.strip()


# Invalid input -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("follow", ["4", "-1", "abc", "1.5", "99"])
def test_invalid_follow_budget_exits_with_usage_error_and_writes_nothing(env, tmp_path, capsys, follow):
    exits_with_usage_error(argv(env, tmp_path, "--follow", follow), capsys)
    assert not (tmp_path / "explorer.html").exists()


@pytest.mark.parametrize("limit", ["abc", "1.5"])
def test_non_integer_limit_is_a_usage_error(env, tmp_path, capsys, limit):
    exits_with_usage_error(argv(env, tmp_path, "--limit", limit), capsys)


def test_missing_required_arguments_are_usage_errors(env, tmp_path, capsys):
    exits_with_usage_error([str(env["db"]), str(tmp_path / "g.sqlite"), QUESTION], capsys)
    exits_with_usage_error([str(env["db"]), str(tmp_path / "g.sqlite"), "--output", str(tmp_path / "o.html")], capsys)
    exits_with_usage_error([], capsys)


def test_reused_paths_are_rejected_without_touching_inputs(env, tmp_path, capsys):
    db = env["db"]
    before = db.read_bytes()
    out, graph = tmp_path / "explorer.html", tmp_path / "graph.sqlite"
    exits_with_usage_error([str(db), str(graph), QUESTION, "--output", str(db)], capsys)
    exits_with_usage_error([str(db), str(db), QUESTION, "--output", str(out)], capsys)
    exits_with_usage_error([str(db), str(graph), QUESTION, "--output", str(graph)], capsys)
    exits_with_usage_error([str(db), str(graph), QUESTION, "--output", str(db.parent / "." / db.name)], capsys)
    assert db.read_bytes() == before
    assert not out.exists() and not graph.exists()


@pytest.mark.parametrize("flag", ["--reviews", "--annotations", "--papers", "--comparisons"])
def test_output_may_not_overwrite_an_optional_input_file(env, tmp_path, capsys, flag):
    victim = tmp_path / "input.jsonl"
    victim.write_text("", encoding="utf-8")
    exits_with_usage_error(argv(env, tmp_path, flag, victim, out=victim), capsys)
    assert victim.read_text(encoding="utf-8") == ""


def test_missing_or_corrupt_corpus_database_is_a_usage_error(env, tmp_path, capsys):
    exits_with_usage_error([str(tmp_path / "absent.db"), str(tmp_path / "g.sqlite"), QUESTION,
                            "--output", str(tmp_path / "o.html")], capsys)
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_text("this is not a sqlite database", encoding="utf-8")
    exits_with_usage_error([str(corrupt), str(tmp_path / "g2.sqlite"), QUESTION, "--output", str(tmp_path / "o2.html")],
                           capsys)
    assert not (tmp_path / "o.html").exists() and not (tmp_path / "o2.html").exists()


def test_corrupt_graph_database_is_a_usage_error(env, tmp_path, capsys):
    graph = tmp_path / "graph.sqlite"
    graph.write_text("this is not a sqlite database", encoding="utf-8")
    exits_with_usage_error(argv(env, tmp_path, graph=graph), capsys)
    assert not (tmp_path / "explorer.html").exists()


@pytest.mark.parametrize("flag", ["--reviews", "--annotations", "--papers", "--comparisons"])
def test_missing_optional_files_are_usage_errors(env, tmp_path, capsys, flag):
    exits_with_usage_error(argv(env, tmp_path, flag, tmp_path / "absent.jsonl"), capsys)
    assert not (tmp_path / "explorer.html").exists()


@pytest.mark.parametrize("flag", ["--reviews", "--annotations", "--papers", "--comparisons"])
@pytest.mark.parametrize("content", ["{not json}\n", "[1, 2]\n", "\"text\"\n"])
def test_malformed_jsonl_is_a_usage_error(env, tmp_path, capsys, flag, content):
    bad = tmp_path / "bad.jsonl"
    bad.write_text(content, encoding="utf-8")
    exits_with_usage_error(argv(env, tmp_path, flag, bad), capsys)
    assert not (tmp_path / "explorer.html").exists()


def test_invalid_review_entries_are_usage_errors(env, tmp_path, capsys):
    unknown_kind = write_jsonl(tmp_path / "r1.jsonl", [dict(kind="mystery")])
    exits_with_usage_error(argv(env, tmp_path, "--reviews", unknown_kind), capsys)
    wrong_id = write_jsonl(tmp_path / "r2.jsonl", [review(env, proposition_id="0" * 64)])
    exits_with_usage_error(argv(env, tmp_path, "--reviews", wrong_id), capsys)
    assert not (tmp_path / "explorer.html").exists()


def test_invalid_paper_is_a_usage_error(env, tmp_path, capsys):
    papers = write_jsonl(tmp_path / "papers.jsonl", [dict(id="p", version="v1")])
    exits_with_usage_error(argv(env, tmp_path, "--papers", papers), capsys)
    assert not (tmp_path / "explorer.html").exists()


def test_invalid_annotation_is_a_usage_error_and_leaves_the_graph_empty(env, tmp_path, capsys):
    prop = env["prop"]
    note = dict(passage_id=P6, quote=prop["quote"], start=prop["start"] + 1, subject=prop["subject"],
                object=prop["object"], relation="PRECEDES", school="Samkhya", reviewer="A", version="a1", note="n")
    annotations = write_jsonl(tmp_path / "annotations.jsonl", [note])
    exits_with_usage_error(argv(env, tmp_path, "--annotations", annotations), capsys)
    assert not (tmp_path / "explorer.html").exists()
    assert snapshot(tmp_path / "graph.sqlite")["claims"] == []


def test_output_in_a_missing_directory_is_a_usage_error(env, tmp_path, capsys):
    exits_with_usage_error(argv(env, tmp_path, out=tmp_path / "missing" / "explorer.html"), capsys)


def test_comparison_failure_keeps_ingested_study_but_writes_no_page(env, tmp_path, capsys):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    paper = dict(id="paper-1", version="v1", title="T", authors="A", citation="C", abstract="Abstract text here",
                 study_type="observational")
    papers = write_jsonl(tmp_path / "papers.jsonl", [paper])
    entry = dict(claim_id="no-such-claim", paper_id="paper-1", paper_version="v1", excerpt="Abstract text",
                 method="m", finding="f", limitation="l", reviewer="r", note="n", category="analogy")
    comparisons = write_jsonl(tmp_path / "comparisons.jsonl", [entry])
    exits_with_usage_error(argv(env, tmp_path, "--reviews", reviews, "--papers", papers, "--comparisons", comparisons),
                           capsys)
    assert not (tmp_path / "explorer.html").exists()
    snap = snapshot(tmp_path / "graph.sqlite")
    assert P6 in snap["passages"] and len(snap["claims"]) == 1


def test_comparison_against_an_unconfirmed_claim_is_rejected(env, tmp_path, capsys):
    paper = dict(id="paper-1", version="v1", title="T", authors="A", citation="C", abstract="Abstract text here",
                 study_type="observational")
    papers = write_jsonl(tmp_path / "papers.jsonl", [paper])
    entry = dict(claim_id=env["prop"]["id"], paper_id="paper-1", paper_version="v1", excerpt="Abstract text",
                 method="m", finding="f", limitation="l", reviewer="r", note="n", category="analogy")
    comparisons = write_jsonl(tmp_path / "comparisons.jsonl", [entry])
    exits_with_usage_error(argv(env, tmp_path, "--papers", papers, "--comparisons", comparisons), capsys)
    assert not (tmp_path / "explorer.html").exists()


def test_comparison_with_wrong_paper_version_is_rejected(env, tmp_path, capsys):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    paper = dict(id="paper-1", version="v1", title="T", authors="A", citation="C", abstract="Abstract text here",
                 study_type="observational")
    papers = write_jsonl(tmp_path / "papers.jsonl", [paper])
    entry = dict(claim_id=env["prop"]["id"], paper_id="paper-1", paper_version="v2", excerpt="Abstract text",
                 method="m", finding="f", limitation="l", reviewer="r", note="n", category="analogy")
    comparisons = write_jsonl(tmp_path / "comparisons.jsonl", [entry])
    exits_with_usage_error(argv(env, tmp_path, "--reviews", reviews, "--papers", papers, "--comparisons", comparisons),
                           capsys)
    assert not (tmp_path / "explorer.html").exists()


def test_comparisons_without_papers_are_rejected(env, tmp_path, capsys):
    reviews = write_jsonl(tmp_path / "reviews.jsonl", [review(env)])
    entry = dict(claim_id=env["prop"]["id"], paper_id="paper-1", paper_version="v1", excerpt="Abstract",
                 method="m", finding="f", limitation="l", reviewer="r", note="n", category="analogy")
    comparisons = write_jsonl(tmp_path / "comparisons.jsonl", [entry])
    exits_with_usage_error(argv(env, tmp_path, "--reviews", reviews, "--comparisons", comparisons), capsys)
    assert not (tmp_path / "explorer.html").exists()
