# Origin-language results on the development cases

These results cover the 30 development cases in `tests/origin_development.json` only.
Independent evaluation has not run. The reserved set `tests/origin_reserved.json` stayed closed and was never read.
Labels are provisional. No expectation changed after answers were seen.

## Settings

- Call: `research_engine.workflow.study(database, question)` with `limit=5`, `work=None`, `reference=None`, `follow=0`.
- Index: `research_engine.corpus.build_index(database)` on `hindu_scriptures_v1`, in a temporary file.
- Index options: `include_ocr=False`, `include_noncommercial=False`. 28138 passages. Tokenizer `porter unicode61`.
- Input SHA-256: `chunks_text.jsonl` 72a05cd0…, `manifest.json` 8bee798d…, `schema.json` 9837ce9a…. They equal the baseline inputs.
- Offline and deterministic. No network, model or API calls.
- Clause comparison: for each expected passage, `retrieval.evidence` on a read-only SQLite connection (`mode=ro`).
  `origin_text.extract(row, Verifier(DEFAULT_CORPUS, run["index"]))` gives the new clauses.
  `fieldwork.extract(row, verifier)` gives the original clauses. They equal the quotes in `examples/origin_before.json`.
- Code was not tuned. Tests were not changed. `examples/origin_before.json` and `examples/origin_baseline.json` are unchanged.

## Files

- `examples/origin_current.json`: full Q0 study with the current engine.
- `examples/origin_after.json`: 30 cases in the order and fields of `examples/origin_before.json`, plus `totals`.
  `proposed` is `analysis.origins.proposed`, or `[]` when the study has no `origins`.
  Each clause stores `origin` as `subject` and `result` as `object`. `predicate` is the exact verb token.
  `kind`, `flags`, `start`, `end` and `checks` come from `origin_text.extract`. Every `decision` is `unreviewed`.
- Reviewer worksheet: `examples/origin_review.json`. Its `reviewer_worksheet` is still empty and `pending`.

## Reproduction

```sh
python3 -m research_engine build corpus.db
python3 -m research_engine research corpus.db "How do the texts describe the relationship between consciousness and matter?" > origin_current.json
python3 -m research_engine research corpus.db "What does the Mahabharata say arises from consciousness?" > q1.json
```

The 30-case rerun used this script, run from the repository root as `python3 rerun.py . notes.json`:

```python
"""Rerun the 30 development cases and write examples/origin_current.json and examples/origin_after.json."""
import json, sqlite3, sys, tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
from research_engine import corpus, fieldwork, origin_text, retrieval, workflow
from research_engine.verify import Verifier

Q0 = "How do the texts describe the relationship between consciousness and matter?"
cases = json.loads((ROOT / "tests/origin_development.json").read_text(encoding="utf-8"))
before = json.loads((ROOT / "examples/origin_before.json").read_text(encoding="utf-8"))
KEYS = ("found", "expected", "counter_found", "counter_expected", "duplicates", "abstentions")

def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def totals(entries):
    t = Counter()
    for case, entry in zip(cases, entries):
        ids = entry["ids"]
        t["found"] += len(set(case["expected_ids"]) & set(ids))
        t["expected"] += len(case["expected_ids"])
        t["counter_found"] += len(set(case["counter_ids"]) & set(ids))
        t["counter_expected"] += len(case["counter_ids"])
        t["duplicates"] += len(ids) - len(set(ids))
        t["abstentions"] += not entry["proposed"]
    return {k: t[k] for k in KEYS}

with tempfile.TemporaryDirectory() as tmp:
    db = str(Path(tmp) / "corpus.db")
    meta = corpus.build_index(db)
    out, notes = [], []
    with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as conn:
        for case, old in zip(cases, before):
            run = workflow.study(db, case["question"], limit=5, work=None, reference=None, follow=0)
            if case["question"] == Q0:
                dump(ROOT / "examples/origin_current.json", run)
            verifier = Verifier(corpus.DEFAULT_CORPUS, run["index"])
            ids = [item["passage"]["id"] for item in run["evidence"]]
            origins = run["analysis"].get("origins")
            proposed = list(origins["proposed"]) if origins else []
            clauses, compare = {}, {}
            for pid in case["expected_ids"]:
                row = retrieval.evidence(conn, pid)
                records = origin_text.extract(row, verifier)
                clauses[pid] = [dict(quote=r["quote"], subject=r["origin"], predicate=r["predicate"],
                                     object=r["result"], speaker=r["speaker"], decision="unreviewed",
                                     kind=r["kind"], flags=r["flags"], start=r["start"], end=r["end"],
                                     checks=r["checks"]) for r in records]
                original = [c["quote"] for c in fieldwork.extract(row, verifier)]
                assert original == [c["quote"] for c in old["clauses"][pid]], (case["id"], pid)
                new = [c["quote"] for c in clauses[pid]]
                compare[pid] = dict(original=len(original), extracted=len(new),
                                    exact=sum(q in new for q in original),
                                    missed=[q for q in original if q not in new],
                                    added=[q for q in new if q not in original])
            entry = dict(id=case["id"], conclusion=run["analysis"]["conclusion"], ids=ids,
                         proposed=proposed, clauses=clauses)
            out.append(entry)
            notes.append(dict(id=case["id"], question=case["question"], topic=case["topic"],
                              planned=origins is not None,
                              target=origins["target"] if origins else None,
                              n_ids=len(ids), n_before=len(old["ids"]),
                              expected=len(case["expected_ids"]),
                              found_before=len(set(case["expected_ids"]) & set(old["ids"])),
                              found_after=len(set(case["expected_ids"]) & set(ids)),
                              counter=len(case["counter_ids"]),
                              counter_before=len(set(case["counter_ids"]) & set(old["ids"])),
                              counter_after=len(set(case["counter_ids"]) & set(ids)),
                              missing=[p for p in case["expected_ids"] if p not in ids],
                              proposed=proposed, compare=compare,
                              conclusion_same=entry["conclusion"] == old["conclusion"],
                              prefix_same=ids[:len(old["ids"])] == old["ids"]))
            print(case["id"], notes[-1]["found_before"], notes[-1]["found_after"], proposed, file=sys.stderr)
    dump(ROOT / "examples/origin_after.json",
         dict(cases=out, totals=dict(before=totals(before), after=totals(out))))
    dump(Path(sys.argv[2]), dict(meta=meta, notes=notes))
```

## Retrieval totals

Retrieval counts use each question's full `expected_ids` and `counter_ids` lists.
`found` counts the intersection of label IDs with the study's evidence IDs, per question.
`duplicates` counts IDs beyond their first occurrence within each evidence list.
`abstentions` counts questions with an empty `proposed` list.

| Run | found / expected | counter_found / counter_expected | duplicates | abstentions / questions |
|---|---|---|---|---|
| before | 13 / 36 | 0 / 1 | 0 | 30 / 30 |
| after | 16 / 36 | 0 / 1 | 0 | 28 / 30 |

Three questions have zero expected passages: D11, D18 and D29. They are controls, so their denominator is 0.
27 questions have zero counterevidence passages. Only D03 has one, and neither run retrieved it.
The after run keeps every earlier evidence ID in its original order. New IDs come only from the added `origins` search.
All 30 conclusions are unchanged.

### Abstention types after

- Unsupported question types: 22. `origin_query.plan` returned None, so no origin search ran.
- Broad comparison: 1 (D25, Q0). `plan` returned `target=None`, so no direction is proposed by design.
- Directed abstentions: 5 (D02, D08, D09, D11, D24). `plan` set a target but no clause matched it.
- Proposals: 2 (D01 proposes `Space`, D07 proposes `Wind`).
- Before, all 30 abstained, because fieldwork has no proposal step.

