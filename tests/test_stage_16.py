"""T16: field_benchmark.run/main, the frozen hand-labelled gold file and the runtime demo example."""
import copy
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from research_engine import adjudication, benchmark_metrics, field_benchmark, reach, traces

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests" / "field_gold.json"
DEMO = ROOT / "examples" / "field_reasoning.json"
GOLD_SHA256 = "ecec7e0893dcccf0266730f6c667ba06684a6528f64f0ac9caba2f4be505ffb5"
PASSAGE_FIELDS = {"id", "source_id", "work", "edition", "translator", "reference", "line_start", "line_end",
                  "quality", "content_type", "quality_flags", "text"}
SCORE_KEYS = {"tp", "fp", "fn", "precision", "recall", "f1"}
EMPTY_SCORE = dict(tp=0, fp=0, fn=0, precision=None, recall=None, f1=None)
MANIFEST = {m["source_id"]: m for m in json.loads((ROOT / "hindu_scriptures_v1" / "manifest.json").read_text("utf-8"))}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_lines(source_id):
    path = ROOT / "hindu_scriptures_v1" / MANIFEST[source_id]["source_file"]
    return path.read_text(encoding="utf-8").split("\n")


def passage(pid, text, line=1, source="fixture_unit", **changes):
    item = dict(id=pid, source_id=source, work="Unit work", edition="unit edition", translator="none",
                reference=f"unit {line}", line_start=line, line_end=line, quality="digital_transcription",
                content_type="translation", quality_flags=[], text=text)
    item.update(changes)
    return item


def x_case(name, passages, expected):
    return dict(case=name, passages={p["id"]: p for p in passages}, expected=expected)


def record(rid, pid, text, quote, subject, relation, obj, source="fixture_unit"):
    start = text.index(quote)
    return dict(version=1, rule_id="clause-v1", rule_version=1, passage_id=pid, reference="unit", source_id=source,
                edition="unit edition", attribution="none", quote=quote, start=start, end=start + len(quote),
                subject=subject, relation=relation, object=obj, polarity="positive", modality="asserted",
                decision="accept", reason="The sentence directly affirms the relation.", id=rid,
                checks=dict(quote_start=1, quote_end=1, transcription_match=True), reviews=[],
                review_status="unreviewed",
                analysis=dict(left=subject, predicate=relation.lower(), right=obj, relation=relation, reverse=False,
                              negative=False, simple=True), speaker=None)


def r_case(name, edges, confirm, expected, school="Advaita", extra_votes=()):
    """edges: (rid, subject, relation, object); one passage per edge, sentence 'S relation O.'"""
    passages, records, votes = [], [], []
    for index, (rid, subject, relation, obj) in enumerate(edges, 1):
        text = f"{subject} {relation.lower()} {obj}."
        passages.append(passage(f"{name}:{index}", text, index))
        records.append(record(rid, f"{name}:{index}", text, text, subject, relation, obj))
        if rid in confirm:
            votes.append(dict(id=rid, quote=text, reviewer="Unit reviewer", school=school, decision="confirm"))
    votes.extend(extra_votes)
    return dict(case=name, passages={p["id"]: p for p in passages}, records=records, votes=votes, expected=expected)


def suite(extraction=(), reasoning=()):
    return dict(extraction=list(extraction), reasoning=list(reasoning))


def hook_sorted(pairs):
    keys = [k for k, _ in pairs]
    assert keys == sorted(keys), keys
    return dict(pairs)


# ------------------------------------------------------------------------------ the frozen gold file

def test_gold_file_is_frozen():
    assert hashlib.sha256(GOLD.read_bytes()).hexdigest() == GOLD_SHA256


