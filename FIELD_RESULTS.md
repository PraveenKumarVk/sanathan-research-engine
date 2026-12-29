# Field Atlas results

Measured at `badeb7a` with Python 3.12.1, SQLite 3.43.1, and jsdom 25.0.1. The baseline was reproduced from `ca5e8c8` using the same bundled digital index, and all 18 acceptance IDs, passage spans, and source coordinates matched [FIELD_BASELINE.md](FIELD_BASELINE.md).

## Corpus and output checks

Built the bundled corpus in a fresh private `mktemp -d` directory with `python3 -m research_engine build "$out/corpus.db" --corpus hindu_scriptures_v1`. Ran Field Atlas with `--reserve tests/field_reserve.json`, first by itself and then twice with `--store "$out/field.db" --html "$out/dashboard.html"`. Both `cmp` comparisons exited 0. Plain, cold-store, and warm-store stdout were each 44,791,463 bytes. Distinct source spans below use the source ID and exact half-open transcription coordinates.

Ran the README packet workflow privately. The blind packet matched the unrated panel projection and the separate annotation export covered every reserved passage, including passages with zero extraction hits.

| Measure | Baseline | Current |
| --- | ---: | ---: |
| Indexed passages scanned | 28,138 | 28,138 |
| Ineligible passages skipped | 6,105 | 6,105 |
| Eligible passages | 22,033 | 22,033 |
| Passages with a match | 1,805 | 1,810 |
| Passages with an acceptance | 18 | 15 |
| Output records | 2,163 | 2,017 |
| Deferred records | 2,145 | 2,005 |
| Accepted records | 18 | 12 |
| Rejected records | 0 | 0 |
| Distinct matched source spans | 2,006 | 2,017 |
| Distinct accepted source spans | 14 | 12 |
| Votes, reviewed passages, confirmed passages, edges, proofs, and hypotheses | 0 each | 0 each |

Accepted records by relation were `PRECEDES` 8 → 5, `CAUSES` 6 → 5, `PART_OF` 3 → 1, and `DEPENDS_ON` 1 → 1. Before collapse, the current extraction had 2,173 chunk-local records, with 15 accepted and 2,158 deferred. The output contains 156 duplicate groups, all pairs, and 1,861 singletons. Each group includes both passage links. Fifty-three grouped spans remain deferred because their overlapping interpretations conflict. Both runs had a confirmed passage fraction of 0 and null evaluation.

| Source | Eligible passages | Matched before → after | Passages with an acceptance before → after |
| --- | ---: | ---: | ---: |
| `bhagavad_gita_arnold` | 73 | 10 → 10 | 0 → 0 |
| `mahabharata_ganguli_v1` | 2,408 | 289 → 289 | 1 → 1 |
| `mahabharata_ganguli_v2` | 2,518 | 413 → 411 | 5 → 2 |
| `mahabharata_ganguli_v3` | 3,020 | 515 → 519 | 8 → 8 |
| `mahabharata_ganguli_v4` | 1,650 | 301 → 301 | 2 → 2 |
| `ramayana_griffith` | 1,318 | 90 → 91 | 0 → 0 |
| `rigveda_griffith_rayudu` | 10,492 | 95 → 96 | 1 → 2 |
| `vishnu_purana_dutt` | 554 | 92 → 93 | 1 → 0 |

Checked every quote in the baseline output, current output, and raw cache against its half-open passage slice and the original transcription. Every `transcription_match` was true and independently reproduced by the verifier. Checked all 312 occurrence entries, including 156 aliases, against their original cached records and exact transcription coordinates. Each alias shares its representative's source span and all 2,173 cached evidence IDs were accounted for once. One deferred Ganguli volume 4 record in `mahabharata_ganguli_v4:29443-29484` cites wording that appears twice in its passage. Its offsets point to lines 29477–29478, while the verifier's `quote_start` and `quote_end` report the first match at 29450–29451. The exact slice and transcription match both check out. The line-metadata discrepancy is present in both runs and remains unresolved.

