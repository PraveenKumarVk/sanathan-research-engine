# Hindu Scripture Research Engine — project context

Last checked on 25 December 2026. See the [README](README.md) for commands and input formats, the [design plan](hindu_scripture_research_engine_plan.md) for the long-term vision, and the [corpus notes](hindu_scriptures_v1/README.md) for editions and coverage.

## Where we are

The project is a deterministic, on-device research notebook for English translations of Hindu scriptures. Given a question, it retrieves passages, tests alternative readings against textual cues, checks quotations and produces a report whose decisions can be inspected and replayed.

🟢 **Working today** — The research workflow covers ingestion through bounded follow-ups. The temporal proposition pilot covers selected passages from Griffith's Rigveda. The offline explorer persists temporal claims and review history, derives scoped proof chains, and shows potential conflicts, cross-work recurrence and attributed paper comparisons. The creation and consciousness reports show the workflow before the pilot. [Creation study](examples/creation.html) · [Consciousness study](examples/consciousness.html)

🟡 **Next priority** — Gather held-out judgments before extending the extraction rules. Expand the vocabulary and entity definitions as claims are reviewed across editions and schools.

🔴 **Still planned** — A corpus-wide knowledge base, a school-specific ontology, reasoning beyond scoped temporal order, broader discovery and scientific evaluation, longer-running research, and interactive graph and review tools.

## Decisions to preserve

- Run every automated research stage locally. Use explicit algorithms and versioned rules. No LLM chooses queries, retrieves or ranks passages, judges evidence or writes conclusions. No network fallback.
- Make the work visible. Preserve inputs, rule versions, scores, candidate ordering, exclusions, evidence IDs, source lines and reasons for decisions in readable reports and replayable records.
- Keep transcriptions, translations, commentary, reviewer judgments, derived claims and empirical research distinguishable. Preserve disagreements between editions and schools. Allow an unresolved result.
- Treat term overlap as a lead. Assign support, contradiction or interpretation only through an attributed review under the current implementation. A checksum verifies the local text. Independent review establishes the reliability of an edition or interpretation.
- Use stable IDs and explicit tie-breaks. Keep research history separate from ranking. Preserve old records when inputs or rules change.

## What exists

