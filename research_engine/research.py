"""Deterministic orchestration. Research memory is external to ranking."""
import json
from pathlib import Path
from .analysis import extract, analyze, validate_reviews
from .corpus import DEFAULT_CORPUS, digest
from .graph import add_propositions
from .planner import make_plan
from .proposition_reviews import apply_reviews
from .propositions import extract_propositions
from .retrieval import run_search
from .verify import Verifier
from .literature import match_papers
from . import (origin_answer, origin_intent, origin_probes, origin_reviews, origin_sequence,
               origin_text)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def fingerprint(value):
    return digest(canonical(value))


def investigate(database, question, *, limit=5, work=None, reference=None,
                corpus=DEFAULT_CORPUS, reviews=(), papers=(), exclude=(), targeted=None):
    plan = make_plan(question, work, reference, limit)
    primary = run_search(database, question, work=work, reference=reference, limit=limit,
                         strategy="guided", exclude=exclude, probe=targeted)
    scope = primary.get("guide", {}).get("effective_work", work)
    verifier = Verifier(corpus, primary["index"])
    traces = []
    records = {}

    def add_trace(label, trace):
        if trace["index"] != primary["index"]:
            raise ValueError("Index changed during research. Repeat the run.")
        ids = []
        for hit in trace["results"]:
            pid = hit["passage"]["id"]
            ids.append(pid)
            if pid not in records:
                records[pid] = extract(hit, plan, verifier)
                records[pid]["found_by"] = []
            records[pid]["found_by"].append(label)
        traces.append(dict(label=label, selected=ids,
                           **{k: v for k, v in trace.items() if k not in ("results", "index", "runtime")}))

    add_trace("question", primary)
    for h in plan["hypotheses"]:
        if targeted and h["cues"] == targeted["cues"]:
            continue
        if h["cues"] and plan["anchors"]:
            add_trace(h["id"], run_search(database, question, work=scope, limit=limit, exclude=exclude,
                      probe={"anchors": plan["anchors"], "cues": h["cues"]}))
    origin_plan = None if targeted else origin_intent.plan(question)
    if not targeted and reference is None:
        for number, probe in enumerate(origin_probes.probes(question, origin_plan)[:2], 1):
            add_trace(f"focus{number}", run_search(database, question, work=scope, limit=limit, exclude=exclude,
                                                   probe=probe))
    if origin_plan is not None:
        add_trace("origins", run_search(database, question, work=scope, limit=limit, exclude=exclude,
                                        probe=origin_plan["probe"]))
    evidence = list(records.values())
    verifier.check_records(evidence, primary["index"])
    propositions = [prop for item in evidence
                    for prop in extract_propositions(item["passage"], verifier)]
    reading_reviews, proposition_reviews, origin_entries = [], [], []
    for number, entry in enumerate(reviews, 1):
        if not isinstance(entry, dict):
            raise ValueError(f"Review entry {number} must be an object")
        if "kind" not in entry:
            reading_reviews.append(entry)
        elif entry["kind"] == "proposition":
            proposition_reviews.append(entry)
        elif entry["kind"] == "origin":
            origin_entries.append(entry)
        else:
            raise ValueError(f"Unknown review kind {entry['kind']!r} at entry {number}. "
                             "Use 'proposition', 'origin' or omit kind for a reading review.")
    checked = validate_reviews(reading_reviews, evidence, question, verifier)
    analysis = analyze(plan, evidence, checked)
    analysis["propositions"] = apply_reviews(proposition_reviews, question, propositions)
    add_propositions(analysis["graph"], analysis["propositions"])
    if origin_plan is not None:
        found = [record for item in evidence
                 for record in origin_text.extract(item["passage"], verifier, include_agents=True)]
        analysis["origins"] = origin_answer.select(origin_plan["target"], found)
        selected = analysis["origins"]["records"]
        analysis["origin_sequences"] = origin_sequence.chains(selected)
        analysis["origin_reviews"] = origin_reviews.apply(origin_entries, question, selected)
    elif not targeted:
        origin_reviews.apply(origin_entries, question, [])
    version = {p.name: digest(p.read_bytes()) for p in sorted(Path(__file__).parent.glob("*.py"))}
    return dict(kind="research", version=1, engine=version, runtime=primary["runtime"],
                index=primary["index"], request=dict(question=question, limit=limit, work=work,
                                                    reference=reference),
                plan=plan, searches=traces, evidence=evidence, analysis=analysis,
                review_set=fingerprint(reviews), literature=match_papers(papers, plan),
                library=fingerprint(papers))
