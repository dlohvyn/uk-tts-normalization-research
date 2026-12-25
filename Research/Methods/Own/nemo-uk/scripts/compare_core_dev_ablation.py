"""M06C-01: predeclared cumulative ablation on common CAL no-lock inputs."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path

from compare_core_dev import ROOT, SCOPE, checked_inputs, load, read_rows, sha, write, write_rows, score_rows

LADDER = ("rules", "hybrid_none", "hybrid_hard", "hybrid_hard_evidence",
          "hybrid_hard_agreement", "hybrid_hard_temporal", "hybrid_hard_composition",
          "hybrid_hard_numeric", "hybrid_hard_real", "hybrid_hard_lex")
ENDPOINTS = {"rules": "B3", "hybrid_hard_lex": "H1"}
MIDDLE = LADDER[1:-1]


def options(name):
    """Same cumulative presets as M05 evaluator; no search over parameters."""
    i = LADDER.index(name)
    return {"mode": "rules" if i == 0 else "hybrid_pll" if i == 1 else "hybrid_spacy_pll",
            "morphology_policy": None if i == 0 else "none" if i == 1 else "hard",
            "structural_protection": True, "integer_evidence": i >= 3,
            "morphology_strategy": "agreement" if i >= 4 else "dependency",
            "temporal_realization": i >= 5, "compound_composition": i >= 6,
            "numeric_context": i >= 7, "quantity_realization": i >= 8,
            "lexical_context": i >= 9}


def stem(name):
    return ENDPOINTS.get(name, "ablation-" + name)


def identity_key(identity):
    # Documentation-only commits can differ, but all actual runtime/environment
    # fields must match, including grammar, semantic head, device and packages.
    return {k: v for k, v in identity.items() if k != "revision"}


def run_artifact(directory, name, manifest, inputs):
    prefix = stem(name)
    path = directory / (prefix + ".predictions.jsonl")
    meta = load(directory / (prefix + ".run.json"))
    method = ENDPOINTS.get(name, name)
    if (meta.get("schema") != "tn-dev-method-run-1" or meta.get("scope") != SCOPE
            or meta.get("method") != method or meta.get("inputs_sha256") != manifest["inputs_sha256"]
            or meta.get("predictions_sha256") != sha(path) or meta.get("records") != len(inputs)
            or any(meta.get("config", {}).get(k) != v for k, v in options(name).items())):
        raise ValueError("Ablation metadata/config mismatch: " + name)
    predictions = read_rows(path)
    if [r["id"] for r in predictions] != [r["id"] for r in inputs]:
        raise ValueError("Ablation ID/order mismatch")
    if any(set(r) != {"id", "output"} or not isinstance(r["output"], str) for r in predictions):
        raise ValueError("Unexpected prediction shape")
    if not meta.get("identity"):
        raise ValueError("Missing runtime identity")
    return meta, predictions


def predict(directory, cache, device, head, selected):
    from freeze_core_dev import runtime_identity
    from uk_tn_runtime.runtime import HybridRuntime, RuntimeConfig
    manifest, inputs = checked_inputs(directory)
    identity = runtime_identity(head, device)
    for name in ENDPOINTS:
        meta, _ = run_artifact(directory, name, manifest, inputs)
        if identity_key(meta["identity"]) != identity_key(identity):
            raise ValueError("Existing endpoint runtime identity differs: " + name)
        if meta["config"].get("cache_dir") != str(cache):
            raise ValueError("Use same cache-dir argument as existing endpoints")
    for name in selected:
        prefix = stem(name)
        path = directory / (prefix + ".predictions.jsonl")
        run = directory / (prefix + ".run.json")
        if path.exists() or run.exists():
            if not path.exists() or not run.exists():
                raise ValueError("Incomplete prior ablation artifact")
            meta, _ = run_artifact(directory, name, manifest, inputs)
            if identity_key(meta["identity"]) != identity_key(identity):
                raise ValueError("Prior ablation runtime identity differs")
            print(json.dumps({"status": "ABLATION_ALREADY_COMPLETE", "strategy": name}), flush=True)
            continue
        config = RuntimeConfig(**options(name), cache_dir=str(cache), device=device,
                               local_files_only=True, semantic_head_path=str(head))
        engine = HybridRuntime(config)
        predictions = [{"id": row["id"], "output": engine.normalize(
            row["text"], format_locale=row["format_locale"]).text} for row in inputs]
        if any(not isinstance(r["output"], str) for r in predictions):
            raise ValueError("Non-string ablation output")
        write_rows(path, predictions)
        write(run, {"schema": "tn-dev-method-run-1", "scope": SCOPE, "method": name,
                    "inputs_sha256": manifest["inputs_sha256"], "predictions_sha256": sha(path),
                    "records": len(predictions), "identity": identity, "config": asdict(config)})
        del engine
        print(json.dumps({"status": "DEV_ABLATION_PREDICTIONS_WRITTEN", "strategy": name,
                          "records": len(predictions)}, sort_keys=True), flush=True)


def score(directory):
    manifest, inputs = checked_inputs(directory)
    ref_path = directory / "references.jsonl"
    if sha(ref_path) != manifest["references_sha256"]:
        raise ValueError("Reference digest mismatch")
    refs = read_rows(ref_path)
    results, matches, missing = {}, {}, []
    identity = None
    for name in LADDER:
        prefix = stem(name)
        if not (directory / (prefix + ".run.json")).exists() and not (directory / (prefix + ".predictions.jsonl")).exists():
            missing.append(name)
            continue
        meta, predictions = run_artifact(directory, name, manifest, inputs)
        key = identity_key(meta["identity"])
        if identity is not None and identity != key:
            raise ValueError("Runtime identity mismatch between ablation stages")
        identity = key
        results[name], matches[name] = score_rows(inputs, refs, predictions)
    paired = {}
    for a, b in zip(LADDER, LADDER[1:]):
        if a in matches and b in matches:
            paired[a + "_to_" + b] = {
                "improvements": sum(not x and matches[b][k] for k, x in matches[a].items()),
                "regressions": sum(x and not matches[b][k] for k, x in matches[a].items())}
    report = {"status": "DEV_ABLATION_SCORED", "scope": SCOPE, "ladder": LADDER,
              "input_manifest_sha256": sha(directory / "manifest.json"),
              "results": results, "missing_strategies": missing, "paired_adjacent": paired,
              "limitations": ["Cumulative order-dependent ablation, not independent causal effects.",
                              "Calibration data informed development; not independent TEST.",
                              "No latency or native span metrics in this experiment."]}
    i = 1
    while (directory / f"ablation-comparison-{i:02d}.json").exists():
        i += 1
    write(directory / f"ablation-comparison-{i:02d}.json", report)
    print(json.dumps(report, sort_keys=True))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory", type=Path, default=ROOT / "outputs/m06b-dev-calibration-v1")
    sub = p.add_subparsers(dest="command", required=True)
    run = sub.add_parser("predict")
    run.add_argument("--strategy", action="append", choices=MIDDLE)
    run.add_argument("--cache-dir", type=Path, default=ROOT / ".cache/strict")
    run.add_argument("--semantic-head", type=Path, default=ROOT / ".cache/semantic-head-v2.json")
    run.add_argument("--device", choices=("auto", "cpu", "mps", "cuda"), default="auto")
    sub.add_parser("score")
    a = p.parse_args()
    directory = a.directory.resolve()
    if not directory.is_relative_to((ROOT / "outputs").resolve()):
        p.error("DEV experiment output must be under repository outputs/")
    if a.command == "predict":
        predict(directory, a.cache_dir, a.device, a.semantic_head, a.strategy or MIDDLE)
    else:
        score(directory)


if __name__ == "__main__":
    main()
