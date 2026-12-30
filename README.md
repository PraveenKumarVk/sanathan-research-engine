# Hindu Scripture Research Engine

[Open the creation study](examples/creation.html) · [Explore consciousness and three follow-ups](examples/consciousness.html) · [View the retrieval trace](examples/rigveda.html) · [Read the plan](hindu_scripture_research_engine_plan.md)

The research notebook runs on this device using Python 3.10+ and SQLite FTS5. No API keys, model calls, downloads or network services are involved. Scripture search opens the index read-only. Research reports contain quotations and links to the work that produced them.

The linked reports are historical snapshots from before the temporal proposition pilot. Run a fresh study to see the pilot in JSON and HTML.

## Start the notebook

On a Mac, double-click [Research.command](Research.command). It builds the digital-only database on first launch. The graphical interface requires Tk. If it cannot start, the launcher opens the terminal notebook. Both save reports and JSON in `notebook/`. This directory is ignored by Git.

You can also run these commands from the project directory. Building again replaces the index tables in the database you name.

```sh
python3 -m research_engine build corpus.db
python3 -m research_engine console corpus.db
```

Enter a question. Leave the work blank for automatic selection. An optional reference receives priority in the main search. Choose zero to three follow-ups. Use `/history`, `/view 1`, `/replay 1`, `/works` and `/quit` in the terminal. The graphical interface lists saved runs and opens the full HTML report in your browser.

## Reproduce a study

```sh
python3 -m research_engine research corpus.db "Does the Rigveda express uncertainty about creation?" --limit 3 --save notebook --html > creation.html
python3 -m research_engine research corpus.db "Is consciousness a fundamental property of the universe?" --limit 3 --follow 3 --save notebook > study.json
python3 -m research_engine replay corpus.db study.json
python3 -m research_engine history
```

Use `--work "Rigveda"` to restrict all searches, including follow-ups. The limit is 1–20 passages per search. The main question runs first. An explicit `--reference 10.129.7` prioritizes that reference in this search and leaves the other searches free to find alternatives. If a single work is named in the question it becomes the inferred scope. A cross-work follow-up may broaden this inferred scope. An explicit work filter is always preserved.

### Reading the results

1. **Plan.** [Local templates](research_engine/planner.py) propose two readings, an insufficient-evidence alternative, and wording to look for. Unmapped topics use a general direct-wording and qualification check. The templates and [term lists](research_engine/rules.py) are provisional editorial choices.
2. **Search.** Guided retrieval and separate searches for reading cues record their query expressions, scores, rankings, exclusions and cutoffs. The engine merges repeated IDs, preserves source context and flags overlapping line ranges.
3. **Check.** The verifier rechecks each selected quotation against the local source, source checksum and attribution. It compares the retrieved rows and context with the fingerprinted input partitions. The reports distinguish translations, mixed commentary and unverified OCR. A printed edition still needs independent verification.
4. **Compare.** The report identifies shared terms, alternative formulations, questions, overlapping sources and qualifications. Follow any numbered citation to its evidence. Expand a graph node to see its relationships, basis, attribution and supporting IDs. A wording match has confidence 1 for the match alone. An interpretation needs an attributed review.
5. **Continue.** The queue prioritizes whichever reading has fewer leads. Ties favor the second reading. The third question compares wording across works where scope permits. Each follow-up excludes previously selected IDs. No-match runs are preserved. A session stops when the queue or budget is exhausted. It never schedules background activity.
6. **Replay.** The notebook keys saved studies by a SHA-256 digest of the canonical result. The same run reuses its files. Changed inputs create a new entry. History does not influence ranking. Supply the same corpus, reviews and papers for replay. Exact comparison also covers engine files, Python and SQLite versions. Keep the original code and input snapshots if you need to reproduce old studies.

### Optional local inputs

Provide UTF-8 JSON Lines, one object per line, through `--papers papers.jsonl` and `--reviews reviews.jsonl` on `research`, `desktop`, `console` or `replay`. In the desktop interface the **Load papers** and **Load reviews** buttons replace the current session's inputs. Keep each version locally. The saved study fingerprints the complete input sets but embeds only relevant records.

| Literature field | Requirement |
|---|---|
| `id`, `version`, `title`, `authors`, `citation`, `study_type`, `abstract` | Nonempty strings, one version per ID in each snapshot |
| `abstract_sha256` | Optional expected checksum of the UTF-8 abstract. The import computes it if omitted. |

Literature uses a separate keyword ranking and never affects scripture scores. Each distinct term contributes two points in a title and one in an abstract. Paper ID settles ties. No papers are bundled. Review study methods and findings before drawing empirical conclusions.

| Review field | Requirement |
|---|---|
| `question`, `reading`, `reading_text` | Exact original question, H1 or H2, and the matching hypothesis text |
| `passage_id`, `quote` | Selected passage ID and a verbatim excerpt including source whitespace |
| `relation` | SUPPORTS, CONTRADICTS, DISPUTES or INTERPRETS |
| `reviewer`, `version`, `note` | Nonempty attribution, version and rationale |
| `confidence` | Numeric reviewer confidence from 0 to 1 |
| `school` | Optional school name |

A changed reading, missing citation or mismatched quotation stops the review import for that question. The named reviewer is responsible for meaning and attribution. The software cannot authenticate the reviewer. No expert judgments are bundled.

### Temporal proposition pilot

The deterministic `later-than` rule (version 1) examines unique selected passages from Griffith's Rigveda in evidence order and sentences in passage order. Surrounding passages enter extraction only when selected as evidence in their own right. The rule accepts a direct affirmative comparison of the form “X is/are/was/were later than Y” with two clear noun phrases in an eligible digital translation. It rejects a clear negation and defers questions, hedges, reported speech, conditionals, unclear argument boundaries and ineligible material such as flagged duplicates, mixed commentary or unverified OCR. The specific uncertainty phrase “or perhaps he knows not” also generates a deferral. A match “X is later than Y” is stored in canonical order as Y `PRECEDES` X.

