# Hindu Scripture Research Engine — project context

Last checked on 25 December 2026. See the [README](README.md) for commands and input formats, the [design plan](hindu_scripture_research_engine_plan.md) for the long-term vision, and the [corpus notes](hindu_scriptures_v1/README.md) for editions and coverage.

## Where we are

The project is a deterministic, on-device research notebook for English translations of Hindu scriptures. Given a question, it retrieves passages, tests alternative readings against textual cues, checks quotations and produces a report whose decisions can be inspected and replayed.

🟢 **Working today** — A first implementation covers all eight phases of the original plan, from ingestion to bounded follow-up research. Open the [creation study](examples/creation.html) or the [consciousness study](examples/consciousness.html) to see the workflow.

🟡 **Next priority** — Extract structured propositions from a small set of passages. The current graph records mentions, search cues and attributed reviews. It cannot yet represent and reason over a source's account of events, causes or definitions.

🔴 **Still planned** — A corpus-wide knowledge base, school-specific ontology, formal reasoning with proofs, pattern discovery, scientific comparison, longer-running research and an interactive graph explorer. The original eight phases describe the foundation. These capabilities remain separate engineering goals.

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
| Evidence graph | [graph.py](research_engine/graph.py) builds a graph per study. It links works, editions, passages, concepts and readings. Reviews can supply school attribution and stance. Automatic edges record metadata or literal wording. |
| Scientific sources | [literature.py](research_engine/literature.py) accepts versioned local JSONL records and ranks title and abstract matches separately. No scientific library or expert review set is bundled. |
| Follow-ups and memory | [workflow.py](research_engine/workflow.py) runs zero to three follow-ups, prioritizes the reading with fewer leads and excludes previously selected passage IDs. [notebook.py](research_engine/notebook.py) saves studies by content hash. Nothing runs continuously in the background. |
| Interfaces | [CLI](research_engine/__main__.py), [terminal and Tk desktop](research_engine/desktop.py), [Mac launcher](Research.command), [search report](research_engine/report.py) and [study report](research_engine/viewer.py). The terminal and fallback were exercised. The graphical window still needs a Mac smoke test outside the sandbox. |

The runtime uses Python 3.10+ and SQLite FTS5. Local databases and the `notebook/` directory are generated and Git-ignored. The [examples](examples/) directory holds reproducible sample outputs. Full study replay compares hashes of every Python module in `research_engine/`, runtime versions, corpus fingerprints and optional inputs. An engine edit can therefore change replay even when rankings stay the same.

## Verified baseline

Checked with Python 3.12.1 and SQLite 3.43.1. All 17 [tests](tests/) passed. The Rigveda search trace and both example studies replayed exactly.

| Development check | Digital only | Digital + OCR |
|---|---:|---:|
| BM25 questions with expected work and reference prefix in top 10 | 2/7 | 5/7 |
| Guided questions with expected work and reference prefix in top 10 | 4/7 | 7/7 |
| Guided retrieval of selected passage IDs in top 10 | 5/10 | 9/10 |

The [guided evaluation](examples/guided-evaluation.json) missed Rigveda 10.90.14 in the ranked list. The surrounding hymn still supplies that verse. The [audit](examples/audit.json) matched 136 excerpts to local transcriptions, including 65 OCR passages. It also matched 28 wording checks and four selected alternative leads. The eighth question is a negative control about human evolution.

The [development cases](tests/anchors.jsonl) informed the rules. These figures do not establish general Recall@10, scientific validity, claim faithfulness or contradiction recall. Independent held-out judgments and scan verification remain open.

## What to implement next

### First milestone — a small, auditable proposition extractor

Start with a narrow relation and a few digital passages. A useful pilot is temporal order in Griffith's Rigveda. In 10.129.6, passage `rigveda_griffith_rayudu:13155-13155`, the sentence “The Gods are later than this world's production.” provides a candidate ordering. Preserve the speaker's wording and the surrounding questions. In 10.129.7, the phrase “or perhaps he knows not” tests whether the extractor preserves uncertainty.

1. Define a versioned proposition record with a stable ID, subject, relation, object, polarity, modality, attribution, passage ID, exact quotation, offsets, source edition, rule ID and review status.
2. Create positive, negative and ambiguous fixtures. Include negation, questions, quoted opposing views, mixed commentary and repeated references. Keep evaluation examples separate from rule development.
3. Implement deterministic extraction with explicit reasons for accepting, rejecting or deferring a candidate. Keep extracted candidates separate from reviewed assertions. Reuse the existing verifier for source checks.
4. Surface candidates, rule matches and review decisions in study JSON, HTML and the evidence graph. Preserve the ability to inspect the originating text and replay the run.
5. Measure precision, recall and abstentions by relation and source type. Require reproducible output across fresh builds, correct quotation spans and visible uncertainty before expanding coverage.

### Subsequent work in dependency order

1. **Ontology and storage** — Introduce stable entity and concept IDs, spelling variants, definitions and school-specific meanings. Persist reviewed propositions with provenance across studies.
2. **Reasoning** — Add typed rules, explicit premises, proof traces and counterexample searches. Apply transitivity only where the relation and source context permit it. Separate temporal order from causation.
3. **Discovery** — Compare sequences and recurring graph structures, account for overlapping or dependent texts and generate candidate questions for review.
4. **Scientific comparison** — Add locally sourced papers with method and evidence metadata. Distinguish analogy, testable prediction and empirical support.
5. **Continuing research and interface** — Extend the bounded queue with saved priorities, explicit budgets, stop conditions and reopening on changed evidence. Add interactive graph exploration, review tools and step-by-step reasoning views.

Throughout these stages, retain the existing regression suite, expand independent evaluation, check OCR against scans and document limits alongside measured results.
