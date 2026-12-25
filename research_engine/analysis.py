"""Extractive comparison and critique. Only explicit reviews can assign a stance."""
import re
from .planner import signals
from .rules import normalize
from .graph import build_graph, connections


def excerpt(text, terms, cues):
    """Prefer a complete sentence containing both a topic and a cue. Keep source whitespace."""
    candidates = [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[^\d])|\n\s*\n', text)
                  if s.strip()]
    def score(s):
        words = signals(s, terms)
        matches = signals(s, cues)
        return (bool(words) and bool(matches), len(words), len(matches))
    best = max(candidates, key=score)
    if len(best) <= 540:
        return best
    position = next((best.lower().find(t) for t in terms + cues if t in best.lower()), 0)
    start = max(0, position - 160)
    return best[start:start + 540].strip()


def extract(hit, plan, verifier):
    row = hit["passage"]
    probes = {h["id"]: h["cues"] for h in plan["hypotheses"]}
    cues = [cue for words in probes.values() for cue in words]
    quote = excerpt(row["text"], plan["anchors"] + plan["terms"], cues)
    checks = verifier.check(row, quote)
    return dict(**hit, quote=quote, checks=checks,
                signals={key: signals(row["text"], words) for key, words in probes.items()},
                anchors=signals(row["text"], plan["anchors"]),
                terms=signals(row["text"], plan["terms"]))


def validate_reviews(reviews, records, question, verifier):
    by_id = {item["passage"]["id"]: item["passage"] for item in records}
    accepted = []
    for entry in reviews:
        if entry["question"] != question:
            continue
        required = ("passage_id", "reading", "relation", "quote", "reviewer", "note", "version", "reading_text")
        if any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in required):
            raise ValueError("Incomplete review record")
        if "school" in entry and not isinstance(entry["school"], str):
            raise ValueError("School must be a name")
        if entry["relation"] not in ("SUPPORTS", "CONTRADICTS", "INTERPRETS", "DISPUTES"):
            raise ValueError("Unknown review relation")
        if type(entry["confidence"]) not in (float, int) or not 0 <= entry["confidence"] <= 1:
            raise ValueError("Review confidence must be between 0 and 1")
        if entry["passage_id"] not in by_id:
            raise ValueError("Reviewed passage missing from this run. Check the search settings.")
        row = by_id[entry["passage_id"]]
        accepted.append(dict(entry, checks=verifier.check(row, entry["quote"])))
    return accepted


def compare(records, readings):
    """Report directly checkable contrasts. Keep statements about wording separate from reviews."""
    findings = []
    for h in readings:
        grouped = {}
        for rec in records:
            p = rec["passage"]
            if p["id"] not in h["leads"]:
                continue
            for cue in rec["signals"][h["id"]]:
                grouped.setdefault(cue, {}).setdefault(p["work"], p["id"])
        for cue, books in grouped.items():
            if len(books) > 1:
                findings.append(dict(kind="Shared cue", ids=list(books.values()),
                                     text=f'“{cue}” occurs with topic terms in ' + ", ".join(books) + "."))
                break
        stances = h["reviewed"]
        opposing = stances["CONTRADICTS"] + stances["DISPUTES"]
        if stances["SUPPORTS"] and opposing:
            findings.append(dict(kind="Contested reading", text=h["reading"],
                                 ids=list(dict.fromkeys(stances["SUPPORTS"] + opposing))))
    for rec in records:
        if not rec["anchors"]:
            continue
        quote = rec["quote"]
        plain = normalize(quote)
        flags = signals(quote, ["perhaps", "some people say", "who knows", "whether", "however"])
        if flags or "?" in quote:
            description = ("The excerpt uses " + ", ".join(f'“{w}”' for w in flags) + "."
                           if flags else "The excerpt contains a question.")
            if "whether" in flags and " or " in plain:
                description += " It presents alternatives."
            findings.append(dict(kind="Qualification", text=description, ids=[rec["passage"]["id"]]))
    return findings


def analyze(plan, records, reviews):
    readings = []
    for h in plan["hypotheses"]:
        matched = [r["passage"]["id"] for r in records if r["anchors"] and
                   (r["signals"][h["id"]] if h["cues"] else r["passage"]["content_type"] == "translation")]
        stances = {kind: list(dict.fromkeys(rev["passage_id"] for rev in reviews
                   if rev["reading"] == h["id"] and rev["relation"] == kind))
                   for kind in ("SUPPORTS", "CONTRADICTS", "INTERPRETS", "DISPUTES")}
        readings.append(dict(**h, leads=matched, reviewed=stances))
    for entry in reviews:
        if not any(entry["reading"] == h["id"] and entry["reading_text"] == h["reading"]
                   for h in readings):
            raise ValueError("The review refers to a different hypothesis")
    graph = build_graph(plan, records, reviews)
    links = connections(graph)
    issues = []
    seen = {}
    for r in records:
        p = r["passage"]
        for prev in seen.get(p["source_id"], []):
            if max(prev["line_start"], p["line_start"]) <= min(prev["line_end"], p["line_end"]):
                issues.append(dict(reason="Overlapping source lines", ids=[prev["id"], p["id"]]))
        seen.setdefault(p["source_id"], []).append(p)
    for flag, label in [("ocr_needs_scan_verification", "Compare OCR with a printed scan"),
                        ("mixed_or_secondary_content", "Separate the translation from commentary or notes"),
                        ("duplicate_reference", "Repeated printed number. Check the line range")]:
        ids = [r["passage"]["id"] for r in records if flag in r["passage"]["quality_flags"]]
        if ids:
            issues.append(dict(reason=label, ids=ids))
    both = [pid for pid in readings[0]["leads"] if pid in readings[1]["leads"]]
    if both:
        issues.append(dict(reason="Cues for both readings occur together. Check the speaker and context", ids=both))
    if not links:
        issues.append(dict(reason="No shared mapped concept across works in this selection", ids=[]))
    if not any(h["reviewed"]["CONTRADICTS"] or h["reviewed"]["DISPUTES"] for h in readings):
        issues.append(dict(reason="No reviewed counterevidence. Absence here cannot establish agreement", ids=[]))
    claims = []
    for h in readings:
        for pid in h["leads"][:2]:
            rec = next(r for r in records if r["passage"]["id"] == pid)
            terms = rec["anchors"] + rec["signals"][h["id"]]
            claims.append(dict(reading=h["id"], id=pid, terms=terms,
                               statement="Wording found in the same passage — " + ", ".join(terms)))
    outcome = ("Insufficient evidence to decide between readings." if not reviews
               else "Review judgments are attributed below. Conflicting judgments remain separate.")
    if plan["topic"] == "evolution":
        outcome = "A scriptural passage cannot establish a biological endpoint for humanity."
    if not records:
        outcome = "No matches in this selection. The question remains open."
    return dict(readings=readings, graph=graph, shared=links, issues=issues, claims=claims,
                findings=compare(records, readings),
                conclusion=outcome, reviews=reviews,
                checks=dict(verified_quotes=len(records), reviewed_judgments=len(reviews),
                            unique_passages=len(records), sources=len(seen)))