## Per-question comparison

| Case | Topic | Plan target | Expected found before → after | Counter found before → after | Proposed after | Abstention type after |
|---|---|---|---|---|---|---|
| D01 | consciousness and existence | `consciousness` | 0/1 → 1/1 | 0/0 → 0/0 | Space | — |
| D02 | consciousness and existence | `the unmanifest` | 1/1 → 1/1 | 0/0 → 0/0 | [] | directed abstention |
| D03 | consciousness and existence | none (plan returned None) | 2/2 → 2/2 | 0/1 → 0/1 | [] | unsupported question type |
| D04 | consciousness and existence | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D05 | consciousness and existence | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D06 | consciousness and existence | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D07 | creation | `space` | 1/2 → 2/2 | 0/0 → 0/0 | Wind | — |
| D08 | creation | `water` | 1/3 → 1/3 | 0/0 → 0/0 | [] | directed abstention |
| D09 | creation | `knowledge` | 0/1 → 0/1 | 0/0 → 0/0 | [] | directed abstention |
| D10 | creation | none (plan returned None) | 0/2 → 0/2 | 0/0 → 0/0 | [] | unsupported question type |
| D11 | creation | `the hubble expansion` | 0/0 → 0/0 | 0/0 → 0/0 | [] | directed abstention |
| D12 | creation | none (plan returned None) | 1/1 → 1/1 | 0/0 → 0/0 | [] | unsupported question type |
| D13 | time and space | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D14 | time and space | none (plan returned None) | 1/2 → 1/2 | 0/0 → 0/0 | [] | unsupported question type |
| D15 | time and space | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D16 | time and space | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D17 | time and space | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D18 | time and space | none (plan returned None) | 0/0 → 0/0 | 0/0 → 0/0 | [] | unsupported question type |
| D19 | life and rebirth | none (plan returned None) | 1/1 → 1/1 | 0/0 → 0/0 | [] | unsupported question type |
| D20 | life and rebirth | none (plan returned None) | 1/1 → 1/1 | 0/0 → 0/0 | [] | unsupported question type |
| D21 | life and rebirth | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D22 | life and rebirth | none (plan returned None) | 1/1 → 1/1 | 0/0 → 0/0 | [] | unsupported question type |
| D23 | life and rebirth | none (plan returned None) | 0/2 → 0/2 | 0/0 → 0/0 | [] | unsupported question type |
| D24 | life and rebirth | `action` | 1/1 → 1/1 | 0/0 → 0/0 | [] | directed abstention |
| D25 | matter and reality | None (broad comparison) | 0/1 → 1/1 | 0/0 → 0/0 | [] | broad comparison, no direction |
| D26 | matter and reality | none (plan returned None) | 1/2 → 1/2 | 0/0 → 0/0 | [] | unsupported question type |
| D27 | matter and reality | none (plan returned None) | 1/1 → 1/1 | 0/0 → 0/0 | [] | unsupported question type |
| D28 | matter and reality | none (plan returned None) | 0/1 → 0/1 | 0/0 → 0/0 | [] | unsupported question type |
| D29 | matter and reality | none (plan returned None) | 0/0 → 0/0 | 0/0 → 0/0 | [] | unsupported question type |
| D30 | matter and reality | none (plan returned None) | 0/2 → 0/2 | 0/0 → 0/0 | [] | unsupported question type |

## Extraction compared with the original fieldwork output

Counts are over the 36 case-passage pairs, then over 27 distinct passages.

| Unit | Original quotations | Exact matches in new output | Misses | New quotations | New-only quotations | Passages without new extraction hits |
|---|---|---|---|---|---|---|
| case-passage pairs | 64 | 42 | 22 | 46 | 4 | 28 / 36 |
| distinct passages | 22 | 7 | 15 | 9 | 2 | 25 / 27 |

