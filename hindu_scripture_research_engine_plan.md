# Hindu Scripture Research Engine

## Purpose

Build a deterministic, on-device research system that investigates questions about Hindu scriptures, discovers relationships across traditions, tests competing explanations, and produces evidence-backed reports. The engine should make it easy to see what a passage says, what a commentator interprets, what the system infers, and where uncertainty remains.

The system should work with the English corpus prepared for the first RAG milestone and grow toward broader source coverage and more rigorous research.

## Product principles

1. Every factual claim should link to the source passage and edition.
2. The system should distinguish scripture, translation, commentary, inference, scientific evidence, and speculation.
3. Each research run should look for evidence that challenges its leading hypothesis.
4. Interpretations from different Hindu schools should remain distinct.
5. Retrieval should preserve passage context and source references.
6. The system should be allowed to conclude that evidence is insufficient.

## Architecture

All automated stages run locally and must be reproducible from fixed inputs. Agents in this plan describe responsibilities implemented as explicit rules, data transformations and review steps. No LLM chooses queries, retrieves passages, assigns scores, makes evidence decisions or writes conclusions. No network fallback is allowed.

- Preserve the original question, corpus fingerprints, settings, software versions and rule versions for each run.
- Expose the work in a human-readable report and a replayable machine-readable record. Record candidate IDs, scores, tie-breaks, exclusions, source links and context. State the cutoff for bounded lists.
- Apply deterministic rules to reviewed inputs. Store human judgments as explicit, versioned inputs. Leave unresolved questions open when a rule cannot decide them.
- Require repeatable tests before adding a strategy. Verify identical output on reruns and rebuilds with the same inputs and runtime. Keep past records so changes can be compared.

The implemented path runs from validated local transcriptions through SQLite FTS5, exact and lexical candidate lists, deterministic merging and context expansion to JSON and offline HTML. The local notebook now implements a first pass across all eight phases. The roles below describe the broader research goals. See the [operating guide and measured results](README.md) for current scope.


## Agent roles

### Knowledge preparation agents

| Agent | Main work |
|---|---|
| Data Quality Agent | Find OCR errors, corrupted passages, duplicates, missing sections, and inconsistent references. |
| Metadata Agent | Identify the scripture, school, translator, edition, passage reference, speaker, and whether content is scripture or commentary. |
| Concept Extraction Agent | Identify concepts such as Brahman, Atman, Prakriti, Purusha, consciousness, creation, time, and liberation. |
| Knowledge Graph Agent | Connect passages, concepts, schools, claims, and sources. Every relationship must have supporting passage IDs. |

### Research agents

| Agent | Main work |
|---|---|
| Research Orchestrator | Coordinate the run, set limits, track status, and decide whether more research is needed. |
| Hypothesis Agent | Generate competing hypotheses and identify assumptions that can be tested. |
| Research Planner | Break each hypothesis into searchable questions and specify what evidence would support or challenge it. |
| Retrieval Agent | Run exact reference, ordered phrase and BM25 searches on device. Merge by fixed priority, deduplicate by passage ID and expand context. Future concept and graph lookups require reviewed, versioned mappings. |
| Scripture Analysis Agent | Analyze an individual passage within its own textual, narrative, and philosophical context. |
| Cross-Scripture Agent | Find agreement, disagreement, recurring themes, and likely dependence between sources. |
| Scientific Reasoning Agent | Compare testable claims with scientific research and distinguish analogy from empirical support. |

### Review agents

| Agent | Main work |
|---|---|
| Critic Agent | Look for confirmation bias, anachronism, forced correlations, and missing counterevidence. |
| Evidence Verification Agent | Verify citations, quotations, attribution, and whether the passage really supports the claim. |
| Research Synthesis Agent | Write conclusions, caveats, unresolved questions, and suggested next investigations. |
| Research Memory Agent | Store research runs, evidence, rejected hypotheses, and follow-up questions. |

## Initial implementation

Organize the research loop into five deterministic stages. Use reviewed hypothesis templates and explicit evidence rules. Record any step requiring human interpretation.

1. Research Planner
2. Researcher, combining retrieval and passage analysis
3. Comparative Analyst
4. Critic and Evidence Verifier
5. Synthesizer

Add a separate Knowledge Graph Agent after the first reliable retrieval and citation evaluation is working. This keeps early runs easier to debug and measure.

## Knowledge graph

### Node types

- Scripture
- Passage
- Entity
- Concept
- Philosophical school
- Proposition
- Hypothesis
- Research finding

### Relationship types

- SUPPORTS
- CONTRADICTS
- MENTIONS
- DEFINES
- INTERPRETS
- DERIVED_FROM
- ANALOGOUS_TO
- PRECEDES
- CAUSES
- DISPUTES

Each graph edge should include one or more evidence passage IDs, an attribution type, and a confidence score. For example, a CAUSES edge must be recorded as a claim made by a source or school, not as an established real-world fact.

## Example research run

Question: **Is consciousness a fundamental property of the universe?**

### Candidate hypotheses

| ID | Hypothesis |
|---|---|
| H1 | Consciousness is fundamental to reality. |
| H2 | Consciousness emerges from matter. |
| H3 | Consciousness and matter are distinct principles. |
| H4 | Individual consciousness is a manifestation of a universal consciousness. |
| H5 | The texts discuss spiritual experience without establishing a universal physical theory. |

### Research questions

