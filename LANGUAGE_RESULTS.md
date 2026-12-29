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