14 distinct passages had no fieldwork clause either. `origin_text` targets only production and origin wording.
Most misses are causal clauses outside that scope, such as "caused by Time" or "the cause of the Mind".

Misses that matter for origin questions:

- `mahabharata_ganguli_v3:45641-45668`: "from Water is produced the Earth." is missed. This blocks an `Earth` answer for D08.
- `mahabharata_ganguli_v3:45173-45202`: "From action proceed fruits" is missed. D09 and D24 abstain because of it.
- `mahabharata_ganguli_v4:30900-30925`: "From egoism is produced the development called the great elements." is missed.
- `mahabharata_ganguli_v3:48354-48383` gains two new origin clauses for "arises". Both carry the `ambiguous` flag.

## Failures

- Retrieval misses after: 20 of 36 expected passages in 16 questions.
  D04, D05, D06, D08 (2), D09, D10 (2), D13, D14, D15, D16, D17, D21, D23 (2), D26, D28, D30 (2).
- D08 retrieves only `mahabharata_ganguli_v3:45641-45668` of three expected passages. It proposes nothing.
- D09 misses its expected passage. The extractor also does not extract "From action proceed fruits" from it.
- D24 retrieves its passage. It still abstains because "From action proceed fruits" is not extracted.
- D02 retrieves its passage. No clause there has "the Unmanifest" as origin, so it abstains.
- D03's counterevidence passage is not retrieved in either run.

## Q1 evidence

Q1: "What does the Mahabharata say arises from consciousness?"

- Passage: `mahabharata_ganguli_v3:45641-45668`, Book 12, Section 210, Ganguli translation.
- It was absent from the 14 baseline evidence passages. The added `origins` search now retrieves it.
- Proposal: `Space`, from the quote "From Consciousness proceeds Space." (start 522, end 556, source line 45648).
- Record: origin `Consciousness`, predicate `proceeds`, result `Space`, kind `origin`, flags `[]`.
- Speaker: `The preceptor`. Speech cue "The preceptor said" at line 45589. Speech bounds 2973475–2981753 in the source.
- Interpretation: `unresolved`. The wording says "proceeds". Whether that means causation is not decided.
- Context record: "The Understanding\nproduces Consciousness." (lines 45647–45648), kind `production`, result `Consciousness`.
- No record confers reviewer approval. Every clause decision is `unreviewed`.

## Baseline omissions that motivated the changes

From `examples/origin_review.json`:

- Default retrieval did not return the Q1 passage. This motivated the separate `origins` search with anchors and cues.
- Fieldwork offered no answer, because it deferred "From Consciousness proceeds Space". This motivated `origin_answer.select`.
- Fieldwork stored "produces" as `CAUSES` and "proceeds" as `DEPENDS_ON`.
  The new records keep the exact verb token and only `production` or `origin` kinds.
- Fieldwork deferred the first two clauses with no subject or object. The new records fill both, flagged `ambiguous`.
- Every fieldwork clause had speaker None. The new records name `The preceptor` and the speech bounds.

## Evidence retrieval is not answer accuracy

The totals above measure only whether labelled passages appear in the evidence list.
They do not show that a proposal is correct, faithful or complete.
D01 and D07 proposals match the wording of a labelled passage. No reviewer has confirmed either.

## Pending judgments

These are not measured, because no reviewer labels exist yet:

- Faithfulness of each proposal to its passage: pending.
- Unsupported claims in proposals or context records: pending.
- Reviewer disagreements: pending. `reviewer_worksheet.disagreements` is empty.
- Relevance of each passage in `reviewer_worksheet.relevant_passages`: pending.
- Speaker and interpretation correctness: pending.
- Independent evaluation on the reserved set has not run.

Reviewers should fill in `examples/origin_review.json`.

# Milestone 1 results on the development cases

This section adds the milestone 1 run. The results above are the earlier snapshot and stay as they were.
They are kept for comparison. Independent evaluation has not run. `tests/origin_reserved.json` was not read.