- What do relevant texts say about consciousness and matter?
- Can consciousness exist without a physical body in each school’s account?
- How do texts describe waking, dreaming, and deep sleep?
- Which philosophical schools agree or disagree?
- Are apparently similar passages independent, or do they depend on earlier sources?
- What evidence would count against each hypothesis?
- Which claims are testable by modern methods?

### Research report

Each run should return:

1. Research question
2. Competing hypotheses
3. Supporting passages
4. Contradictory passages
5. Cross-scripture connections
6. Relevant scientific evidence, if applicable
7. Direct textual claims
8. Commentarial interpretations
9. System inferences
10. Speculative possibilities
11. Limitations and unresolved questions
12. Recommended follow-up research

## Local implementation

| Component | Implementation |
|---|---|
| Corpus and provenance | Local JSONL, source files and SHA-256 manifests |
| Execution | Python standard library and explicit stage order |
| Retrieval | Read-only SQLite FTS5 queries, exact references, phrase matching and BM25 |
| Ranking | Fixed strategy priority and stable ID tie-breaks |
| Inspection | Offline HTML reports and JSON traces |
| Verification | Replay comparison, regression tests and reviewed evidence sets |

## Implementation status

| Phase | Local capability | Remaining validation or extension |
|---|---|---|
| 1 | Manifest, source and passage checks | Verify printed editions and OCR |
| 2 | Exact, phrase, BM25 and guided retrieval with replay | Independent relevance judgments |
| 3 | Two readings, an unresolved alternative and reproducible probes | Review and expand the template library |
| 4 | Study-specific graph of editions, passages, concepts, readings and reviewed relationships | Broader entity and school curation |
| 5 | Cross-work wording, qualifications, quotations and attributed disagreements | Expert assessment of meaning and counterevidence |
| 6 | Local versioned bibliography imports and separate ranking | Supply and assess appropriate papers |
| 7 | Desktop and terminal notebooks, portable HTML, saved JSON and diagnostics | Independent evaluation and graphical testing on a Mac |
| 8 | Fixed-priority queue, execution budget, passage exclusions and replay | Longer-term study selection remains user-directed |

## Original build estimates

| Phase | Deliverable | Estimated effort |
|---|---|---:|
| 1 | Corpus cleanup, source metadata, and quality flags | 1–2 weeks |
| 2 | Local retrieval strategies, context expansion, citation output and replay | 1 week |
| 3 | Template-driven planning, reviewed hypotheses and orchestration | 1 week |
| 4 | Knowledge graph and evidence-linked relationships | 2 weeks |
| 5 | Cross-scripture analysis and adversarial review | 1–2 weeks |
| 6 | Versioned local scientific literature imports | 1 week |
| 7 | Evaluation, research memory, and user interface | 2 weeks |
| 8 | Rule-based follow-up questions and continuing research | Ongoing |

Initial platform estimate: **9–11 weeks for one experienced AI engineer**, excluding substantial scholarly source verification and continued corpus expansion.

## Evaluation targets

These are proposed targets, not measured results.

| Metric | Initial target |
|---|---:|
| Retrieval Recall@10 | At least 90% |
| Citation validity | 100% |
| Claim-to-evidence faithfulness | At least 95% |
| Contradictory evidence recall | At least 85% |
| Unsupported factual claims | At most 2% |
| Duplicate evidence rate | Below 5% |

Create a manually reviewed question-and-evidence set before tuning the agents. Evaluate each scriptural tradition and content type separately. OCR passages should have a separate quality score.

## Autonomy and discovery

Once citations and retrieval are reliable, the engine can select follow-up questions using reviewed templates and a fixed priority order. Examples include

- What recurring descriptions of reality appear across different scripture families?
- How do creation accounts compare in structure and assumptions?
- Is time described as fundamental, cyclical, or dependent on manifestation?
- How do texts distinguish consciousness, mind, memory, and identity?
- Which philosophical distinctions may inform current AI debates?
- Which claims could produce a testable prediction, and what evidence would test it?

The Research Memory Agent can keep a prioritized list of unanswered questions, record negative findings, and reopen prior conclusions when new sources are added.

## First engineering milestone

Build a working research loop over the prepared corpus:

1. User enters one question.
2. Planner selects competing hypotheses and subquestions from reviewed templates.
3. Retrieval runs exact reference, ordered phrase and BM25 strategies locally and records every ranking decision within the cutoff.
4. Researcher returns passages with source metadata and context.
5. Comparative Analyst finds agreement and contradiction.
6. Critic checks for overreach and missing alternatives.
7. Verifier checks every cited claim.
8. Synthesizer fills a report template with verified claims, passage references, uncertainties and unresolved review items.

Measure citation accuracy and counterevidence recall before adding autonomous research memory or a large graph.

## Risks and limitations

- The current corpus is a starter collection, not a complete Hindu canon.
- Some translations are old, abridged, or shaped by a commentator’s school.
- OCR can create false words and incorrect references. Mark OCR-derived findings and verify important quotations against a scan.
- Similar wording across texts may reflect textual borrowing rather than independent agreement.
- Modern scientific concepts can be projected onto ancient metaphors. Require explicit evidence before making that connection.
- A graph can make uncertain interpretations look authoritative. Every edge needs attribution and source passages.
- Agent consensus is not proof. Preserve disagreement and source diversity.

The system’s goal is to find what the evidence permits, including results that challenge its initial hypotheses.