| Area | Implementation and scope |
|---|---|
| Corpus | [Corpus statistics](hindu_scriptures_v1/stats.json) cover 42,623 passages across 20 works and 39 sources. The default index contains 28,138 digital passages from 9 works. Enabling OCR adds 12,547 passages for a total of 40,685. The other 1,938 passages require explicit noncommercial inclusion and a rights review before use or distribution. |
| Index and search | [corpus.py](research_engine/corpus.py) validates the manifest, checksums and source ranges. [retrieval.py](research_engine/retrieval.py) runs read-only SQLite FTS5 queries with exact references, phrases, BM25, guided expansion, stable merging and context. Standalone search defaults to BM25. Research uses guided search. |
| Vocabulary and planning | [rules.py](research_engine/rules.py) contains 20 provisional concept groups. [planner.py](research_engine/planner.py) has nine topic templates and a generic fallback. Each study has two candidate readings and an insufficient-evidence option. |
| Research and analysis | [research.py](research_engine/research.py) coordinates the main search and reading probes. [analysis.py](research_engine/analysis.py) extracts excerpts, identifies shared wording and qualifications, flags overlap and preserves conflicting reviews. [verify.py](research_engine/verify.py) checks quotations, source attribution and input records. |
| Temporal propositions | [propositions.py](research_engine/propositions.py) extracts versioned sentence-level decisions from selected passages in each run. [proposition_reviews.py](research_engine/proposition_reviews.py) attaches attributed judgments to accepted candidates. |
| Evidence graph | [graph.py](research_engine/graph.py) links works, editions, passages, concepts and readings in each run. Reading reviews can supply school attribution and stance. Proposition nodes link back to the originating passage through `HAS_CANDIDATE` or `EXTRACTION_DECISION` edges. |
| Persistent graph and report | [explore.py](research_engine/explore.py) runs a bounded study and ingests it into a separate SQLite graph. The report includes claim history, passages, proofs within a single source ID and known school, potential conflicts, recurrence and attributed comparisons to local papers. [Explorer commands and input fields](README.md#build-an-offline-claim-explorer) |
| Scientific sources | [literature.py](research_engine/literature.py) accepts versioned local JSONL records and ranks title and abstract matches separately. No scientific library or expert review set is bundled. |
| Follow-ups and memory | [workflow.py](research_engine/workflow.py) runs zero to three follow-ups, prioritizes the reading with fewer leads and excludes previously selected passage IDs. [notebook.py](research_engine/notebook.py) saves studies by content hash. Nothing runs continuously in the background. |
| Interfaces | [CLI](research_engine/__main__.py), [terminal and Tk desktop](research_engine/desktop.py), [Mac launcher](Research.command), [search report](research_engine/report.py) and [study report](research_engine/viewer.py). The terminal and fallback were exercised. The graphical window still needs a Mac smoke test outside the sandbox. |

The runtime uses Python 3.10+ and SQLite FTS5. Local databases and the `notebook/` directory are generated and Git-ignored. Full study replay compares the whole result, including the hashes of every Python module in `research_engine/`, runtime versions, corpus fingerprints and optional inputs. The pre-pilot creation snapshot differs in `analysis` and `engine` on replay with the pilot code. The consciousness snapshot also differs in `followups` because each child has its own analysis and engine fingerprints. Exact historical replay requires the original code, runtime and inputs. [Historical examples](examples/)

## Historical retrieval and audit baseline

Before the pilot, the 17 tests at the time passed with Python 3.12.1 and SQLite 3.43.1. The Rigveda search trace and both example studies replayed exactly with that snapshot.

| Development check | Digital only | Digital + OCR |
|---|---:|---:|
| BM25 questions with expected work and reference prefix in top 10 | 2/7 | 5/7 |
| Guided questions with expected work and reference prefix in top 10 | 4/7 | 7/7 |
| Guided retrieval of selected passage IDs in top 10 | 5/10 | 9/10 |

The [guided evaluation](examples/guided-evaluation.json) missed Rigveda 10.90.14 in the ranked list. The surrounding hymn still supplies that verse. The [audit](examples/audit.json) matched 136 excerpts to local transcriptions, including 65 OCR passages. It also matched 28 wording checks and four selected alternative leads. The eighth question is a negative control about human evolution.

The [development cases](tests/anchors.jsonl) informed the rules. These figures do not establish general Recall@10, scientific validity, claim faithfulness or contradiction recall. Independent held-out judgments and scan verification remain open.

## Completed temporal proposition pilot

The `later-than` rule (version 1) emits `PRECEDES` candidates for clear, affirmative sentence-level comparisons in eligible digital translations from Griffith's Rigveda. It stores “X is later than Y” as Y `PRECEDES` X. A direct negation is `reject`. Questions, uncertain language, reported speech, ambiguous comparisons and ineligible material are `defer` when a cue triggers the rule. In 10.129.6 the world's production `PRECEDES` the Gods is `accept` and starts as `unreviewed`. In 10.129.7 “or perhaps he knows not” is `defer` with `uncertain` modality. Each record carries the translator and edition, exact quote, zero-based half-open character offsets in the passage, local source checks and a reason for the decision.

Main studies and follow-ups each expose `analysis.propositions` in selected passage and span order. HTML links the records to their passages, and the graph includes their rule decisions and reviews. A mixed `--reviews` snapshot accepts legacy reading rows without `kind` and proposition rows with `"kind": "proposition"` that identify the accepted candidate and its exact quote. Proposition decisions of `confirm` and `reject` affect the candidate's review status, with `disputed` for conflicting decisions. The full input snapshot is fingerprinted for replay. [CLI commands and review fields](README.md#temporal-proposition-pilot)

```sh
python3 -m research_engine build corpus.db
python3 -m research_engine research corpus.db "Does the Rigveda express uncertainty about creation?" --work Rigveda --reference 10.129.6 --limit 3 > temporal-study.json
python3 -m research_engine replay corpus.db temporal-study.json
python3 -m tests.proposition_metrics
```

The 16 digital fixture cases yielded seven exact matches, zero false positives, one false negative and seven abstentions, for 100% precision and 87.5% recall. Both mixed cases and both OCR cases were abstentions. Each group had zero accepted predictions and zero labeled positives, so precision and recall are undefined. This local synthetic diagnostic uses a quote-presence check and leaves held-out performance, edition accuracy and OCR fidelity open. [Scoring details](README.md#temporal-extraction-evaluation)

## Remaining milestones in dependency order

1. **Ontology and storage** — Extend stable entity and concept IDs with spelling variants, definitions and school-specific meanings.
2. **Reasoning** — Evaluate additional typed rules and counterexample searches. Apply transitivity only where the relation and source context permit it. Keep temporal order separate from causation.
3. **Discovery** — Extend recurrence to sequences and graph structures, account for overlapping or dependent texts and generate candidate questions for review.
4. **Scientific comparison** — Evaluate attributed comparisons with independent reviewers and fuller coverage of methods and evidence.
5. **Continuing research and interface** — Extend the bounded queue with saved priorities, explicit budgets, stop conditions and reopening on changed evidence. Add interactive graph exploration, review tools and step-by-step reasoning views.

Throughout these stages, retain the existing regression suite, expand independent evaluation, check OCR against scans and document limits alongside measured results.