## Reproduction

```sh
python3 scripts/m1_development.py
```

- The script builds one temporary default index with `corpus.build_index` and discards it afterwards.
- It runs `workflow.study(database, question, limit=5, work=None, reference=None, follow=0)` per case.
- Each study receives only the question. Labels are read for scoring after all studies finish.
- It calls `origin_metrics.score(cases, runs, previous)`. `previous` is `examples/origin_after.json["cases"]`.
- `examples/m1_results.json` holds exactly that score. `examples/m1_review.json` holds the pending worksheet.
- Two consecutive runs gave byte-identical `examples/m1_results.json`.
- `tests/test_m1_development.py` reruns all 30 studies live and compares them with both files. It passed.

## Totals

| Run | found / expected | counter_found / counter_expected | duplicates | abstentions / questions |
|---|---|---|---|---|
| before (`origin_before.json`) | 13 / 36 | 0 / 1 | 0 | 30 / 30 |
| previous (`origin_after.json`) | 16 / 36 | 0 / 1 | 0 | 28 / 30 |
| milestone 1 (`m1_results.json`) | 21 / 36 | 0 / 1 | 0 | 27 / 30 |

- Gains: 5 passages in 5 questions. Losses: 0.
- Misses: 15 expected passages in 13 questions.
- Counterevidence: D03's one counter passage is still not retrieved.
- Duplicates: 0 in every evidence list.
- Abstentions: 27. Proposals: D01 `Space`, D02 `the Understanding`, D07 `Wind`.
- Controls D11, D18 and D29 propose nothing. D11 still lists 3 context records, all for other targets.

## Per-question results

`gained` and `lost` compare with `origin_after.json`. Records count the selected records in the review worksheet.

| Case | found / expected | counter | gained | missing | proposed | records |
|---|---|---|---|---|---|---|
| D01 | 1/1 | 0/0 | — | — | Space | 13 |
| D02 | 1/1 | 0/0 | — | — | the Understanding | 11 |
| D03 | 2/2 | 0/1 | — | — | [] | 0 |
| D04 | 1/1 | 0/0 | `mahabharata_ganguli_v3:68463-68501` | — | [] | 0 |
| D05 | 0/1 | 0/0 | — | `mahabharata_ganguli_v3:45709-45738` | [] | 0 |
| D06 | 0/1 | 0/0 | — | `mahabharata_ganguli_v3:45592-45620` | [] | 0 |
| D07 | 2/2 | 0/0 | — | — | Wind | 16 |
| D08 | 1/3 | 0/0 | — | `mahabharata_ganguli_v3:48354-48383`, `mahabharata_ganguli_v2:36668-36713` | [] | 12 |
| D09 | 0/1 | 0/0 | — | `mahabharata_ganguli_v3:45173-45202` | [] | 27 |
| D10 | 0/2 | 0/0 | — | `mahabharata_ganguli_v3:58072-58100`, `mahabharata_ganguli_v4:21693-21719` | [] | 0 |
| D11 | 0/0 | 0/0 | — | — | [] | 3 |
| D12 | 1/1 | 0/0 | — | — | [] | 0 |
| D13 | 1/1 | 0/0 | `mahabharata_ganguli_v1:853-883` | — | [] | 0 |
| D14 | 1/2 | 0/0 | — | `mahabharata_ganguli_v2:25968-25995` | [] | 0 |
| D15 | 1/1 | 0/0 | `bhagavad_gita_arnold:1444-1495` | — | [] | 0 |
| D16 | 0/1 | 0/0 | — | `mahabharata_ganguli_v3:22767-22793` | [] | 0 |
| D17 | 1/1 | 0/0 | `mahabharata_ganguli_v3:42945-42978` | — | [] | 0 |
| D18 | 0/0 | 0/0 | — | — | [] | 0 |
| D19 | 1/1 | 0/0 | — | — | [] | 0 |
| D20 | 1/1 | 0/0 | — | — | [] | 0 |
| D21 | 0/1 | 0/0 | — | `mahabharata_ganguli_v1:49165-49191` | [] | 0 |
| D22 | 1/1 | 0/0 | — | — | [] | 0 |
| D23 | 1/2 | 0/0 | `bhagavad_gita_arnold:1444-1495` | `bhagavad_gita_arnold:2461-2516` | [] | 0 |
| D24 | 1/1 | 0/0 | — | — | [] | 18 |
| D25 | 1/1 | 0/0 | — | — | [] | 15 |
| D26 | 1/2 | 0/0 | — | `mahabharata_ganguli_v3:45049-45076` | [] | 0 |
| D27 | 1/1 | 0/0 | — | — | [] | 0 |
| D28 | 0/1 | 0/0 | — | `upanishads_paramananda:521-557` | [] | 0 |
| D29 | 0/0 | 0/0 | — | — | [] | 0 |
| D30 | 0/2 | 0/0 | — | `yoga_vasistha_mitra_v2p2:10145-10188`, `yoga_vasistha_mitra_v3p2:11443-11476` | [] | 0 |