```sh
question="Does the Rigveda express uncertainty about creation?"
python3 -m research_engine research corpus.db "$question" --work Rigveda --reference 10.129.6 --limit 3 --follow 1 > temporal-study.json
python3 -m research_engine research corpus.db "$question" --work Rigveda --reference 10.129.6 --limit 3 --follow 1 --html > temporal-study.html
python3 -m research_engine replay corpus.db temporal-study.json
uv run --with pytest python3 -m pytest -q tests/test_proposition_study.py
```

In 10.129.6 the rule accepts “The Gods are later than this world's production.” as this world's production `PRECEDES` The Gods. The surrounding questions remain in the evidence passage. The uncertainty in 10.129.7 appears as a `defer` decision with `uncertain` modality. Each main study and follow-up has its own `analysis.propositions` list, which can be empty. The offline HTML shows the same records under **Temporal propositions** with links to the selected passage. Each record also has a node in the evidence graph.

Each versioned record has a stable ID, a rule decision and reason, polarity, modality, edition, translator, exact quote and source checks. `start` and `end` are zero-based, half-open Python character offsets in the selected passage's `text`, so `text[start:end]` recovers the quote. The source checks separately record one-based source line numbers and verify the local transcription. Only `accept` supplies a subject and object for `PRECEDES`. Records carry `rule_id` and `rule_version`, and modality is `asserted`, `questioned`, `uncertain` or `reported`. Its initial `unreviewed` status marks a candidate drawn from the wording. Graph confidence applies to the rule match alone.

### Proposition reviews

The same `--reviews` JSONL file can contain both formats. Legacy reading reviews omit `kind`. Proposition reviews use `"kind": "proposition"` and the fields below. Required values are nonblank strings.

| Proposition review field | Requirement |
|---|---|
| `kind` | `proposition` |
| `question` | Exact question of the main study or follow-up being reviewed |
| `proposition_id`, `passage_id`, `quote` | Copy the `id`, `passage_id` and exact `quote` from the `accept` record in that run's JSON |
| `decision` | `confirm` or `reject` |
| `reviewer`, `version`, `note` | Named reviewer, review version and rationale |
| `school` | Optional school name. Omit it or use an empty string if the school is unknown. |

Reviews set the candidate's `review_status` to `confirmed`, `rejected` or `disputed` when both decisions occur. The original rule decision and the attributed review history remain visible. Proposition notes attach to the candidate. Reading stance, rankings and conclusions use the existing reading workflow. Use the same full `--reviews reviews.jsonl` file when replaying a study that used it.

## Build an offline claim explorer

```sh
python3 -m research_engine build corpus.db
question="Does the Rigveda express uncertainty about creation?"
python3 -m research_engine.explore corpus.db claims.db "$question" \
  --work Rigveda --reference 10.129.6 --limit 3 --output explorer.html
```

The first three arguments are the existing corpus index, the SQLite graph to create or reuse, and the question. `--output` is required and its parent directory must exist. The database, graph and report paths must be distinct. The graph and report paths must also be distinct from all input JSONL files. The command exits with status 2 for invalid arguments, files or SQLite errors.

`--follow` sets a budget of 0–3 follow-up questions and defaults to 0. `--limit` accepts 1–20 passages per search and defaults to 5. `--work` restricts searches to a work and `--reference` prioritizes a reference in the main search.