def test_gold_has_the_documented_schema():
    data = load(GOLD)
    assert set(data) == {"extraction", "reasoning"}
    names = [c["case"] for c in data["extraction"] + data["reasoning"]]
    assert all(isinstance(n, str) and n for n in names) and len(names) == len(set(names))
    for item in data["extraction"]:
        assert set(item) == {"case", "passages", "expected"}
        for pid, p in item["passages"].items():
            assert pid == p["id"] and set(p) == PASSAGE_FIELDS
            assert isinstance(p["text"], str) and p["text"] and isinstance(p["quality_flags"], list)
        for label in item["expected"]:
            pid, start, end, subject, relation, obj = label
            text = item["passages"][pid]["text"]
            assert type(start) is int and type(end) is int and 0 <= start < end <= len(text)
            assert text[start:end].endswith((".", "!", "?")) and (start == 0 or text[start - 1].isspace())
            assert all(isinstance(v, str) and v for v in (subject, relation, obj))
    for item in data["reasoning"]:
        assert set(item) == {"case", "passages", "records", "votes", "expected"}
        for pid, p in item["passages"].items():
            assert pid == p["id"] and set(p) == PASSAGE_FIELDS
        for label in item["expected"]:
            source, school, subject, relation, obj, steps = label
            assert isinstance(steps, list) and len(steps) >= 2 and relation in {
                "PRECEDES", "CAUSAL_PATH", "CAUSE_THEN_ORDER", "PART_OF_CAUSE"}


def test_gold_excerpts_are_exact_attributed_slices_of_the_bundled_sources():
    data = load(GOLD)
    checked = 0
    for item in data["extraction"] + data["reasoning"]:
        for p in item["passages"].values():
            if p["source_id"] not in MANIFEST:
                assert p["source_id"].startswith("fixture_")
                continue
            source = MANIFEST[p["source_id"]]
            lines = source_lines(p["source_id"])
            assert p["text"] == "\n".join(lines[p["line_start"] - 1:p["line_end"]]).strip()
            for field in ("work", "edition", "translator", "quality", "content_type"):
                assert p[field] == source[field], (p["id"], field)
            assert p["id"] == f"{p['source_id']}:{p['line_start']}-{p['line_end']}"
            if p["content_type"] != "translation":
                assert "mixed_or_secondary_content" in p["quality_flags"]
            checked += 1
    assert checked >= 10 and len({p["source_id"] for c in data["extraction"] for p in c["passages"].values()
                                  if p["source_id"] in MANIFEST}) >= 5


def test_gold_covers_varied_cases_without_prior_fixtures_or_demo_text():
    data = load(GOLD)
    labels = [label for item in data["extraction"] for label in item["expected"]]
    assert {label[4] for label in labels} == {"CAUSES", "PRECEDES", "PART_OF", "DEPENDS_ON", "IS_DISTINCT_FROM"}
    assert sum(1 for item in data["extraction"] if not item["expected"]) >= 2, "abstention cases"
    assert len(data["extraction"]) >= 8 and len(data["reasoning"]) >= 5
    relations = {label[3] for item in data["reasoning"] for label in item["expected"]}
    assert relations == {"PRECEDES", "CAUSAL_PATH", "CAUSE_THEN_ORDER", "PART_OF_CAUSE"}
    alternatives = False
    for item in data["reasoning"]:
        keys = [tuple(label[:5]) for label in item["expected"]]
        alternatives |= len(keys) != len(set(keys))
    assert alternatives, "an alternative-proof case"
    assert any(len(item["records"]) > 6 and len(item["expected"]) <= 1 for item in data["reasoning"]), "invalid joins"
    quotes = {item["passages"][label[0]]["text"][label[1]:label[2]] for item in data["extraction"]
              for label in item["expected"]}
    prior = "\n".join(p.read_text("utf-8") for p in (ROOT / "tests").glob("test_*.py")
                      if not p.name.startswith(("test_stage_", "test_field_")))
    assert not [q for q in quotes if q in prior]
    texts = {p["text"] for item in data["extraction"] + data["reasoning"] for p in item["passages"].values()}
    assert not any(text for text in texts if text in prior)
    for item in data["extraction"] + data["reasoning"]:
        for p in item["passages"].values():
            assert not (p["source_id"] == "bhagavad_gita_arnold" and p["line_start"] <= 578 and p["line_end"] >= 576)


def test_gold_is_disjoint_from_the_runtime_demo():
    demo, gold = load(DEMO), load(GOLD)
    demo_texts = {p["text"] for c in demo["extraction"] + demo["reasoning"] for p in c["passages"].values()}
    gold_texts = {p["text"] for c in gold["extraction"] + gold["reasoning"] for p in c["passages"].values()}
    assert not demo_texts & gold_texts


# ------------------------------------------------------------------------------------ metrics through run

