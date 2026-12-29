# Field Atlas baseline

Baseline commit `ca5e8c8387d88f35c90400bc694eaeafea8915fca71f0c8b8b8b38c5dc76849c` (`merge T2`), measured from a clean worktree with Python 3.12.1 and SQLite 3.43.1. The counts match the handoff baseline at `da943f9`.

From the repository root, build and run with default digital eligibility and no review or evaluation inputs. The temporary directory and its files are private.

```sh
umask 077
out=$(mktemp -d) || exit 1
python3 -m research_engine build "$out/corpus.db" --corpus hindu_scriptures_v1 &&
  python3 -m research_engine.field_atlas "$out/corpus.db" > "$out/field-atlas.json"
```

## Reserve selection

[The reserve](tests/field_reserve.json) was frozen from passage metadata before any tuning. Its index fingerprint is `cb28dd29dac961470025e5045e355f2e42b85d39aff67d147ea5a85366e7be5b`. This is the SHA-256 of `json.dumps(graph["index"], sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")`. The metadata includes `sqlite_version`, so reproduce the saved fingerprint with SQLite 3.43.1.

Reproduce the selection from the baseline commit and private JSON as follows.

1. Collect inclusive development ranges from every `\b([a-z][a-z0-9_]*):(\d+)-(\d+)\b` match in the tracked files returned by `git ls-files -- README.md PROJECT_CONTEXT.md tests examples`. This covers the test and benchmark fixtures, demo fragments, and checked-in study and evaluation snapshots. Omit the generated reserve itself. Add the six named ranges below and deduplicate the resulting 307 ranges.
2. For every nonempty `expected_reference_prefix` in `tests/anchors.jsonl`, mark passages whose work equals `expected_work` and whose reference starts with that prefix after case folding. Also mark exact references Rigveda `2.38.3` from the handoff and Mahabharata `Book 3, Section 313` from the README. This covers cited references where the examples identify a verse, section, or reference prefix.
3. Use `set(research_engine.groups.components(graph["passages"]).values())` to enumerate complete components of eligible passages. Exclude a component if any member is marked by reference or intersects a development range in the same source. A passage intersects when its start is at or before the range's end and its end is at or after the range's start.
4. Bucket the remaining components by passage `work`. For each work, select the component with the lexicographically smallest `(sha256("\n".join(sorted_ids).encode("utf-8")).hexdigest(), tuple(sorted_ids))`. There is no trailing newline in the hashed input. Sort the IDs within each selected group and sort the outer list lexicographically.

The six named development ranges are Ganguli volume 4 line 9492, volume 2 lines 36756 and 37632 individually, volume 3 lines 45641–45668 inclusive, and Rigveda lines 3058 and 13155 individually. All use the bundled Ganguli and Griffith/Rayudu source IDs. Synthetic fixture ranges and ranges from the opt-in partitions intersect no eligible passages.

| Work | Eligible passages | Excluded components | Candidate components | Reserved passages |
| --- | ---: | ---: | ---: | ---: |
| Bhagavad Gita | 73 | 8 | 10 | 4 |
| Mahabharata | 9,596 | 8 | 2,099 | 2 |
| Rigveda | 10,492 | 90 | 10,402 | 1 |
| Valmiki Ramayana | 1,318 | 0 | 499 | 3 |
| Vishnu Purana | 554 | 3 | 129 | 2 |
| **Total** | **22,033** | **109** | **13,139** | **12** |

Five components and 12 passage IDs were reserved. Selection used only IDs, provenance, references, and line bounds. Two baseline records fell inside the reserve, both deferred. The sample has no reviewer ratings.

The default run had zero eligible passages for Brahma Sutras (1,673 digital rows), Upanishads (55), Yoga Sutras (203), and Yoga Vasistha (4,158). Their digital rows carry mixed or secondary content flags. The manifest also lists OCR-only works outside this run: Atharvaveda, Bhagavata Purana, Devi Bhagavata Purana, Garuda Purana, Manusmriti, Markandeya Purana, Samaveda, Samkhya Karika, Satapatha Brahmana, and the Krishna and Shukla Yajurveda. The noncommercial Devi Bhagavata Purana edition is in its own opt-in partition.

## Coverage and decisions

The digital run scanned 28,138 passages, skipped 6,105, and retained 22,033 eligible passages, of which 1,805 matched. The skipped passages comprise 6,089 mixed or secondary rows and 16 Rigveda rows across 14 repeated verse references.

| Source | Eligible passages | Matched passages | Passages with an acceptance |
| --- | ---: | ---: | ---: |
| `bhagavad_gita_arnold` | 73 | 10 | 0 |
| `mahabharata_ganguli_v1` | 2,408 | 289 | 1 |
| `mahabharata_ganguli_v2` | 2,518 | 413 | 5 |
| `mahabharata_ganguli_v3` | 3,020 | 515 | 8 |
| `mahabharata_ganguli_v4` | 1,650 | 301 | 2 |
| `ramayana_griffith` | 1,318 | 90 | 0 |
| `rigveda_griffith_rayudu` | 10,492 | 95 | 1 |
| `vishnu_purana_dutt` | 554 | 92 | 1 |
| **Total** | **22,033** | **1,805** | **18** |

The 2,163 records comprise 2,145 deferred, 18 accepted, and zero rejected. The acceptances comprise eight `PRECEDES`, six `CAUSES`, three `PART_OF`, and one `DEPENDS_ON`. There were zero votes, reviewed passages, confirmed passages, edges, proofs, and hypotheses. The confirmed fraction is 0 for each eligible source and overall. Confirmed relation counts are empty, and evaluation is null.

