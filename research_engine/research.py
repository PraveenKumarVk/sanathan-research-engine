"""Deterministic orchestration. Research memory is external to ranking."""
import json
from pathlib import Path
from .analysis import extract, analyze, validate_reviews
from .corpus import DEFAULT_CORPUS, digest
from .planner import make_plan
from .retrieval import run_search
from .verify import Verifier
from .literature import match_papers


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
    evidence = list(records.values())
    verifier.check_records(evidence, primary["index"])
    checked = validate_reviews(reviews, evidence, question, verifier)
    analysis = analyze(plan, evidence, checked)
    version = {p.name: digest(p.read_bytes()) for p in sorted(Path(__file__).parent.glob("*.py"))}
    return dict(kind="research", version=1, engine=version, runtime=primary["runtime"],
                index=primary["index"], request=dict(question=question, limit=limit, work=work,
                                                    reference=reference),
                plan=plan, searches=traces, evidence=evidence, analysis=analysis,
                review_set=fingerprint(reviews), literature=match_papers(papers, plan),
                library=fingerprint(papers))