Origin plans ran for D01, D02, D07, D08, D09, D11, D24 and D25. D25 is the broad Q0 comparison with `target` null.
The other 22 questions had no origin plan, so they have no origin records.
D08, D09, D11 and D24 have a target but no record matched it, so they abstain.

## Mahabharata creation sequence

`analysis.origin_sequences` links all seven steps of `mahabharata_ganguli_v3:45641-45668` into one chain.
D01, D02, D07, D08, D09, D24 and D25 each contain this chain. Their other chains have two records or none.
Source file: `hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt`. Its SHA-256 equals each record's `checks.source_sha256`.
Every step below has `transcription_match` true and speaker `The preceptor`. Spans are zero-based within the passage.

| Step | Quote | Kind | Origin → result | Span | Source lines |
|---|---|---|---|---|---|
| 1 | "From the Unmanifest flows the Understanding determined by acts." | origin | the Unmanifest → the Understanding | 416–479 | [45646–45647](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45646-L45647) |
| 2 | "The Understanding produces Consciousness." | production | The Understanding → Consciousness | 480–521 | [45647–45648](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45647-L45648) |
| 3 | "From Consciousness proceeds Space." | origin | Consciousness → Space | 522–556 | [45648](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45648) |
| 4 | "From Space proceeds Wind." | origin | Space → Wind | 557–582 | [45648–45649](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45648-L45649) |
| 5 | "From the Wind proceeds Heat." | origin | the Wind → Heat | 583–611 | [45649](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45649) |
| 6 | "From Heat proceeds Water" | origin | Heat → Water | 612–636 | [45649](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45649) |
| 7 | "from Water is produced the Earth." | production | Water → the Earth | 642–675 | [45650](hindu_scriptures_v1/sources/mahabharata_ganguli_v3.txt#L45650) |

Step 7 is an inverted passive clause. The earlier snapshot missed it. The dependency grammar now extracts it.
Line breaks inside quotes are shown as spaces here. The records keep the exact source text.

## Retrieval, textual verification and human assessment

- Retrieval: measured. The totals count labelled passage IDs in each evidence list. They do not measure answer accuracy.
- Textual verification: measured by machine. Every selected record in the 8 planned studies has `transcription_match` true.
  This shows the quote matches the source text. It does not show the reading is correct.
- Human assessment: pending. `examples/m1_review.json` has status `pending` and 115 items.
  Every `reviewer`, `version`, `decision` and `note` is empty. Every `review_status` in the runs is `unreviewed`.
- No faithfulness, speaker or interpretation accuracy is reported. None has been measured.
- Completed judgments belong in a separate JSONL file. See the review workflow in README.md.
  The historical worksheet `examples/origin_review.json` is separate and unchanged.