def test_empty_suites_yield_empty_scores():
    assert field_benchmark.run(suite()) == dict(extraction=EMPTY_SCORE, reasoning=EMPTY_SCORE)
    assert field_benchmark.run(suite(extraction=[x_case("e", [passage("p", "Fire is hot.")], [])],
                                     reasoning=[r_case("r", [("a", "Seed", "PRECEDES", "Tree")], [], [])])) == dict(
        extraction=EMPTY_SCORE, reasoning=EMPTY_SCORE)


def test_extraction_scores_match_hand_calculation():
    p = passage("p1", "Fire causes smoke. Rain does not cause drought. Dawn precedes noon.")
    exact = ["p1", 0, 18, "Fire", "CAUSES", "smoke"]
    begin = p["text"].index("Dawn precedes noon.")
    second = ["p1", begin, begin + len("Dawn precedes noon."), "Dawn", "PRECEDES", "noon"]
    rain = p["text"].index("Rain does")
    perfect = field_benchmark.run(suite([x_case("c", [p], [exact, second])]))
    assert perfect["extraction"] == dict(tp=2, fp=0, fn=0, precision=1.0, recall=1.0, f1=1.0)
    missing = field_benchmark.run(suite([x_case("c", [p], [exact, second, ["p1", rain, begin - 1, "Rain", "CAUSES", "drought"]])]))
    assert missing["extraction"] == dict(tp=2, fp=0, fn=1, precision=1.0, recall=2 / 3, f1=2 * 2 / (2 * 2 + 0 + 1))
    wrong = field_benchmark.run(suite([x_case("c", [p], [exact, ["p1", begin, begin + 19, "Dawn", "PRECEDES", "dusk"]])]))
    assert wrong["extraction"] == dict(tp=1, fp=1, fn=1, precision=0.5, recall=0.5, f1=0.5)
    nothing = field_benchmark.run(suite([x_case("c", [p], [])]))
    assert nothing["extraction"] == dict(tp=0, fp=2, fn=0, precision=0.0, recall=None, f1=0.0)
    assert perfect["reasoning"] == EMPTY_SCORE


def test_extraction_cases_are_scored_separately_by_case_name_and_summed():
    p = passage("p1", "Fire causes smoke.")
    label = ["p1", 0, 18, "Fire", "CAUSES", "smoke"]
    result = field_benchmark.run(suite([x_case("a", [p], [label]), x_case("b", [copy.deepcopy(p)], [])]))
    assert result["extraction"] == dict(tp=1, fp=1, fn=0, precision=0.5, recall=1.0, f1=2 / 3)
    swapped = field_benchmark.run(suite([x_case("a", [p], []), x_case("b", [copy.deepcopy(p)], [label])]))
    assert swapped["extraction"] == result["extraction"]


def test_extraction_uses_extract_all_continuity_and_exact_substring_verification():
    first, second = passage("p1", "Fire causes smoke.", 1), passage("p2", "It causes haze. Haze causes rain.", 2)
    labels = [["p1", 0, 18, "Fire", "CAUSES", "smoke"], ["p2", 0, 15, "smoke", "CAUSES", "haze"],
              ["p2", 16, 33, "Haze", "CAUSES", "rain"]]
    assert second["text"][16:33] == "Haze causes rain."
    assert field_benchmark.run(suite([x_case("chain", [first, second], labels)]))["extraction"] == dict(
        tp=3, fp=0, fn=0, precision=1.0, recall=1.0, f1=1.0)


def test_reasoning_scores_match_hand_calculation():
    chain = r_case("t", [("a", "Dawn", "PRECEDES", "Noon"), ("b", "Noon", "PRECEDES", "Dusk")], ["a", "b"],
                   [["fixture_unit", "Advaita", "entity:dawn", "PRECEDES", "entity:dusk", ["a", "b"]]])
    assert field_benchmark.run(suite(reasoning=[chain]))["reasoning"] == dict(
        tp=1, fp=0, fn=0, precision=1.0, recall=1.0, f1=1.0)
    wrong = copy.deepcopy(chain)
    wrong["expected"] = [["fixture_unit", "Advaita", "entity:dawn", "PRECEDES", "entity:dusk", ["b", "a"]],
                         ["fixture_unit", "Advaita", "entity:dawn", "PRECEDES", "entity:noon", ["a", "b"]]]
    assert field_benchmark.run(suite(reasoning=[wrong]))["reasoning"] == dict(
        tp=0, fp=1, fn=2, precision=0.0, recall=0.0, f1=0.0)
    unlabeled = copy.deepcopy(chain)
    unlabeled["expected"] = []
    assert field_benchmark.run(suite(reasoning=[unlabeled]))["reasoning"] == dict(
        tp=0, fp=1, fn=0, precision=0.0, recall=None, f1=0.0)