Open the UTF-8 report in a browser. **Review history** includes accepted temporal candidates and their review versions. Copy the displayed **Claim ID** as the `proposition_id` when reviewing an extracted candidate. The entry shows its exact quote and links to **Passages**, where you can copy the **Passage ID** and inspect the full text. Use the exact main or follow-up question shown in the report. After confirmation, copy the **Claim ID** from **Claim graph** for comparisons. For an exact quote offset, use `start` from the matching proposition in the [study JSON](#temporal-proposition-pilot) or count characters in the original passage text from zero.

### Explorer inputs

The examples below show one object per line in UTF-8 JSONL. Replace `COPY_ID_FROM_REPORT` with the corresponding ID from the report. The reviewer names, school attributions and paper metadata are illustrative.

**`--reviews reviews.jsonl`** accepts both [reading rows](#optional-local-inputs) and [proposition rows](#proposition-reviews). For a reading review, use the matching hypothesis ID and text from the study.

```jsonl
{"question":"Does the Rigveda express uncertainty about creation?","reading":"H2","reading_text":"The account leaves the origin uncertain.","passage_id":"rigveda_griffith_rayudu:13155-13155","quote":"Who verily knows","relation":"SUPPORTS","reviewer":"Example reviewer","version":"r1","note":"The verse asks who knows the origin.","confidence":0.8,"school":"Advaita"}
{"kind":"proposition","question":"Does the Rigveda express uncertainty about creation?","proposition_id":"COPY_ID_FROM_REPORT","passage_id":"rigveda_griffith_rayudu:13155-13155","quote":"The Gods are later than this world's production.","decision":"confirm","reviewer":"Example reviewer","version":"r1","note":"The sentence states an explicit temporal order.","school":"Advaita"}
```

**`--annotations annotations.jsonl`** accepts attributed manual `PRECEDES` claims on passages selected by the main study or a follow-up. Supply `passage_id`, `quote`, `subject`, `object`, `relation`, `school`, `reviewer`, `version` and `note` as nonblank strings, plus `start` as a nonnegative integer. The quote must match the passage starting at that zero-based character offset. The subject and object must occur verbatim in the quote and be distinct. Put the earlier phrase in `subject` and the later phrase in `object`.

```jsonl
{"passage_id":"rigveda_griffith_rayudu:13155-13155","quote":"The Gods are later than this world's production.","start":100,"subject":"this world's production","object":"The Gods","relation":"PRECEDES","school":"Advaita","reviewer":"Example annotator","version":"a1","note":"The production is placed earlier in the sentence's temporal ordering."}
```

**`--papers papers.jsonl`** uses the [local bibliography format](#optional-local-inputs). Each paper has a single version per snapshot. You can add `abstract_sha256` to require a particular checksum.

```jsonl
{"id":"example-paper","version":"v1","title":"Staged emergence","authors":"A. Example","citation":"A. Example, Staged emergence (illustrative record).","study_type":"observational","abstract":"We describe staged emergence in a model of early structure."}
```

**`--comparisons comparisons.jsonl`** takes nonblank strings for `claim_id`, `paper_id`, `paper_version`, `excerpt`, `method`, `finding`, `limitation`, `reviewer`, `note` and `category`. The claim must be confirmed in the current graph snapshot. Supply the matching paper and version through `--papers`. The excerpt must occur verbatim in that paper's abstract. Categories are `analogy`, `prediction`, `supports`, `challenges` and `inconclusive`.

```jsonl
{"claim_id":"COPY_ID_FROM_REPORT","paper_id":"example-paper","paper_version":"v1","excerpt":"staged emergence","method":"Review of a model of early structure","finding":"The model describes an ordering of stages.","limitation":"The model and the verse refer to different entities.","reviewer":"Example reviewer","note":"Both descriptions include an ordering.","category":"analogy"}
```

Run with reviews and optional annotations first to obtain confirmed claim IDs, then supply the comparison rows.

```sh
python3 -m research_engine.explore corpus.db claims.db "$question" \
  --work Rigveda --reference 10.129.6 --limit 3 --reviews reviews.jsonl \
  --annotations annotations.jsonl --output explorer.html
python3 -m research_engine.explore corpus.db claims.db "$question" \
  --work Rigveda --reference 10.129.6 --limit 3 --reviews reviews.jsonl \
  --annotations annotations.jsonl --papers papers.jsonl \
  --comparisons comparisons.jsonl --output explorer.html
```

The graph accumulates study evidence and review history across runs. The report analyzes the resulting snapshot, including earlier ingested claims. Study ingestion persists even if later comparison validation fails. The report is written only after analysis and rendering succeed.

Proof chains use confirmed temporal claims within the same source ID and known school. An unknown school excludes the claim from derivation, and opposing directions in one scope are flagged for review as potential conflicts. Temporal order alone cannot establish causation. Cross-work recurrence is a lead for review and may reflect shared wording or textual dependence. Comparisons present the reviewer's stated method, finding, limitation and category. A local quotation or abstract check verifies the supplied text. Interpretation, edition accuracy and empirical support require independent review.

## Build and review the Research Atlas

```sh
python3 -m research_engine build corpus.db --corpus hindu_scriptures_v1
python3 -m research_engine.atlas corpus.db --corpus hindu_scriptures_v1 > candidates.json
python3 -m research_engine.atlas corpus.db --votes votes.json > reviewed-atlas.json
python3 -m research_engine.atlas corpus.db --votes votes.json --queries queries.json \
  --html atlas.html > atlas.json
```

Use the same corpus directory for the build and Atlas runs. Both commands default to the bundled `hindu_scriptures_v1` corpus. Atlas verifies that the index matches the corpus and checks eligible passages against their local transcriptions. In `candidates.json`, use `graph.records` to find an accepted candidate, inspect its passage in `graph.passages`, and copy its ID and exact quote into a vote. Use the canonical subject and object IDs from `graph.edges` in hypothesis queries.

Each optional input is a UTF-8 JSON array.

| Flag | Array contents |
|---|---|
| `--votes votes.json` | Objects with nonblank strings `id`, `quote`, `reviewer`, `school`, and `decision` (`confirm` or `reject`). Vote only on accepted records and copy the exact quote. Each reviewer may vote once per record, and all votes on that record must agree on the school. |
| `--queries queries.json` | Objects with the five nonblank string selectors `source_id`, `school`, `subject`, `relation`, and `object`. Use distinct canonical entity IDs for subject and object. Valid relations are `PRECEDES`, `CAUSES`, `PART_OF`, `CAUSE_THEN_ORDER`, and `PART_OF_CAUSE`. |
| `--heldout heldout.json` | Unique record IDs in packet order. The records must have no review votes. |
| `--ratings ratings.json` | Objects with `id`, `reviewer`, `label` (`valid`, `invalid`, or `unsure`), and a nonblank `note`. Supply `--heldout` and one rating from each of the same two reviewers for every packet item. |

Atlas prints sorted-key UTF-8 JSON with the graph, proofs, query and assessment pairs in input order, and up to ten research leads. The optional HTML workspace contains the graph, proofs, assessments, and leads. The destination directory must exist, and the file must be distinct from the inputs, including symlink and hardlink aliases. Atlas writes HTML after validation and leaves opening it to the reader. Input errors exit with status 2 and a diagnostic on stderr.

Atlas extracts explicit relations from eligible translations. It skips unverified OCR, mixed or secondary content, and duplicate verse or sutra references. A wording match establishes a candidate for review. Proofs use confirmed edges with a school attribution, within one source and school. Two-step proofs require distinct passages and use only temporal chaining, cause followed by temporal order, or part-of followed by cause. Temporal order alone cannot establish causation. Query assessments report support and alternatives within this graph, where a reversed `PRECEDES` can count as counterevidence. An unresolved query leaves the claim open. Leads are questions for further research, and transcription checks leave edition accuracy and interpretation to reviewers.

### P13 independent scholarly evaluation

1. Before tuning, an independent coordinator reserves unseen passages outside the development cases and records the sampling and exclusion criteria. Keep those passages out of rule development and review votes. Freeze the code, index, and corpus snapshot before producing the held-out record IDs from the reserved passages.
2. Generate the packet with the command below. The coordinator privately distributes only `evaluation.packet` and access to the cited sources to two independent scholars. The full Atlas JSON and HTML contain extraction and review information and stay with the coordinator.
3. Collect each scholar's judgments separately before either scholar sees the other's labels. Document each scholar's qualifications and record the labels, notes, disagreements, and exclusions. Keep the original judgments for scoring.
4. Run the scoring command after both sets of ratings arrive. Report aggregate and per-relation results, including sample sizes, agreement, disagreements, exclusions, and precision and recall denominators. Scoring excludes disagreements and any item marked `unsure`. Per-relation results can be obtained by scoring matching subsets of the held-out IDs and ratings. Candidate-only recall measures agreed-valid records accepted by the rules among the packet's agreed-valid candidates. It cannot count valid relations for which extraction produced no record. Estimating passage-level recall would require independent annotation of the reserved passages. Never invent participants or results.

```sh
python3 -m research_engine.atlas corpus.db --votes votes.json \
  --heldout heldout.json > atlas-packet-run.json
python3 -m research_engine.atlas corpus.db --votes votes.json \
  --heldout heldout.json --ratings ratings.json > atlas-evaluation-run.json
```

Without `--heldout`, the JSON's `packet` and `evaluation` are null. With `--heldout`, the packet is also available under `evaluation.packet`. When ratings are supplied, `evaluation.score` includes counts, precision and recall, with null for ratios whose denominators are zero.

## Field Atlas

Build the index from the repository root, then generate a development run from the bundled corpus.

```sh
python3 -m research_engine build corpus.db --corpus hindu_scriptures_v1
python3 -m research_engine.field_atlas corpus.db --corpus hindu_scriptures_v1 > field-candidates.json
python3 - <<'PY'
import json
from pathlib import Path

graph = json.loads(Path("field-candidates.json").read_text(encoding="utf-8"))["graph"]
passage_id = "mahabharata_ganguli_v1:58473-58510"
record, = (r for r in graph["records"] if r["passage_id"] == passage_id
           and r["quote"] == "The Homa is the cause of the clouds.")
passage = graph["passages"][passage_id]
assert passage["text"][record["start"]:record["end"]] == record["quote"]
assert record["checks"]["transcription_match"]
assert record["review_status"] == "unreviewed"
print(record["reference"], record["quote"], record["decision"])
print(record["analysis"])
print(json.dumps(graph["coverage"], ensure_ascii=False, indent=2))
PY
```

This candidate-only development example locates a causal cue in Ganguli's *Mahabharata*, Book 3, Section 313. The text, offsets, source line checks, and attribution give a reviewer the starting context. `--corpus` defaults to the bundled directory. For a different corpus, use the same directory for the build and every Field Atlas run.

### Review real candidates and replay votes

Set `REVIEWER_NAME` and `SCHOOL_NAME` to the actual reviewer's name and school attribution. Supply both flags together. For P13, freeze the reserve before tuning and pass the same `--reserve` file throughout review and replay. The reserve can protect passages before any held-out candidate IDs exist.

```sh
python3 -m research_engine.field_atlas corpus.db \
  --reviewer "$REVIEWER_NAME" --school "$SCHOOL_NAME" > field-reviewed.json
```

The interview reads stdin and shows accepted candidates, their passages, and their proposed triples on stderr. Use `confirm`, `reject`, `correct`, `skip`, or `quit`. Add `--review-deferred` with both reviewer flags to see deferred candidates with their reason and analysis. For those candidates the available commands are `correct`, `skip`, and `quit`. For a correction, enter the subject, relation, and object in that order. Arguments must be verbatim spans of the quote that identify distinct entities. Supported correction relations are `PRECEDES`, `CAUSES`, `PART_OF`, `DEPENDS_ON`, and `IS_DISTINCT_FROM`.

Existing votes go in a UTF-8 JSON array passed with `--votes`. Each vote contains `id`, the exact `quote`, `reviewer`, `school`, and `decision` (`confirm` or `reject`). A correction is a confirmation with a `correction` object containing exactly `subject`, `relation`, and `object`. A deferred record requires this correction to contribute an effective triple and still counts as an extraction abstention. Each reviewer may vote once per record, and reviewers of the same record must use the same school attribution. Confirmations with conflicting corrections or a mix of confirmations and rejections leave the record disputed.

Overlapping chunks that cite the same verified source span produce one representative record. The representative is selected by passage ID and then record ID. For duplicate groups, `occurrences` lists every original `id`, `passage_id`, and zero-based, half-open `start` and `end`, including the representative. The dashboard can open each linked passage. Separate source spans and editions produce separate records. Conflicting interpretations of the same span are deferred.

Pass an existing vote file directly to `--votes` to replay legacy IDs whose original extraction evidence still exists and agrees with the representative. The original IDs remain in the exported votes. Identical votes from the same reviewer that map to one representative count once. Conflicting votes for that reviewer or transfers from conflicting interpretations fail validation.

Save the accumulated votes to a new file and replay them without an interview. Keep the corpus, index, and code version fixed for reproducibility.

```sh
python3 - <<'PY'
import json
from pathlib import Path

result = json.loads(Path("field-reviewed.json").read_text(encoding="utf-8"))
Path("field-votes.json").write_text(
    json.dumps(result["votes"], ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
)
PY
python3 -m research_engine.field_atlas corpus.db --votes field-votes.json > field-replayed.json
```

Field Atlas prints sorted-key UTF-8 JSON containing `graph`, `votes`, `proofs`, `hypotheses`, and `evaluation`. Invalid inputs produce a stderr diagnostic and exit status 2. The command reads the index, corpus, votes, and evaluation inputs in place. Redirect stdout to a separate destination to save each result.

### Use a persistent store and offline dashboard

```sh
python3 -m research_engine.field_atlas corpus.db --store field-atlas.db \
  --html field-dashboard.html > field-dashboard-run.json
```

Open `field-dashboard.html` locally to inspect candidates, review status, confirmed edges, and proof evidence. Set the reviewer name and school in the dashboard, stage decisions, and use **Download merged votes** to export `field-atlas-votes.json`. Import the export to apply the votes, update the store, and regenerate the dashboard.

```sh
python3 -m research_engine.field_atlas corpus.db --store field-atlas.db \
  --votes field-atlas-votes.json --html field-dashboard.html > field-dashboard-replayed.json
```

Use a separate SQLite file for the store. A successful run retains cached extraction and votes for reuse. Passage edits and changes to the extraction version or predecessor evidence invalidate affected cache entries. A vote is dropped when its record disappears or its evidence fingerprint changes, including linked antecedent evidence. Review refreshed candidates before voting again. Rebuild the corpus index when its source inputs change. For a held-out run, pass the same `--reserve` and, once available, `--heldout` when generating the dashboard or applying its export. Keep the full JSON, store, and dashboard private because they contain reserved material.

### Inspect coverage and follow proof steps

`graph.coverage.scanned` counts the indexed passages and `skipped` counts those ruled ineligible. Eligibility excludes material flagged as unverified OCR, mixed or secondary content, or repeated verse or sutra references. `total` and `by_source` count distinct eligible passages with any match, accepted candidate, review, and confirmation. These counts include the eligible held-out passages in their denominators. `fraction` is confirmed passages divided by eligible passages, with null for an empty denominator. `relations` counts confirmed edges, so multiple edges in one passage can increase those counts. Unindexed material and relations outside the grammar are outside what these counts can measure.

With the bundled index and an empty vote set, Field Atlas scanned 28,138 passages and skipped 6,105. Of the 22,033 eligible passages, 1,810 had matches and 15 had accepted candidates, representing 12 distinct accepted source spans. A single representative can count toward coverage for several linked passages. The run had zero reviewed or confirmed passages. See [FIELD_RESULTS.md](FIELD_RESULTS.md) for the comparison with the baseline.

To check a chain from genuine independent premises, collect the scholars' actual review votes and save them in `field-votes.json`. Use the replay above with the frozen corpus, index, code, and reserve if applicable. Check that each premise cites a distinct source occurrence in a separate development passage and that all edges are confirmed within the same edition source and school. Open each step in the dashboard or follow the ordered `steps`, `passages`, and `evidence` arrays in the replay. The step ID identifies the effective edge, which can differ from the record ID after a correction. Follow `evidence.original_id` to the record, then inspect the cited passage, quotation, offsets, attribution, speaker, and each review.

```sh
python3 - <<'PY'
import json
from pathlib import Path

result = json.loads(Path("field-replayed.json").read_text(encoding="utf-8"))
records = {r["id"]: r for r in result["graph"]["records"]}
passages = result["graph"]["passages"]
edges = {e["id"]: e for e in result["graph"]["edges"]}
for proof in result["proofs"]:
    if len(proof["steps"]) < 2:
        continue
    print(proof["source_id"], proof["school"], proof["subject"], proof["relation"], proof["object"])
    for step, passage_id, evidence in zip(proof["steps"], proof["passages"], proof["evidence"], strict=True):
        record = records[evidence["original_id"]]
        edge = edges[step]
        assert edge["id"] == evidence["effective"]["id"]
        assert edge["passage_id"] == passage_id == record["passage_id"]
        assert edge["school"] == proof["school"] and edge["source_id"] == proof["source_id"]
        for citation in record.get("occurrences", [record]):
            passage = passages[citation["passage_id"]]
            start, end = citation["start"], citation["end"]
            assert passage["text"][start:end] == evidence["quote"]
            print(step, passage["id"], passage["reference"], passage["edition"], passage["translator"])
            print(start, end, passage["line_start"], passage["line_end"], evidence["quote"])
        print(record["checks"])
        print(evidence["speaker"], evidence["effective"], evidence["reviews"])
for hypothesis in result["hypotheses"]:
    print(hypothesis["lead"], hypothesis["assessment"])
    for record_id in hypothesis["negative_leads"]:
        record = records[record_id]
        print(record_id, record["passage_id"], record["reference"], record["quote"], record["checks"])
PY
```

The grammar detects a small set of explicit English temporal, causal, and part-whole cues. It can miss paraphrases and implicit relations and defer ambiguous, quoted, bracketed, conditional, or hedged matches. Speaker attribution uses explicit speech cues and local quotation scope. A missing speaker leaves attribution open, and a detected speaker still needs contextual verification. Entity aliasing uses a small spelling map for terms such as `Kṛṣṇa` and `Krishna`. Inspect the source wording and context for distinct senses of a shared spelling. Transcription checks establish a match to the local edition. Inspect the manifest and the edition for translation choices, source notes, and embedded editorial material before attributing a claim.

Proofs are scoped to confirmed edges within one source and school. The permitted two-step patterns are temporal chaining, cause followed by temporal order, and part-of followed by cause. They require two distinct passages and three distinct entities. Three-step temporal and causal paths require three distinct passages and four distinct entities. For counterevidence, inspect `hypotheses[].assessment.support`, `alternatives`, and `status`. A confirmed reverse `PRECEDES` proof can make an assessment contested or supply counterevidence. Follow each alternative's ordered evidence as above. Read each `negative_leads` record in its passage too. Those IDs are textual denials for follow-up review.

If a genuine second review disputes a premise, replay the accumulated vote file to a new result using the same inputs. Compare the premise by original ID across the two runs. In the newer run check for `review_status: "disputed"` and `effective: null`, then check that the old effective ID is absent from `graph.edges` and from every proof's `steps`. Read the remaining evidence and assessments for any independently supported alternative. The proposed five independently reviewed chains and a genuine disputed-withdrawal replay are pending. The fixture below exercises proof construction with illustrative votes.

### Run the field benchmark and trace the Gita example

```sh
python3 -m research_engine.field_benchmark
python3 -m research_engine.field_benchmark examples/field_reasoning.json
```

The default benchmark reads [the frozen gold fixture](tests/field_gold.json). Extraction compares accepted tuples by case, passage ID, zero-based half-open span, and exact triple. Reasoning adjudicates supplied records and votes, then compares multi-step proofs by case, source, school, resolved triple, and ordered effective edge IDs. Alternative proofs count separately.

| Fixture and suite | Cases | True positives | False positives | False negatives | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gold extraction | 8 | 22 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Gold reasoning | 5 | 8 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Gita demo extraction | 0 | 0 | 0 | 0 | null | null | null |
| Gita demo reasoning | 1 | 1 | 0 | 0 | 1.0 | 1.0 | 1.0 |

These scores measure agreement with a small local fixture of source excerpts and synthetic cases. The extraction verifier checks exact substring presence within supplied passage text. The scores leave edition and scan accuracy, corpus-wide relation coverage, and scholarly validity open. The reasoning fixtures start from supplied records and votes, so their scores measure proof construction separately from extraction.

The [Gita demo](examples/field_reasoning.json) uses three manual fragments from Edwin Arnold's translation, lines 576–578. Its interpretive records and illustrative confirm votes yield three direct edges and one `CAUSAL_PATH` from attraction through desire and passion to recklessness. The last link reads across the line break, from “passion breeds” to “Recklessness”. The following command checks each fragment against the bundled transcription and prints the path with its cited evidence.

```sh
python3 - <<'PY'
import json
from pathlib import Path
from research_engine import adjudication, reach, traces

case, = json.loads(Path("examples/field_reasoning.json").read_text(encoding="utf-8"))["reasoning"]
passages = case["passages"]
lines = Path("hindu_scriptures_v1/sources/bhagavad_gita_arnold.txt").read_text(encoding="utf-8").split("\n")
for row in passages.values():
    assert row["text"] == "\n".join(lines[row["line_start"] - 1:row["line_end"]]).strip()

records = adjudication.apply(case["records"], case["votes"])
edges = reach.measure(passages, records, len(passages))["edges"]
path, = (proof for proof in traces.trace(edges, records) if proof["relation"] == "CAUSAL_PATH")
print(path["subject"], path["relation"], path["object"])
for evidence in path["evidence"]:
    print(evidence["reference"], evidence["quote"], evidence["effective"])
PY
```

### Reserve and score a Field Atlas packet under P13

Before tuning, have an independent coordinator select complete overlap components of unseen eligible passages using passage metadata. Record the sampling and development exclusions, then freeze the reserve as JSON with `index_sha256` and `groups` as described in [FIELD_BASELINE.md](FIELD_BASELINE.md). Use `--reserve` during development review to protect the selected components and passages that depend on their pronoun context. Field Atlas refuses votes on reserved evidence. Keep the sample out of rule development and freeze the evaluated code, corpus, and index before packet generation.

The coordinator can generate the bundled P13 packet in a private directory from the frozen digital index. The held-out array includes each representative whose passage is in the reserve, regardless of extraction decision. Use the reserve matching the index metadata. The bundled reserve was frozen with SQLite 3.43.1.

```sh
set -e
umask 077
private_dir=$(mktemp -d)
reserve=tests/field_reserve.json
python3 -m research_engine.field_atlas corpus.db --reserve "$reserve" > "$private_dir/run.json"
python3 - "$private_dir" "$reserve" <<'PY'
import json
import sys
from pathlib import Path

directory, reserve_path = map(Path, sys.argv[1:])
reserve = json.loads(reserve_path.read_text(encoding="utf-8"))
result = json.loads((directory / "run.json").read_text(encoding="utf-8"))
reserved = {passage_id for group in reserve["groups"] for passage_id in group}
graph = result["graph"]
ids = [r["id"] for r in graph["records"] if r["passage_id"] in reserved]
(directory / "heldout.json").write_text(json.dumps(ids) + "\n", encoding="utf-8")
fields = ("id", "work", "reference", "source_id", "edition", "translator",
          "line_start", "line_end", "text")
passages = [{field: graph["passages"][pid][field] for field in fields} for pid in sorted(reserved)]
(directory / "passages-for-annotation.json").write_text(
    json.dumps(passages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
PY
python3 -m research_engine.field_atlas corpus.db --reserve "$reserve" \
  --heldout "$private_dir/heldout.json" > "$private_dir/packet-run.json"
python3 - "$private_dir" <<'PY'
import json
import sys
from pathlib import Path

directory = Path(sys.argv[1])
result = json.loads((directory / "packet-run.json").read_text(encoding="utf-8"))
(directory / "blind-packet.json").write_text(
    json.dumps(result["evaluation"]["packet"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
PY
```

Give the same two qualified scholars `passages-for-annotation.json` and access to the cited editions so they can independently annotate the complete reserve before seeing candidate suggestions. Ask each scholar to record the subject, relation, object, and exact citation for each relation they identify, and to record a zero result for passages where they identify none. The file includes passages with no extraction hits. Once both annotations are recorded, provide `blind-packet.json` for independent candidate ratings. Share neither the extraction decisions nor the other scholar's judgments. Record reviewer qualifications and keep the full run private.

After both scholars submit, the coordinator collects their actual ratings in `ratings.json` as a JSON array of objects with `id`, `reviewer`, `label` (`valid`, `invalid`, or `unsure`), and a nonblank `note`. Both reviewers must rate every packet item. The coordinator reconciles the independent passage annotations, matches agreed relations to the packet, and supplies `missed.json`. Each agreed relation with no packet candidate gets one entry with exactly `id`, `work`, and `relation`, all nonblank strings, with an ID unique among misses and absent from the graph. Count the same cited relation once across overlapping passages. Use an empty array only if the completed annotation found zero agreed omissions.

```sh
python3 -m research_engine.field_validation "$private_dir/packet-run.json" "$reserve" \
  "$private_dir/ratings.json" "$private_dir/missed.json" > "$private_dir/scores.json"
```

The validator checks that every reserved candidate appears once in the blind packet and that the packet matches the graph. Read `overall`, `by_work`, and `by_relation` for the counts and ratios. An agreed-valid acceptance is a true positive and an agreed-invalid acceptance is a false positive. An agreed-valid nonacceptance or an agreed omission is a false negative. Exclusions cover disagreements and any `unsure` rating, including agreement on `unsure`. Report the rated candidate total, agreements, exclusions, unsure items, extraction abstentions, and misses alongside the ratios. Precision is `tp / (tp + fp)` and recall is `tp / (tp + fn)`. A zero denominator yields null. The optional Field Atlas `--ratings` output under `evaluation` reports candidate-only scores and omits the independently annotated misses.

The bundled reserve covers five overlap components and 12 passages from five eligible works. This small digital sample has limited relation coverage and leaves OCR, excluded material, and corpus-wide accuracy outside the evaluation. Independent annotations, paired ratings, P13 scores, and the proposed 90% precision threshold are pending.

## Inspect a standalone search

To see a new search, run the following commands and open `search.html` in a browser. The file works offline. Each stage shows its query, ordering, top candidates and decisions. Follow a result number to inspect the original passage, context, source lines, translator, license and quality flags.

```sh
python3 -m research_engine search corpus.db "consciousness and matter" --strategy phrase-first --limit 5 --html > search.html
python3 -m research_engine search corpus.db "consciousness and matter" --strategy phrase-first --limit 5 --explain > search.json
python3 -m research_engine replay corpus.db search.json
```

Without an output flag, search returns the original list of passages and context as JSON. Reports and traces contain the search text and full evidence. Save them locally and review the editions’ licenses before sharing.

## How retrieval works

1. **Filter.** `--work` restricts all stages to the specified work using SQLite NOCASE. An explicit `--reference` runs first, ordered by source ID, source line and passage ID. With a query too, later stages can return other references within that work.
2. **Search.** Choose a strategy below. The local tokenizer applies Porter stemming with Unicode tokenization. Phrase matches preserve adjacent token order, including stop words. They may include inflected forms. BM25 keywords use lowercase alphanumeric tokens, skip the [stop list](research_engine/retrieval.py) and remove duplicates in query order. User punctuation never acts as a search operator.
3. **Rank.** SQLite FTS5 scores the phrase and keyword lists separately. Lower scores rank first. Weights are 2 for work, 3 for reference and 1 for passage text. Passage ID breaks score ties. ID itself is unindexed.
4. **Merge.** Walk stages in order, keeping each passage ID once. Different editions and repeated printed numbers remain distinct. For a limit of k results, the trace shows up to k candidates per stage and flags further matches. A later candidate beyond k cannot enter the final list because the first k IDs in that stage are already distinct.
5. **Expand context.** Include the other verses of the same Rigveda hymn or adjacent chunks from the same source, ordered by line and passage ID. `--neighbors 0` disables context. Context never changes rank.

| Option | Search order after any exact reference |
|---|---|
| `--strategy guided` (research default) | Infer one named work, then prioritize a named text, ordered phrase, related wording and finally keyword hits |
| `--strategy bm25` (default) | Match any retained keyword |
| `--strategy phrase` | Match the full token sequence |
| `--strategy phrase-first` | Match the sequence, then fill remaining places with keyword hits |

The worked example supplies a reference explicitly. Rigveda 10.129.7 comes first because of that input. It also matched both text strategies, so those entries point back to result 1. To reproduce the example with all three stages, run

```sh
python3 -m research_engine search corpus.db "this creation" --work Rigveda --reference 10.129.7 --strategy phrase-first --limit 3 --explain
```

## Reproducibility and evaluation

Use the same engine code, corpus files, options, Python and SQLite versions for reproducible output. A build verifies each included source checksum and passage line range, then records SHA-256 hashes of the manifest, schema and indexed partitions. Rebuild older indexes to add these fingerprints. Replay reruns the saved request, compares the entire parsed trace including versions and evidence, and exits with status 1 on differences. It identifies changed sections. A match establishes repeatability of that run, not scholarly accuracy.

Pre-pilot studies remain readable as saved snapshots. Replaying them with the pilot code reports differences in `engine` and `analysis` because the engine fingerprints changed and the analysis now contains proposition records, even for an empty list. Studies with follow-ups also report `followups`. Use the original code and input snapshots for exact historical replay.

```sh
python3 -m unittest -v
python3 -m research_engine evaluate corpus.db
python3 -m research_engine build corpus-ocr.db --include-ocr
python3 -m research_engine evaluate corpus-ocr.db
```

OCR is opt-in discovery material. Verify quotations against scans. The separately licensed noncommercial partition requires `--include-noncommercial`.

The starter evaluation reports ranked IDs and the first hit matching the expected work and reference prefix. The default BM25 search hits 2 of 7 questions on digital transcriptions and 5 of 7 with OCR enabled. Three questions target OCR-only texts. The negative control requires claim review and is excluded. Measuring Recall@10 requires reviewed passage-level judgments.

## Historical retrieval and audit baseline

```sh
python3 -m research_engine evaluate corpus-ocr.db --strategy guided --questions tests/anchors.jsonl
python3 -m research_engine audit corpus-ocr.db
```

| Development diagnostic | Result |
|---|---|
| Guided hits by work and reference range | 4/7 digital only, 7/7 including OCR |
| Selected passage IDs in the top 10 with OCR | 9/10. Rigveda 10.90.14 occurs in the surrounding hymn but missed the ranked list. |
| Excerpts matched to local transcriptions | 136/136 over eight questions including 65 OCR passages |
| Wording checks and alternative leads | 28/28 wording checks and 4/4 selected alternative leads |

See the [retrieval results](examples/guided-evaluation.json) and [research audit](examples/audit.json). These small [development cases](tests/anchors.jsonl) informed the rules. They cannot establish general Recall@10, actual contradiction recall or faithfulness to a printed edition. The audit counts each question separately and includes the two reading probes. It checks literal wording and transcription integrity. The remaining research targets require independent reviewers, held-out questions and broader source coverage.

## Temporal extraction evaluation

```sh
python3 -m tests.proposition_metrics
```

| `PRECEDES` source type | Cases | True positives | False positives | False negatives | Precision | Recall | Abstentions |
|---|---:|---:|---:|---:|---:|---:|---:|
| Digital translation | 16 | 7 | 0 | 1 | 100% | 87.5% | 7 |
| Mixed or secondary content | 2 | 0 | 0 | 0 | Undefined | Undefined | 2 |
| Unverified OCR | 2 | 0 | 0 | 0 | Undefined | Undefined | 2 |

The diagnostic matches accepted subject, object and both offsets exactly. An abstention is a case with at least one `defer` and zero `accept` decisions. The digital miss was a comparison whose subject contains a comma-delimited modifier. The mixed and OCR groups have zero accepted predictions and zero labeled positives, so both ratios are undefined. The 20 local synthetic cases use a stand-in verifier that checks only quote presence. These measurements describe the fixture and leave generalization, interpretation and edition or scan accuracy open. [Temporal fixture](tests/temporal_eval.jsonl)

Broader rule coverage requires held-out judgments and source checks. The offline explorer stores reviewed propositions with their provenance across studies. [Project context](PROJECT_CONTEXT.md)

## Origin questions (Q0 and Q1)

Origin questions add an `origins` search and an `analysis.origins` block with `target`, `proposed` and `records`.

```sh
python3 -m research_engine build corpus.db
python3 -m research_engine research corpus.db "How do the texts describe the relationship between consciousness and matter?" > q0.json
python3 -m research_engine research corpus.db "What does the Mahabharata say arises from consciousness?" > q1.json
```

These use the default settings: `--limit 5`, `--follow 0`, no `--work` and no `--reference`.
Q0 is a broad comparison. Its `target` is null and `proposed` is empty, so it states no direction.
Q1 proposes `Space` from "From Consciousness proceeds Space." in `mahabharata_ganguli_v3:45641-45668`, spoken by `The preceptor`.

Limits:

- Proposals report wording only. Every record keeps `interpretation` `unresolved` or `wording` and confers no reviewer approval.
- Whether "proceeds" means causation is not decided.
- Only production and origin verbs are extracted. Other causal wording, such as "caused by", is not.
- Questions that `origin_query.plan` does not recognize run no origin search and propose nothing.
- Results so far cover 30 provisional development cases. Independent evaluation has not run.

See [LANGUAGE_RESULTS.md](LANGUAGE_RESULTS.md) for the full comparison and [examples/origin_review.json](examples/origin_review.json) for the reviewer worksheet.

## Milestone 1 development run and origin reviews

### Supported question wording

`origin_intent.plan` accepts these forms. Case and final punctuation do not matter.

- "What arises from X?" and the verbs proceeds, comes, springs, flows, emerges, is born and is produced.
- "What does the Mahabharata say arises from X?" with any of those verbs and any known work name.
- "Which things arise from X?" and "What results from X?"
- A leading or trailing attribution: "According to the Mahabharata, …", "… as per the Mahabharata", "… in the Mahabharata".
- "creation sequence" or "order of creation" anywhere in the question gives a broad plan with `target` null.

Limits:

- X is one to four words. A new form rejects X with and, or or from, or X ending in a preposition.
  The older `origin_query` forms run first and can still accept a compound X, such as "water and earth".
- Questions such as "Where does space come from?" get no plan. They run no origin search and propose nothing.

### Extraction grammar and its limits

`origin_text.extract` combines the earlier patterns with the dependency grammar in `origin_dependencies`.

- Active: "From Consciousness proceeds Space." and "Pleasure arises from union."
- Passive and inverted: "Space is produced from Consciousness." and "from Water is produced the Earth."
- Negation: "Consciousness does not arise from matter." sets `negative` true.
- Agent passives with "by", such as "Earth is produced by Water.", are kept only with `include_agents=True`. Studies set it.
- Hedges and conditions set the `uncertain` flag. They do not remove the record.
- Not extracted: verbs outside the lexicon, such as "came out of", and causal wording such as "caused by".
- `ambiguous` marks unclear or pronoun arguments, several verbs, parser disagreement or unclear speech bounds.
  A flag means a reviewer should read the clause closely.

### Generate the development results

```sh
python3 scripts/m1_development.py
```

Run it from the repository root. It needs only the standard library and the local corpus.
It writes `examples/m1_results.json` (the `origin_metrics.score` output) and `examples/m1_review.json`.
The worksheet has status `pending` and one item per selected record, in case and record order.
Each item has `case_id`, `question`, `meaning_id`, the full `record`, and empty `reviewer`, `version`, `decision` and `note`.
Measured outcomes are in [LANGUAGE_RESULTS.md](LANGUAGE_RESULTS.md).

### Review a record against the source

Open the source at `hindu_scriptures_v1/sources/<source_id>.txt`. Lines are one-based.
Go to `record.checks.quote_start` through `record.checks.quote_end`. Then check four things:

1. Direction. `origin` must be what the text says the `result` comes from. Reversed roles mean reject.
2. Wording. `quote` must match the source exactly. `predicate` must be the verb the text uses.
   "proceeds" is not "is caused by". Do not accept a stronger reading than the words give.
3. Speaker. `speaker` and `speech.cue` must name who says the line in the source.
   A narrator, an embedded speaker and `None` are different answers.
4. Missing qualifications. Read the sentences around the quote. Look for negation, a condition, a simile,
   a "some say" report, or a following line that limits the claim. A record that drops one is a reject.

### Keep completed judgments in a separate file

Never fill in `examples/m1_review.json` itself. It is generated and the script overwrites it.
Copy it to your own file, such as `reviews/m1_completed.json`, and fill in that copy.
Use your real name in `reviewer` and a version label in `version`.
Set `decision` to `confirm` or `reject`. Write a nonblank `note`.

Convert the completed copy to `kind="origin"` JSONL for `--reviews`:

```python
import json
import sys

sheet = json.loads(open(sys.argv[1], encoding="utf-8").read())
with open(sys.argv[2], "w", encoding="utf-8") as out:
    for item in sheet["items"]:
        if not item["decision"]:
            continue
        entry = dict(kind="origin", question=item["question"], meaning_id=item["meaning_id"],
                     passage_id=item["record"]["passage_id"], quote=item["record"]["quote"],
                     reviewer=item["reviewer"], version=item["version"],
                     decision=item["decision"], note=item["note"])
        out.write(json.dumps(entry, ensure_ascii=False) + "\n")
```

Copy `question`, `meaning_id`, `passage_id` and `quote` exactly. The engine matches them character for character.

### Replay with reviews

```sh
python3 -m research_engine research corpus.db "What does the Mahabharata say arises from consciousness?" --reviews reviews.jsonl > reviewed.json
python3 -m research_engine replay corpus.db reviewed.json --reviews reviews.jsonl
```

Reviews land in `analysis.origin_reviews`, aligned with `analysis.origins.records`.
Each row has `meaning_id`, `review_status` and the matching `reviews`. Machine proposals do not change.

- Rejection: the whole file fails with "Invalid origin review" when an entry is malformed.
  That covers a blank field, a decision other than `confirm` or `reject`, or a `meaning_id` absent from the study.
  It also covers a changed `passage_id` or `quote`, a repeated (`meaning_id`, `reviewer`, `version`),
  or a review for a question whose study has no origin records.
  A changed extraction gives a new `meaning_id`. Old reviews of the old record then fail and need a fresh review.
- Disputes: `confirm` and `reject` on one record give `review_status` `disputed`. Both reviews are kept.
  Resolve a dispute with a new review under a new `version`. Do not delete the earlier entries.
- Corrections: a review cannot edit a record. Reject it and put the correction in `note`.
  Name the field and the source line, for example: `origin and result reversed; source line 45648`.
  Corrections in notes inform later grammar changes. They never change a machine record directly.

The historical worksheet `examples/origin_review.json` is separate. It records the original Q1 inspection.
Do not merge milestone 1 judgments into it.
