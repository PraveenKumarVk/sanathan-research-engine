"""Local, versioned bibliography snapshots. No remote lookup or automated truth judgments."""
import json
from .corpus import digest
from .rules import normalize


def load_jsonl(path):
    if path is None:
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Each line must be a JSON object")
    return rows


def import_papers(path):
    rows = load_jsonl(path)
    seen = set()
    for item in rows:
        for field in ("id", "version", "title", "authors", "citation", "abstract", "study_type"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"Literature record requires a nonempty string for {field}")
        if item["id"] in seen:
            raise ValueError("Duplicate paper ID. Select a single version per snapshot.")
        seen.add(item["id"])
        checksum = digest(item["abstract"].encode())
        if item.get("abstract_sha256", checksum) != checksum:
            raise ValueError("Abstract checksum mismatch")
        item["abstract_sha256"] = checksum
    return sorted(rows, key=lambda item: item["id"])


def match_papers(papers, plan):
    terms = sorted({w for term in plan["anchors"] + plan["terms"]
                    for w in normalize(term).split() if len(w) > 3})
    matches = []
    for paper in papers:
        title = set(normalize(paper["title"]).split())
        abstract = set(normalize(paper["abstract"]).split())
        heading = [w for w in terms if w in title]
        body = [w for w in terms if w in abstract]
        if heading or body:
            matches.append(dict(paper=paper, title_matches=heading, abstract_matches=body,
                                score=2 * len(heading) + len(body)))
    matches.sort(key=lambda m: (-m["score"], m["paper"]["id"]))
    return dict(total=len(papers), terms=terms, matched=len(matches), results=matches[:plan["limit"]],
                rule="Each distinct term scores 2 in the title and 1 in the abstract. Ties use paper ID.",
                limitation="Bibliographic leads only. Check methods, population and results separately. "
                           "A vocabulary match cannot confirm an interpretation.")
