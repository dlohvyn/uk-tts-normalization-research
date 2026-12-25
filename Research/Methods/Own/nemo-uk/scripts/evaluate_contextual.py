"""Development-only span/class/candidate/selection metrics. No TEST tuning."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter

from nemo_text_processing.text_normalization.uk.contextual_selection import (
    normalize_contextual, _interpretation, plan_fallback,
)
from run_tests import ROOT, revision


def evaluate_record(record, analysis, selection):
    if record["text"] != analysis.text:
        raise ValueError("Mismatched evaluation input")
    primary = next(p for p in analysis.paths if p.primary)
    rows = []
    decisions = {(d.span.start, d.span.end): d for d in selection.decisions}
    alts_by_id = {a.alternative_id: a for a in analysis.alternatives}
    for target in record["targets"]:
        start, end = target["start"], target["end"]
        if not 0 <= start < end <= len(analysis.text) or analysis.text[start:end] != target["surface"]:
            raise ValueError("Invalid evaluation target")
        accepted = {(x["class"], x.get("interpretation"), x["text"]) for x in target.get("accepted", [])}
        if not accepted and not target.get("preserve", False):
            raise ValueError("Target must have accepted readings or preserve=true")
        if accepted and target.get("preserve", False):
            raise ValueError("Preserve targets cannot specify accepted readings")
        alts = [a for a in analysis.alternatives if (a.span.start, a.span.end) == (start, end)]
        available = {(*_interpretation(a), c.text) for a in alts for c in a.candidates}
        decision = decisions.get((start, end))
        selected = None
        if decision and decision.choice is not None:
            a = alts_by_id[decision.choice.alternative_id]
            selected = (*_interpretation(a), a.candidates[decision.choice.candidate_index].text)
        # Detect any selected edit intersecting a preserve target, including
        # partial or larger edits that do not match the gold boundary.
        edited = any(d.choice is not None and d.span.start < end and start < d.span.end
                     for d in selection.decisions)
        rows.append({"start": start, "end": end, "surface": target["surface"],
                     "preserve": target.get("preserve", False),
                     "primary_boundary": any((s.start, s.end) == (start, end) for s in primary.spans),
                     "hypothesis_boundary": bool(alts),
                     "class_mode_available": bool({x[:2] for x in accepted} & {x[:2] for x in available}),
                     "accepted_candidate_available": bool(accepted & available),
                     "selected": selected, "correct": selected in accepted,
                     "preserved": not edited, "status": decision.status if decision else "no_exact_decision"})
    return {"id": record["id"], "targets": rows, "output": selection.text,
            "exact_sentence": selection.text in record["accepted_outputs"] if "accepted_outputs" in record else None,
            "fallback_requests": len(plan_fallback(analysis, selection).requests)}


def summarize(records):
    rows = [r for record in records for r in record["targets"]]
    normal = [r for r in rows if not r["preserve"]]
    keep = [r for r in rows if r["preserve"]]
    selected = [r for r in normal if r["selected"] is not None]
    reachable = [r for r in normal if r["accepted_candidate_available"]]
    sentence = [r for r in records if r["exact_sentence"] is not None]

    def ratio(n, d):
        return {"numerator": n, "denominator": d, "value": n/d if d else None}

    return {
        "primary_boundary_recall": ratio(sum(r["primary_boundary"] for r in normal), len(normal)),
        "hypothesis_boundary_recall": ratio(sum(r["hypothesis_boundary"] for r in normal), len(normal)),
        "class_mode_recall": ratio(sum(r["class_mode_available"] for r in normal), len(normal)),
        "candidate_recall": ratio(len(reachable), len(normal)),
        "selection_coverage": ratio(len(selected), len(normal)),
        "selective_accuracy": ratio(sum(r["correct"] for r in selected), len(selected)),
        "conditional_selection_success": ratio(sum(r["correct"] for r in reachable), len(reachable)),
        "end_to_end_span_success": ratio(sum(r["correct"] for r in normal), len(normal)),
        "preserve_success": ratio(sum(r["preserved"] for r in keep), len(keep)),
        "exact_sentence_success": ratio(sum(r["exact_sentence"] for r in sentence), len(sentence)),
        "fallback_requests": sum(r["fallback_requests"] for r in records),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT / "data" / "arch04-dev.jsonl")
    p.add_argument("--output", type=Path, default=ROOT / "outputs" / "arch04-evaluation.json")
    p.add_argument("--cache-dir")
    a = p.parse_args()
    records = [json.loads(line) for line in a.input.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not records or len({r["id"] for r in records}) != len(records):
        p.error("Nonempty records with unique IDs required")
    start = perf_counter()
    results = []
    for record in records:
        analysis, selection = normalize_contextual(record["text"],
            format_locale=record.get("format_locale"), cache_dir=a.cache_dir)
        results.append(evaluate_record(record, analysis, selection))
    report = {"scope": "DEVELOPMENT_ONLY", "revision": revision(ROOT),
              "input": str(a.input), "seconds_including_preparation": perf_counter()-start,
              "metrics": summarize(results), "records": results}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report["metrics"], ensure_ascii=False, indent=2))
    print(f"Report: {a.output}")


if __name__ == "__main__":
    main()