def test_reasoning_invalid_joins_and_unconfirmed_steps_give_no_multi_step_proofs():
    cases = [
        r_case("school", [("a", "Mist", "CAUSES", "Rain"), ("b", "Rain", "CAUSES", "Flood"),
                          ("c", "Flood", "CAUSES", "Famine")], ["a", "c"], [],
               extra_votes=[dict(id="b", quote="Rain causes Flood.", reviewer="Unit", school="Samkhya",
                                 decision="confirm")]),
        r_case("unconfirmed", [("a", "Rust", "CAUSES", "Decay"), ("b", "Decay", "CAUSES", "Ruin"),
                               ("c", "Ruin", "CAUSES", "Dust")], ["a", "c"], []),
        r_case("cycle", [("a", "Ash", "PRECEDES", "Smoke"), ("b", "Smoke", "PRECEDES", "Ash")], ["a", "b"], []),
        r_case("direct", [("a", "Seed", "PRECEDES", "Sprout")], ["a"], []),
    ]
    assert field_benchmark.run(suite(reasoning=cases))["reasoning"] == EMPTY_SCORE


def test_reasoning_alternative_proofs_are_counted_individually():
    edges = [("a", "Hunger", "CAUSES", "Anger"), ("b", "Anger", "CAUSES", "Ruin"), ("c", "Hunger", "CAUSES", "Theft"),
             ("d", "Theft", "CAUSES", "Ruin"), ("e", "Ruin", "CAUSES", "Sorrow")]
    both = [["fixture_unit", "Advaita", "entity:hunger", "CAUSAL_PATH", "entity:sorrow", ["a", "b", "e"]],
            ["fixture_unit", "Advaita", "entity:hunger", "CAUSAL_PATH", "entity:sorrow", ["c", "d", "e"]]]
    result = field_benchmark.run(suite(reasoning=[r_case("alt", edges, list("abcde"), both[:1])]))
    assert result["reasoning"] == dict(tp=1, fp=1, fn=0, precision=0.5, recall=1.0, f1=2 / 3)
    result = field_benchmark.run(suite(reasoning=[r_case("alt", edges, list("abcde"), both)]))
    assert result["reasoning"]["tp"] == 2 and result["reasoning"]["fp"] == 0


def test_predictions_never_depend_on_labels():
    data = load(GOLD)
    base = field_benchmark.run(data)
    predicted = {k: base[k]["tp"] + base[k]["fp"] for k in ("extraction", "reasoning")}
    expected = {k: base[k]["tp"] + base[k]["fn"] for k in ("extraction", "reasoning")}
    assert expected == {"extraction": sum(len(c["expected"]) for c in data["extraction"]),
                        "reasoning": sum(len(c["expected"]) for c in data["reasoning"])}
    for variant in ("cleared", "shifted"):
        changed = copy.deepcopy(data)
        for c in changed["extraction"]:
            c["expected"] = [] if variant == "cleared" else [[l[0], l[1], l[2], "ZZZ", *l[4:]] for l in c["expected"]]
        for c in changed["reasoning"]:
            c["expected"] = [] if variant == "cleared" else [[*l[:5], list(reversed(l[5]))] for l in c["expected"]]
        result = field_benchmark.run(changed)
        for key in ("extraction", "reasoning"):
            assert result[key]["tp"] == 0 and result[key]["fp"] == predicted[key]
            assert result[key]["fn"] == (0 if variant == "cleared" else expected[key])


