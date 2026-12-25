"""Development diagnostics, kept separate from query planning and ranking."""
import json
from .workflow import study
from .corpus import digest, DEFAULT_CORPUS
from .planner import signals


def audit(database, questions, limit=10, corpus=DEFAULT_CORPUS):
    raw = questions.read_bytes()
    rows = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        run = study(database, case["query"], limit=limit, corpus=corpus)
        analysis = run["analysis"]
        records = run["evidence"]
        by_id = {item["passage"]["id"]: item for item in records}
        expected = case.get("alternative_ids", [])
        alternative = analysis["readings"][1]["leads"]
        checks = [c["id"] in by_id and signals(by_id[c["id"]]["passage"]["text"], c["terms"]) == c["terms"]
                  for c in analysis["claims"]]
        rows.append(dict(question=case["query"], topic=run["plan"]["topic"],
                         passages=len(records), duplicate_ids=len(records) - len(by_id),
                         transcription_matches=sum(r["checks"]["transcription_match"] for r in records),
                         ocr_passages=sum("ocr_needs_scan_verification" in r["passage"]["quality_flags"]
                                          for r in records),
                         wording_claims=len(checks), wording_matches=sum(checks),
                         alternative_ids=expected, missing_alternatives=[p for p in expected if p not in alternative],
                         outcome=analysis["conclusion"]))
    if not rows:
        raise ValueError("An audit needs at least one question")
    totals = {key: sum(r[key] for r in rows) for key in
              ("passages", "duplicate_ids", "transcription_matches", "ocr_passages",
               "wording_claims", "wording_matches")}
    n = sum(len(r["alternative_ids"]) for r in rows)
    hits = n - sum(len(r["missing_alternatives"]) for r in rows)
    return dict(limit_per_search=limit, questions_sha256=digest(raw), index=run["index"],
                engine=run["engine"], totals=totals, alternative_targets=n, alternative_hits=hits,
                scope="Counts are per question, across the main search and reading probes. "
                      "Alternative cues are provisional examples. Interpretation accuracy and "
                      "contradiction recall require independent review.", rows=rows)
