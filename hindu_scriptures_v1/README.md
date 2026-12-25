# Hindu Scriptures — English RAG corpus v1

Prepared 2026-12-20. An English-language starter corpus of major Hindu texts, using published historical translations. This is **not** a complete canon or a scholarly critical edition. It does not include generated translations or modern scientific interpretations. Original Sanskrit quotations and transliterated terms can remain in historical English editions.

## Quick start

- `chunks_text.jsonl`: 28,138 records from digital transcriptions (start here).
- `chunks_ocr.jsonl`: 12,547 records from historical book scans. OCR is not proofread; use as discovery material and verify exact citations against source scans.
- `chunks_noncommercial.jsonl`: 1,938 records from a complete Devi Bhagavata translation with an explicit non-commercial digitization notice. Keep separate and exclude by default in commercial projects.
- `manifest.json`: source IDs, editions, translators, coverage, provenance, checksums and license notes.
- `sources/`: full source transcriptions normalized to UTF-8 and LF newlines. The numbered lines in each record refer to these files, not printed page numbers.
- `licenses/`: upstream Rigveda transcription notices and attribution.
- `stats.json`, `validation.json`: measured coverage and structural checks.
- `schema.json`: record schema; `retrieval_demo.py`: optional lexical-retrieval baseline, standard library only.
- `research_questions.jsonl`: starter retrieval evaluation questions (editorially authored, not a benchmark).

Each JSONL row is a JSON document with text and metadata. IDs are stable for the included transcription version and line boundaries. Use `text` for embedding and the metadata for filtering/citations. Prefix text with the work and reference if useful, but do not overwrite the source text. Parent/sibling retrieval can follow `source_id` and nearby line numbers.

Example:

```python
import json
from pathlib import Path

def records(path):
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)

for row in records("chunks_text.jsonl"):
    embedding_input = f"{row['work']} | {row['reference']}\n{row['text']}"
    # Store embedding_input and all original row metadata in your vector database.
```

Optional BM25-like SQLite FTS5 baseline:
```bash
python retrieval_demo.py build corpus.db
python retrieval_demo.py search corpus.db '"creation" OR "consciousness"' --limit 5
python retrieval_demo.py build corpus_all.db --include-ocr
```

## Coverage

| Collection | Included edition(s) and extent |
|---|---|
| Rigveda | Griffith (1896), 10 mandalas and 1,028 hymn headers; 10,508 parsed numbered verse lines. Source reports 10,511 parsed verses; the 3-line discrepancy and duplicated printed verse numbers are documented in validation. Do not assume an exact complete verse inventory. |
| Samaveda | Griffith English translation, OCR, both parts; not manually checked verse by verse. |
| Yajurveda | Griffith White Yajurveda and Keith Black Yajurveda (Taittiriya) two parts. Other recensions are not included. OCR. |
| Atharvaveda | Griffith two volumes; OCR. |
| Upanishads | Paramananda on Isha/Katha/Kena, with commentary, and Hume (1921), thirteen principal Upanishads, with notes, OCR. The latter is grouped by individual Upanishad, not exact mantra. |
| Mahabharata | Ganguli four PG volumes, all 18 parvas. Key references are edition-level book/section, not critical-edition verse numbers. |
| Ramayana | Griffith six-book verse edition; abridged passages; not full Uttara Kanda. Source appendix/index retained in source file but not indexed as main text. |
| Bhagavad Gita | Edwin Arnold poetic edition, 18 chapters; no verse numbers. Also embedded in Mahabharata; beware duplicated passages across editions. |
| Puranas | Vishnu (six parts); Garuda, Markandeya (OCR); Bhagavata (Subba Rau 1928, first seven skandhas only); Devi Bhagavata (OCR original partial Books IX–XII, plus full noncommercial transcription in separate partition). Other Maha Puranas are absent. |
| Philosophy | Yoga Sutras (Johnston, includes commentary), Brahma Sutras (Thibaut editions with Ramanuja and Shankara commentary; second Shankara part OCR), Samkhya Karika (Davies OCR), Yoga Vasistha (Mitra, four volumes and parts). |
| Brahmana / law | Satapatha Brahmana (Eggeling five parts; OCR), Manusmriti (Bühler OCR with historical commentary). |

## RAG design notes

- Retrieve by canonical reference and by semantic similarity. Use BM25 + vector search, fusion, then reranking. Exact identifiers like Rigveda 10.129.7 should bypass purely semantic search.
- Individual Rigveda verses are intentionally short. Expand to neighboring verses in the same hymn after retrieval, while preserving the original hit.
- Other texts are segmented where edition headings can be reliably parsed and split to approximately 340 words with about 45 words of overlap, at line boundaries. OCR passages use source line locations when canonical numbers are not reliably recoverable. There may be short/long edge chunks.
- Filter out `editorial_or_unclassified` for strict primary text queries. `translation_with_commentary` and `translation_with_notes_and_possible_editorial_text` include secondary material—do not present commentary as scripture itself. OCR scans may include front matter, notes, index or running headers; the quality flag is not an accuracy guarantee.
- Metadata records describe the edition, and no translation is asserted to represent every Hindu school. The same work can appear in multiple editions with conflicting interpretations.
- Cite work, reference, translator and source URL. When `reference_granularity=source_lines`, cite the edition and source-file line range (and confirm printed chapter references before presenting them as authoritative). Never turn an OCR heading into an invented exact verse reference.
- For comparative reasoning return evidence that supports and contradicts a hypothesis. Separate direct teaching, translator/commentator interpretation, inference and speculation. A scriptural statement is evidence of what a text teaches, not empirical proof of a modern scientific hypothesis.

## Rights and attribution

Project Gutenberg identifies its historical translations here as public domain in the US; the original downloaded PG notices are preserved in the source files. Archive scans use historical English translations, with the relevant source item and download URL in the manifest. Rights can vary by country and digitization; review before distributing or monetizing. No contemporary copyrighted translation was deliberately incorporated. The Rigveda transcription is CC BY-SA 3.0; the compiler's formatting and metadata are MIT; see the included notices and upstream sources. This is separate from the public-domain underlying Griffith translation. The full Devi Bhagavata digital transcription carries a noncommercial-use notice, which is preserved (do not index with commercial defaults). The source metadata and corpus organization are not a warranty of copyright status.

## Limitations and expansion

This version prioritizes major works rather than the complete Hindu literary tradition. Important next acquisitions: full Bhagavata skandhas VIII–XII, full unabridged Ramayana with Uttara Kanda, verified clean verse-level Vedas/Upanishads, remaining major Puranas (e.g. Shiva, Brahmanda, Matsya, Agni, Skanda), the other Upanishads (108 list and regional texts), remaining Brahmanas/Aranyakas, Nyaya/Vaisheshika/Mimamsa, Agamas/Tantras, and regional traditions. Source the original translation editions and preserve separate rights metadata. Do not ingest arbitrary scraped translations or label modern paraphrases as primary text.