def test_run_over_gold_is_deterministic_order_independent_and_non_mutating():
    data = load(GOLD)
    before = copy.deepcopy(data)
    first = field_benchmark.run(data)
    assert data == before and set(first) == {"extraction", "reasoning"}
    assert all(set(first[k]) == SCORE_KEYS for k in first)
    shuffled = copy.deepcopy(data)
    for key in ("extraction", "reasoning"):
        shuffled[key].reverse()
        for item in shuffled[key]:
            item["expected"].reverse()
            item["passages"] = dict(reversed(list(item["passages"].items())))
    assert field_benchmark.run(shuffled) == first == field_benchmark.run(copy.deepcopy(data))
    for key in first:
        assert first[key] == benchmark_metrics.score([("x",)] * first[key]["tp"] + [("m", i) for i in range(first[key]["fn"])],
                                                     [("x",)] * first[key]["tp"] + [("p", i) for i in range(first[key]["fp"])])


# --------------------------------------------------------------------------------------- validation

def valid():
    return suite([x_case("e", [passage("p1", "Fire causes smoke.")], [["p1", 0, 18, "Fire", "CAUSES", "smoke"]])],
                 [r_case("r", [("a", "Seed", "PRECEDES", "Tree")], ["a"], [])])


def mutate(path, value=None, delete=False):
    data = valid()
    target = data
    for key in path[:-1]:
        target = target[key]
    if delete:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return data


@pytest.mark.parametrize("data", [None, [], "x", 5, {}, {"extraction": []}, {"reasoning": []},
                                  {"extraction": {}, "reasoning": []}, {"extraction": [], "reasoning": None}])
def test_malformed_suites_raise_value_error(data):
    with pytest.raises(ValueError):
        field_benchmark.run(data)


@pytest.mark.parametrize("path,value,delete", [
    (("extraction", 0, "case"), None, True), (("extraction", 0, "case"), 5, False),
    (("extraction", 0, "passages"), None, True), (("extraction", 0, "passages"), [], False),
    (("extraction", 0, "expected"), None, True), (("extraction", 0, "expected"), "x", False),
    (("extraction", 0, "expected"), [["p1", 0, 18, "Fire", "CAUSES"]], False),
    (("extraction", 0, "expected"), [["p1", 0, 18, "Fire", "CAUSES", "smoke", "x"]], False),
    (("extraction", 0, "expected"), [["p9", 0, 18, "Fire", "CAUSES", "smoke"]], False),
    (("extraction", 0, "expected"), [["p1", "0", 18, "Fire", "CAUSES", "smoke"]], False),
    (("extraction", 0, "expected"), [["p1", 19, 18, "Fire", "CAUSES", "smoke"]], False),
    (("extraction", 0, "expected"), [["p1", 0, 99, "Fire", "CAUSES", "smoke"]], False),
    (("extraction", 0, "expected"), [["p1", 0, 18, 5, "CAUSES", "smoke"]], False),
    (("extraction", 0, "expected"), ["p1"], False),
    (("extraction", 0, "passages", "p1", "text"), None, True), (("extraction", 0, "passages", "p1", "text"), 5, False),
    (("extraction", 0, "passages", "p1", "id"), "other", False),
    (("extraction", 0, "passages", "p1", "work"), None, True),
    (("reasoning", 0, "records"), None, True), (("reasoning", 0, "records"), {}, False),
    (("reasoning", 0, "votes"), None, True), (("reasoning", 0, "votes"), "x", False),
    (("reasoning", 0, "expected"), [["s", "Advaita", "entity:a", "PRECEDES", "entity:b"]], False),
    (("reasoning", 0, "expected"), [["s", "Advaita", "entity:a", "PRECEDES", "entity:b", "ab"]], False),
    (("reasoning", 0, "records", 0, "passage_id"), "missing", False),
    (("reasoning", 0, "votes", 0, "id"), "missing", False),
    (("reasoning", 0, "votes", 0, "quote"), "other quote", False),
    (("reasoning", 0, "votes", 0, "decision"), "maybe", False),
])
def test_invalid_cases_raise_value_error(path, value, delete):
    with pytest.raises(ValueError):
        field_benchmark.run(mutate(path, value, delete))


def test_valid_base_suite_runs_and_duplicate_case_names_are_rejected():
    assert field_benchmark.run(valid())["extraction"]["tp"] == 1
    data = valid()
    data["extraction"].append(copy.deepcopy(data["extraction"][0]))
    with pytest.raises(ValueError):
        field_benchmark.run(data)
    data = valid()
    data["reasoning"].append(copy.deepcopy(data["reasoning"][0]))
    with pytest.raises(ValueError):
        field_benchmark.run(data)