## Development acceptance audit

Compared every accepted baseline record with the current result by exact source coordinates. Seven accepted spans retained the same record and interpretation. The table covers the remaining baseline spans and the new acceptance. Line numbers refer to the bundled source files.

| Source and lines | Before → after | Inspection |
| --- | --- | --- |
| Ganguli v2, 36755–36756 | Two `PART_OF` records → no candidate | The sentence describes a misprint in the Asiatic Society edition. The editorial sentence is now skipped in both chunks. |
| Ganguli v2, 37632 | `PRECEDES` → deferred | “Telang follows Sankara” describes a translator following an interpretation. The extraction now leaves the temporal reading unresolved. |
| Ganguli v3, 56087–56088 | Two `PRECEDES` records → one | The passage puts birth before death. Both chunks cite the same sentence and retain their own offsets. |
| Ganguli v3, 70147 | Two `PRECEDES` records → one | “Singha follows the commentator” is in a translator's note and describes interpretive agreement. The deduplicated acceptance remains a questionable temporal extraction. |
| Ganguli v4, 9492 | Two `CAUSES` records → one | The gift-of-drink sentence occupies source span `9492:28–9492:71`. The single dashboard candidate opens both `mahabharata_ganguli_v4:9468-9493` at `[1719, 1762)` and `mahabharata_ganguli_v4:9490-9516` at `[174, 217)`. jsdom verified both highlights and navigation in both directions. |
| Rigveda, 3058 | `PRECEDES` with object “Night closely” → `PRECEDES` with object “Night” | The wording places Savitar's dominion before Night. “Closely” modifies the verb. The source span is unchanged. |
| Rigveda, 13155 | No acceptance → `PRECEDES` | The declarative clause places the world's production before the gods. The two neighboring questions remain in context and yield no claims. |
| Dutt Vishnu Purana, 7884–7885 | `PRECEDES` → deferred | Sagara's sons follow Asamanjas's example. That reading supplies no explicit temporal relation between the extracted arguments. |

Other unresolved development cases include the surviving editorial `PART_OF` about sentences in a section (Ganguli v2, 60596–60597) and the wording-order `PRECEDES` in a grammatical note (Ganguli v3, 73062). In Ganguli v3, 45641–45668, the cross-line “The Understanding produces Consciousness” acceptance still has its exact span. “From Consciousness proceeds Space” and the subsequent “proceeds” clauses remain deferred `DEPENDS_ON` proposals. The run derives no chain from them.

## Tests and frozen benchmarks

The full acceptance command exited 0 with local jsdom 25.0.1 enabled. Pytest reported **2,284 passed, 102 subtests passed, 0 skipped**. Both frozen benchmark commands exited 0. The run used a temporary copy of the local uv cache in offline mode because the workspace sandbox blocks writes to the default cache.

- `tests/test_stage_14.py::test_store_session_is_not_used_without_store` now patches only `field_store.session`. The shared vote-merging helper also validates the plain CLI's input votes.
- `tests/test_stage_16.py::test_gold_covers_varied_cases_without_prior_fixtures_or_demo_text` excludes the Field Atlas regression files from its prior-fixture scan. The grammar and overlap regressions deliberately exercise the same line 9492 quote as frozen gold.

| Frozen fixture | Suite | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Default gold | Extraction | 22 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Default gold | Reasoning | 8 | 0 | 0 | 1.0 | 1.0 | 1.0 |
| Gita example | Extraction | 0 | 0 | 0 | null | null | null |
| Gita example | Reasoning | 1 | 0 | 0 | 1.0 | 1.0 | 1.0 |

The table measures agreement with frozen fixtures. Independent passage annotations, paired ratings, agreed omissions, and held-out scholarly scores are pending. The proposed 90% precision threshold and five independently reviewed chains are also pending, along with a genuine counterevidence or disputed-withdrawal replay. The digital reserve covers five overlap components and 12 passages. Zero-hit passages require annotation too, and this sample provides limited coverage across works and relations.