The handoff's approximate uniqueness key `(source_id, checks.quote_start, checks.quote_end, quote)` gives 14 distinct accepted occurrences. The four pairs with the same approximate key also share exact source coordinates in the table below. Both chunk-local IDs are retained for each pair.

## Accepted records outside the reserve

The passage ID identifies the source and inclusive passage lines. Passage spans are zero-based, half-open character offsets. Source spans are half-open `line:column` coordinates with one-based lines and zero-based Unicode character columns in the original transcription.

| Record ID | Passage ID | Reference | Passage span | Source span | Relation |
| --- | --- | --- | --- | --- | --- |
| `b62d1da8796c1de64b5fd7bca1025e7a7c5aade8772d6b3511c5ca2febd6f01e` | `mahabharata_ganguli_v1:58473-58510` | Book 3, Section 313 | [1493, 1529) | 58500:6–58500:42 | `CAUSES` |
| `dd019eef1df3a7cd5427aceaa3425bdbc8ed357f0b82750469b2745d0b13a55d` | `mahabharata_ganguli_v2:36708-36758` | Book 6, Section 124 | [1925, 1975) | 36755:61–36756:38 | `PART_OF` |
| `a373c8e7428300d0abd37e39471b2c2146051a4ef2bc377b00ed1be14a021e5f` | `mahabharata_ganguli_v2:36752-36800` | Book 6, Section 124 | [192, 242) | 36755:61–36756:38 | `PART_OF` |
| `dc15d0577543f8e9d77533df967b10538058d35bb01c7dfd495913cb88a992f7` | `mahabharata_ganguli_v2:37624-37667` | Book 6, Section 124 | [429, 452) | 37632:27–37632:50 | `PRECEDES` |
| `be6548b07681bd8ca7c479696bbfa98308fe5e8654211cd9759ed192ddf6740b` | `mahabharata_ganguli_v2:53669-53697` | Book 7, Section 151 | [581, 605) | 53677:29–53677:53 | `DEPENDS_ON` |
| `b2cd399838efb49330130311c74a8a249fd73084d8d46900a3f21c1c5491c8af` | `mahabharata_ganguli_v2:60567-60610` | Book 7, Section 203 | [1398, 1453) | 60596:46–60597:29 | `PART_OF` |
| `500dc17e46e238f551b9a5b2bdbc4fb66bdcc333233c3881d04709a83479f742` | `mahabharata_ganguli_v3:35499-35525` | Book 12, Section 111 | [495, 537) | 35505:68–35506:36 | `CAUSES` |
| `773337d9cc8995e7915bd1808d116d03dadb263720395eb8fb7ffcbbde28277c` | `mahabharata_ganguli_v3:45641-45668` | Book 12, Section 210 | [480, 521) | 45647:55–45648:23 | `CAUSES` |
| `9e34b4b54376785213ddba4973bc62de72ddaf1686ba83bfae76cb9874c0e870` | `mahabharata_ganguli_v3:54702-54729` | Book 12, Section 285 | [281, 346) | 54705:67–54706:61 | `CAUSES` |
| `fbec016cf2c77c2f7a151ea136a5e67507f9ebdcdd495712d9566a8bcd5b7744` | `mahabharata_ganguli_v3:56060-56088` | Book 12, Section 298 | [1940, 1982) | 56087:49–56088:19 | `PRECEDES` |
| `63e040fd9acd8a6a17560116723d62df3eb2c91103c1641fbf6fd8cac1ab0042` | `mahabharata_ganguli_v3:56085-56111` | Book 12, Section 298 | [193, 235) | 56087:49–56088:19 | `PRECEDES` |
| `2aa660a6315f24c8a1836ea2729bbb3fe69f2fcc37a7058bd0c41e9a169ebb44` | `mahabharata_ganguli_v3:70116-70152` | Book 12, Section 365 | [1720, 1751) | 70147:14–70147:45 | `PRECEDES` |
| `00e3a3cfca45fca17a90cbeb391c2967eed949f6ae6bc55ce1598bf8c02bd672` | `mahabharata_ganguli_v3:70147-70183` | Book 12, Section 365 | [14, 45) | 70147:14–70147:45 | `PRECEDES` |
| `0f916ac850af528ccc7b4f53f697989d3a4f73c105a2e98b5e152eef310577e0` | `mahabharata_ganguli_v3:73035-73075` | Book 12, Section 365 | [1394, 1436) | 73062:6–73062:48 | `PRECEDES` |
| `c2284d519f659baefb0480683e0fae6cf3645eaf476ada04b15b26f2d3be3e48` | `mahabharata_ganguli_v4:9468-9493` | Book 13, Section 58 | [1719, 1762) | 9492:28–9492:71 | `CAUSES` |
| `013d4affee2f5077967351474c2c9a901786e8b43569cf11a07b9e6b0067a31b` | `mahabharata_ganguli_v4:9490-9516` | Book 13, Section 58 | [174, 217) | 9492:28–9492:71 | `CAUSES` |
| `d860e4efe44b99638cd8a81b3557ab675143ddeff8d4f28b2119a57d76cadeeb` | `rigveda_griffith_rayudu:3058-3058` | 2.38.3 | [165, 207) | 3058:165–3058:207 | `PRECEDES` |
| `d3caeb7ba72834ff9880382feadead4499411f9eac8e478d5eae3019cc9975f1` | `vishnu_purana_dutt:7870-7900` | Part 4, Section 4 | [817, 899) | 7884:29–7885:39 | `PRECEDES` |