# ------------------------------------------------------------------------------------------- the CLI

def run_cli(*args, cwd=ROOT):
    env = dict(os.environ, PYTHONHASHSEED="random")
    return subprocess.run([sys.executable, "-m", "research_engine.field_benchmark", *map(str, args)], cwd=cwd,
                          capture_output=True, env=env, timeout=240)


def assert_failure(proc):
    err = proc.stderr.decode("utf-8", "replace")
    assert proc.returncode == 2 and proc.stdout == b"" and err.strip() and "Traceback" not in err


def test_cli_default_path_prints_sorted_json_equal_to_run():
    proc = run_cli()
    assert proc.returncode == 0 and proc.stderr == b"" and proc.stdout.endswith(b"\n")
    result = json.loads(proc.stdout.decode("utf-8"), object_pairs_hook=hook_sorted)
    assert result == field_benchmark.run(load(GOLD)) and set(result) == {"extraction", "reasoning"}
    assert run_cli().stdout == proc.stdout and run_cli(GOLD).stdout == proc.stdout


def test_cli_custom_path_and_empty_suite(tmp_path):
    path = tmp_path / "suite.json"
    path.write_text(json.dumps(suite(), ensure_ascii=False), encoding="utf-8")
    proc = run_cli(path)
    assert proc.returncode == 0 and json.loads(proc.stdout) == dict(extraction=EMPTY_SCORE, reasoning=EMPTY_SCORE)
    path.write_text(json.dumps(valid(), ensure_ascii=False), encoding="utf-8")
    assert json.loads(run_cli(path).stdout) == field_benchmark.run(valid())


def test_cli_failures_exit_2_with_stderr_only(tmp_path):
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    wrong_shape = tmp_path / "shape.json"
    wrong_shape.write_text("[]", encoding="utf-8")
    bad_schema = tmp_path / "schema.json"
    bad_schema.write_text(json.dumps(mutate(("extraction", 0, "expected"), [["p9", 0, 1, "a", "b", "c"]])), "utf-8")
    not_utf8 = tmp_path / "latin.json"
    not_utf8.write_bytes(b'{"extraction": [], "reasoning": [], "x": "\xe9"}')
    for target in (bad_json, wrong_shape, bad_schema, not_utf8, tmp_path / "missing.json", tmp_path):
        assert_failure(run_cli(target))
    assert_failure(run_cli(GOLD, GOLD))
    assert_failure(run_cli("--no-such-flag"))


