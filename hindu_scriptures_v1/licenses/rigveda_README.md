# The Hymns of the Rigveda

**Digital Corpus Edition**

This repository contains a standalone, verified, complete, human- and machine-readable text corpus of the *Rigveda*.

## Corpus Details
* **Translator:** Ralph T. H. Griffith
* **Edition:** Second Edition, 1896

Compiled, curated, structured, verified, and published by Arishinapally Saketh Rayudu.

## Overview
This edition was constructed to provide a high-quality, fully verified text of the Griffith translation, suitable for computational linguistic research, natural language processing (NLP) pipelines, and language modeling (such as training Recurrent Neural Networks), while remaining highly readable for humans.

The corpus was meticulously extracted from the Wikimedia Foundation's Wikisource transcription. The text was programmatically stripped of editorial footnote markers, HTML navigation, and MediaWiki artifacts to preserve only the pure English translation. Punctuation, capitalization, and verse formatting from Griffith's original transcription were preserved to maintain literary integrity.

## Verification
The resulting `rigveda.txt` was programmatically verified against the original edition structure to guarantee completeness and sequential integrity.
The corpus is confirmed to contain all 10 Mandalas, including the Valakhilya hymns.

### Statistics
* **Mandalas:** 10
* **Hymns:** 1,028
* **Verses:** 10,511
* **Words:** ~290,000
* **Characters:** ~1.66 million
* **Encoding:** UTF-8

## Licensing & Provenance
* **Original Translation:** Public Domain (PD-old)
* **Wikisource Transcription:** Creative Commons Attribution-ShareAlike (CC BY-SA 3.0)
* **Curated Corpus Layout & Metadata:** Released under the MIT License by Arishinapally Saketh Rayudu.

Please see `SOURCES.md` and `LICENSE` for complete provenance and licensing details.

## Citation
If you use this digital corpus edition in your computational or academic work, please cite it using the provided `CITATION.cff` file. You can also use the following BibTeX entry:

```bibtex
@misc{rayudu_rigveda_2026,
  title = {The Hymns of the Rigveda: Digital Corpus Edition},
  author = {Rayudu, Arishinapally Saketh},
  year = {2026},
  note = {Compiled and curated digital corpus based on the 1896 Griffith translation}
}
```
