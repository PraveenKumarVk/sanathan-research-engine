"""Recheck cited text against the original local transcription, independently of FTS scores."""
import json
from pathlib import Path
from .corpus import digest


class Verifier:
    def __init__(self, corpus, index):
        self.root = Path(corpus).resolve()
        raw = (self.root / "manifest.json").read_bytes()
        if not index or digest(raw) != index["input_sha256"]["manifest.json"]:
            raise ValueError("Source manifest changed or index lacks provenance. Rebuild the index.")
        self.manifest = {r["source_id"]: r for r in json.loads(raw)}
        self.sources = {}

    def check(self, row, quote):
        key = row["source_id"]
        source = self.manifest[key]
        for field in ("translator", "work", "edition", "source_url", "source_file",
                      "quality", "license", "language", "collection"):
            if row[field] != source[field]:
                raise ValueError(f"Attribution mismatch for {row['id']} ({field})")
        if key not in self.sources:
            path = (self.root / source["source_file"]).resolve()
            if not path.is_relative_to(self.root):
                raise ValueError("Source path outside corpus")
            raw = path.read_bytes()
            if digest(raw) != source["source_sha256"]:
                raise ValueError(f"Source changed for {key}")
            self.sources[key] = raw.decode("utf-8").split("\n")
        start, end = row["line_start"], row["line_end"]
        lines = self.sources[key]
        if not 1 <= start <= end <= len(lines):
            raise ValueError("Invalid source range")
        original = "\n".join(lines[start-1:end])
        if (original.strip() != row["text"] or digest(row["text"].encode()) != row["text_sha256"]
                or not quote.strip() or quote not in row["text"]):
            raise ValueError(f"Unverified quotation for {row['id']}")
        first = start + original[:original.index(quote)].count("\n")
        return dict(quote_start=first, quote_end=first + quote.count("\n"),
                    source_sha256=source["source_sha256"], transcription_match=True)

    def check_records(self, records, index):
        """Check references, IDs and context against the fingerprinted input rows."""
        from .corpus import PARTITIONS
        import re
        expected = {}
        for record in records:
            for row in [record["passage"], *record["context"]]:
                key = row["partition"]
                if key not in PARTITIONS:
                    raise ValueError("Unexpected corpus partition")
                expected.setdefault(key, {})[row["id"]] = {
                    k: v for k, v in row.items() if k not in ("partition", "quality_flags")}
        for key, by_id in expected.items():
            raw = (self.root / key).read_bytes()
            if digest(raw) != index["input_sha256"][key]:
                raise ValueError(f"Input partition changed: {key}")
            # Locate the needed rows without parsing tens of thousands of unrelated passages.
            targets = {json.dumps(pid, ensure_ascii=False).encode() for pid in by_id}
            for line in raw.splitlines():
                match = re.search(rb'"id"\s*:\s*("(?:[^"\\]|\\.)*")', line)
                if match and match[1] not in targets and b'\\u' not in match[1]:
                    continue
                item = json.loads(line)
                if item["id"] in by_id and item != by_id.pop(item["id"]):
                    raise ValueError(f"Corpus record mismatch: {item['id']}")
                if not by_id:
                    break
            if by_id:
                raise ValueError(f"Missing corpus rows: {sorted(by_id)}")