def test_main_returns_status_codes_in_process(tmp_path, capsys):
    assert field_benchmark.main([str(GOLD)]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == field_benchmark.run(load(GOLD)) and captured.err == ""
    assert field_benchmark.main([str(tmp_path / "missing.json")]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.strip()


# --------------------------------------------------------------------- the runtime demo (examples)

def gita_case(demo):
    cases = [c for c in demo["reasoning"] if any(p["source_id"] == "bhagavad_gita_arnold" for p in c["passages"].values())]
    assert len(cases) >= 1, "the demo must contain the Gita reasoning case"
    return cases[0]


def test_demo_uses_the_documented_schema_and_runs():
    demo = load(DEMO)
    assert set(demo) == {"extraction", "reasoning"} and isinstance(demo["extraction"], list)
    result = field_benchmark.run(demo)
    assert set(result) == {"extraction", "reasoning"}


def test_demo_fragments_are_exact_separate_gita_lines_576_to_578():
    case = gita_case(load(DEMO))
    passages = sorted(case["passages"].values(), key=lambda p: p["line_start"])
    assert len(passages) == 3 and len({p["id"] for p in passages}) == 3
    lines = source_lines("bhagavad_gita_arnold")
    manifest = MANIFEST["bhagavad_gita_arnold"]
    for number, p in zip((576, 577, 578), passages):
        assert (p["line_start"], p["line_end"]) == (number, number)
        assert p["text"] == lines[number - 1].strip()
        assert str(number) in p["reference"]
        for field in ("work", "edition", "translator", "quality", "content_type"):
            assert p[field] == manifest[field]
    assert "fierce passion" in passages[1]["text"]
    assert "attraction" in passages[0]["text"].casefold() and "recklessness" in passages[2]["text"].casefold()


def test_demo_labels_fragments_manual_and_decisions_illustrative_without_review_claims():
    text = DEMO.read_text(encoding="utf-8").casefold()
    assert "manual" in text and "illustrative" in text
    assert not re.search(r"independent(?:ly)?\s+(?:human\s+)?review", text)
    assert not re.search(r"blind(?:ly)?\s+review", text)


def test_demo_records_are_explicit_causes_with_exact_quotes_and_confirm_votes():
    case = gita_case(load(DEMO))
    records, votes, passages = case["records"], case["votes"], case["passages"]
    assert len(records) == 3 and all(r["relation"] == "CAUSES" and r["decision"] == "accept" for r in records)
    for r in records:
        text = passages[r["passage_id"]]["text"]
        assert text[r["start"]:r["end"]] == r["quote"]
    by_passage = {passages[r["passage_id"]]["line_start"]: r for r in records}
    assert sorted(by_passage) == [576, 577, 578]
    assert by_passage[577]["object"] == "passion" and "fierce passion" in by_passage[577]["quote"]
    assert [by_passage[n]["subject"].casefold() for n in (576, 577)] == ["attraction", "desire"]
    assert by_passage[578]["object"].casefold() == "recklessness"
    assert len(votes) == 3 and {v["decision"] for v in votes} == {"confirm"}
    assert {v["id"] for v in votes} == {r["id"] for r in records}


def test_demo_reproduces_one_exact_three_step_proof_through_real_adjudication_and_traces():
    case = gita_case(load(DEMO))
    records = adjudication.apply(case["records"], case["votes"])
    assert [r["review_status"] for r in records] == ["confirmed"] * 3
    measured = reach.measure(case["passages"], records, len(case["passages"]))
    proofs = traces.trace(measured["edges"], records)
    paths = [p for p in proofs if len(p["steps"]) == 3]
    assert len(paths) == 1 and len(proofs) == 4
    [path] = paths
    assert (path["relation"], path["subject"], path["object"]) == ("CAUSAL_PATH", "entity:attraction", "entity:recklessness")
    assert path["source_id"] == "bhagavad_gita_arnold" and path["school"].strip()
    by_id = {r["id"]: r for r in records}
    ordered = [by_id[step] for step in path["steps"]]
    assert [passages_line(case, r) for r in ordered] == [576, 577, 578]
    assert [e["quote"] for e in path["evidence"]] == [r["quote"] for r in ordered]
    assert path["passages"] == [r["passage_id"] for r in ordered]
    assert [(r["subject"].casefold(), r["object"].casefold()) for r in ordered][0] == ("attraction", "desire")
    assert not [p for p in proofs if p["relation"] == "CAUSES" and p["object"] == "entity:recklessness"
                and p["subject"] == "entity:attraction"]
    assert sorted(len(p["steps"]) for p in proofs) == [1, 1, 1, 3]


def passages_line(case, record):
    return case["passages"][record["passage_id"]]["line_start"]


def test_demo_benchmark_expects_exactly_that_path_and_scores_it():
    demo = load(DEMO)
    case = gita_case(demo)
    assert len(case["expected"]) == 1
    source, school, subject, relation, obj, steps = case["expected"][0]
    assert (source, subject, relation, obj) == ("bhagavad_gita_arnold", "entity:attraction", "CAUSAL_PATH",
                                                "entity:recklessness") and len(steps) == 3
    only = dict(extraction=[], reasoning=[case])
    assert field_benchmark.run(only)["reasoning"] == dict(tp=1, fp=0, fn=0, precision=1.0, recall=1.0, f1=1.0)


def test_readme_documents_the_field_workflow_benchmark_and_p13_procedure():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    lowered = text.lower()
    for needle in ("python3 -m research_engine.field_benchmark", "python3 -m research_engine.field_atlas",
                   "--store", "--html", "--votes", "--heldout", "examples/field_reasoning.json",
                   "tests/field_gold.json", "P13", "invalidat", "blind", "precision", "recall", "coverage",
                   "limit", "dashboard", "replay"):
        assert needle.lower() in lowered, needle
    assert "## Field Atlas" in text and "### Reserve and score a Field Atlas packet under P13" in text
    assert re.search(r"external|outside", lowered) and re.search(r"illustrative", lowered)
