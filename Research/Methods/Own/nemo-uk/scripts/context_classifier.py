"""Lightweight context-only semantic reference (synthetic DEV, CPU).

No inference of verbalization or morphology. KEEP is a selection action,
not a semiotic class. Compare original vs span-masked context and a
shape-only control. Optional real WFST hypothesis availability audit.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from time import perf_counter

from generate_context_dev import generate, validate, ROOT

LABELS = ("CARDINAL", "DIGIT", "TIME", "DURATION/HM", "DURATION/MS", "DATE", "FRACTION", "KEEP")
SHAPE_LABELS = {
    "integer": ("CARDINAL", "DIGIT", "KEEP"),
    "colon": ("TIME", "DURATION/HM", "DURATION/MS", "KEEP"),
    "slash": ("DATE", "FRACTION", "KEEP"),
}


def features(record, mode):
    if mode == "shape":
        return record["shape"]
    a, b = record["start"], record["end"]
    surface = record["surface"] if mode == "original" else record["shape"]
    return record["text"][:a] + " [SPAN] " + surface + " [/SPAN] " + record["text"][b:]


def choose(scores, permitted, margin=0):
    """Restrict scores to supported decisions, KEEP always allowed."""
    ranked = sorted(((score, label) for label, score in scores.items()
                     if label in permitted), key=lambda x: (-x[0], x[1]))
    if not ranked or "KEEP" not in permitted:
        raise ValueError("KEEP must be available")
    if len(ranked) == 1:
        return ranked[0][1], None
    gap = ranked[0][0] - ranked[1][0]
    return (ranked[0][1] if gap > max(margin, 1e-9) else "KEEP"), gap


def summarize(rows):
    normal = [r for r in rows if r["gold"] != "KEEP"]
    selected = [r for r in normal if r["prediction"] != "KEEP"]
    keep = [r for r in rows if r["gold"] == "KEEP"]
    def ratio(n, d):
        return {"numerator": n, "denominator": d, "value": n/d if d else None}
    return {
        "decision_accuracy": ratio(sum(r["gold"] == r["prediction"] for r in rows), len(rows)),
        "normalizable_coverage": ratio(len(selected), len(normal)),
        "selective_accuracy": ratio(sum(r["gold"] == r["prediction"] for r in selected), len(selected)),
        "normalizable_success": ratio(sum(r["gold"] == r["prediction"] for r in normal), len(normal)),
        "preservation": ratio(sum(r["prediction"] == "KEEP" for r in keep), len(keep)),
        "candidate_availability": ratio(sum(r["gold"] in r["permitted"] for r in normal), len(normal)),
        "confusion": [{"gold": a, "predicted": b, "count": n}
                      for (a, b), n in sorted(Counter((r["gold"], r["prediction"]) for r in rows).items())],
    }


def fit(train, mode):
    from sklearn.pipeline import Pipeline, FeatureUnion
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    return Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), sublinear_tf=True)),
        ])),
        ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
    ]).fit([features(r, mode) for r in train], [r["decision"] for r in train])


def actual_hypotheses(records, cache_dir):
    """Audit real exact-boundary candidates; do not generate new readings.

    Scope: semantic availability only, not validated reconstruction.
    """
    from nemo_text_processing.text_normalization.uk.contextual_selection import (
        normalize_contextual, _interpretation,
    )
    result = {}
    for r in records:
        analysis, selection = normalize_contextual(
            r["text"], format_locale=r["format_locale"], cache_dir=cache_dir)
        primary = next(p for p in analysis.paths if p.primary)
        key = (r["start"], r["end"])
        exact = any((s.start, s.end) == key for s in primary.spans)
        permitted = {"KEEP"}
        for alt in analysis.alternatives:
            if not exact or (alt.span.start, alt.span.end) != key or not alt.candidates:
                continue
            kind, mode = _interpretation(alt)
            label = f"{kind}/{mode}" if kind == "DURATION" and mode else kind
            if label in SHAPE_LABELS[r["shape"]]:
                permitted.add(label)
        d = next((d for d in selection.decisions if (d.span.start, d.span.end) == key), None)
        rule = "KEEP"
        if d is not None and d.choice is not None:
            alt = next(a for a in analysis.alternatives if a.alternative_id == d.choice.alternative_id)
            kind, mode = _interpretation(alt)
            rule = f"{kind}/{mode}" if kind == "DURATION" and mode else kind
        result[r["id"]] = (tuple(sorted(permitted)), rule, exact)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, help="Generated contextual fixture (default: generate in memory)")
    p.add_argument("--output", type=Path, default=ROOT / "outputs/context-classifier.json")
    p.add_argument("--audit-wfst", action="store_true")
    p.add_argument("--cache-dir")
    a = p.parse_args()
    import sklearn
    rows = validate([json.loads(line) for line in a.input.read_text(encoding="utf-8").splitlines()
                     if line.strip()]) if a.input else generate()
    canonical = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True)+"\n" for r in rows).encode("utf-8")
    train = [r for r in rows if r["split"] == "train"]
    splits = {name: [r for r in rows if r["split"] == name] for name in ("calibration", "validation")}
    audit = actual_hypotheses(splits["calibration"] + splits["validation"], a.cache_dir) if a.audit_wfst else None
    report = {"scope": "SYNTHETIC_DEV_NOT_INDEPENDENT_TEST", "sklearn": sklearn.__version__,
              "dataset_sha256": hashlib.sha256(canonical).hexdigest(),
              "split_counts": dict(Counter(r["split"] for r in rows)), "modes": {}}
    for mode in ("shape", "original", "masked"):
        start = perf_counter()
        model = fit(train, mode)
        fit_seconds = perf_counter()-start
        result = {"fit_seconds": fit_seconds, "splits": {}}
        for name, group in splits.items():
            start = perf_counter()
            predictions = model.predict_log_proba([features(r, mode) for r in group])
            elapsed = perf_counter()-start
            scores = [dict(zip(model.classes_, map(float, values))) for values in predictions]
            # Fixed log-probability margin grid; report all, do not select
            # a deployment threshold on validation or synthetic data.
            def replay(threshold, real=False):
                result = []
                for r, s in zip(group, scores):
                    permitted = audit[r["id"]][0] if real else SHAPE_LABELS[r["shape"]]
                    prediction, gap = choose(s, permitted, threshold)
                    result.append({"id": r["id"], "family": r["family"], "gold": r["decision"],
                                   "prediction": prediction, "margin": gap, "permitted": permitted})
                return result
            shape_rows = replay(0)
            out = {"prediction_seconds": elapsed, "shape_constrained": summarize(shape_rows),
                   "rows": shape_rows,
                   "score_rows": [{"id": r["id"], "scores": s} for r, s in zip(group, scores)],
                   "margin_sweep": [{"margin": t, "metrics": summarize(replay(t))}
                                    for t in (0, .25, .5, 1, 2)]}
            if audit is not None:
                real_rows = replay(0, True)
                rule_rows = [{**r, "prediction": audit[r["id"]][1]} for r in real_rows]
                out["wfst_constrained"] = summarize(real_rows)
                out["rule_baseline"] = summarize(rule_rows)
                out["wfst_rows"] = real_rows
                out["wfst_margin_sweep"] = [{"margin": t, "metrics": summarize(replay(t, True))}
                                             for t in (0, .25, .5, 1, 2)]
            result["splits"][name] = out
        report["modes"][mode] = result
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for mode, value in report["modes"].items():
        print(mode, value["splits"]["validation"]["shape_constrained"]["decision_accuracy"])
    print(a.output)


if __name__ == "__main__":
    main()
