"""M06B-01a: DEV calibration interchange and sentence-level comparison only."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import platform
import subprocess

from dev_metrics import distance
from validate_protection_dev import expected_outputs

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "M06B_DEV_CALIBRATION_NO_CALLER_LOCKS_NOT_TEST"
DATA = {
    "core-context-dev-v02.jsonl": "102791b2d6d5817eb52063b9ffc874d0e8de63653ecad1b555968981abbdbbd9",
    "protection-context-dev-v02.jsonl": "576bdcaf52662c218af2c10dbb61e6311fd98e60184d6aaafb01593169a6885a",
    "core-balanced-dev-v02.jsonl": "78f416c54f7b64e80d56e2a0e02b2dcc4b092ca8837ab220a9366880f8f606a6",
}
METHODS = ("B0", "B1", "B2", "B3", "H1", "N1")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, obj):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_rows(path, rows):
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n")


def partition(rows):
    ids = set()
    inputs, references, excluded = [], [], []
    for row in rows:
        if row["split"] != "calibration":
            continue
        rid = row["id"]
        if rid in ids:
            raise ValueError("Duplicate calibration ID")
        ids.add(rid)
        if set(row["accepted_outputs"]) != expected_outputs(row):
            raise ValueError("Reference reconstruction mismatch")
        locks = row.get("protection_input", [])
        actual_locks = [t for t in row["targets"] if t.get("protection_reason") == "caller_lock"]
        if bool(locks) != bool(actual_locks):
            raise ValueError("Caller lock inventory mismatch")
        if locks:
            excluded.append(rid)
            continue
        inputs.append({"id": rid, "text": row["text"], "format_locale": row.get("format_locale")})
        references.append({"id": rid, "accepted_outputs": sorted(set(row["accepted_outputs"])),
                           "family": row["family"], "review_status": row["review_status"],
                           "classes": sorted({t["semantic_class"] for t in row["targets"]
                                              if t["action"] == "NORMALIZE"})})
    return inputs, references, excluded


def prepare(directory):
    rows = []
    for name, checksum in DATA.items():
        path = ROOT / "data" / name
        if sha(path) != checksum:
            raise ValueError("Pinned DEV data mismatch")
        rows.extend(read_rows(path))
    inputs, references, excluded = partition(rows)
    if (len(inputs), len(excluded)) != (185, 15):
        raise ValueError("Unexpected calibration partition counts")
    directory.mkdir(parents=True, exist_ok=False)
    write_rows(directory / "inputs.jsonl", inputs)
    write_rows(directory / "references.jsonl", references)
    manifest = {"schema": "tn-dev-comparison-1", "scope": SCOPE, "data_hashes": DATA,
                "records": len(inputs), "excluded_caller_lock_ids": excluded,
                "inputs_sha256": sha(directory / "inputs.jsonl"),
                "references_sha256": sha(directory / "references.jsonl"),
                "reference_status": "frozen DEV source; AI-assisted, not independent gold",
                "methods": list(METHODS), "caller_locks": False}
    write(directory / "manifest.json", manifest)
    print(json.dumps({"status": "DEV_COMPARISON_PREPARED", "records": len(inputs),
                      "excluded_caller_lock_records": len(excluded),
                      "by_locale": dict(Counter(r["format_locale"] for r in inputs))}, sort_keys=True))


def checked_inputs(directory):
    m = load(directory / "manifest.json")
    path = directory / "inputs.jsonl"
    if (m.get("schema") != "tn-dev-comparison-1" or m.get("scope") != SCOPE
            or m.get("data_hashes") != DATA or m.get("records") != 185
            or m.get("caller_locks") is not False or sha(path) != m["inputs_sha256"]):
        raise ValueError("Invalid DEV interchange manifest")
    rows = read_rows(path)
    if len(rows) != 185 or len({r["id"] for r in rows}) != 185:
        raise ValueError("Input count or ID mismatch")
    if any(set(r) != {"id", "text", "format_locale"} or not isinstance(r["text"], str)
           or r["format_locale"] not in ("uk-UA", "en-GB", "en-US", None) for r in rows):
        raise ValueError("Unexpected inference metadata")
    return m, rows


def runtime(method, cache, device, head):
    from freeze_core_dev import runtime_identity
    from uk_tn_runtime.runtime import HybridRuntime, RuntimeConfig
    # Validate installed grammar/runtime against the unchanged M05 runtime base.
    identity = runtime_identity(head, device)
    common = {"cache_dir": str(cache), "device": device, "local_files_only": True}
    if method == "B2":
        config = RuntimeConfig(mode="deterministic_routed", **common)
    elif method == "B3":
        config = RuntimeConfig(mode="rules", structural_protection=True, **common)
    elif method == "H1":
        config = RuntimeConfig(mode="hybrid_spacy_pll", semantic_head_path=str(head),
                               morphology_policy="hard", structural_protection=True,
                               integer_evidence=True, morphology_strategy="agreement",
                               temporal_realization=True, compound_composition=True,
                               numeric_context=True, quantity_realization=True,
                               lexical_context=True, **common)
    else:
        raise ValueError("External baseline adapter required")
    return HybridRuntime(config), identity, asdict(config)


def predict(directory, method, cache, device, head):
    m, inputs = checked_inputs(directory)
    path = directory / (method + ".predictions.jsonl")
    meta_path = directory / (method + ".run.json")
    if path.exists() or meta_path.exists():
        raise ValueError("Prediction output already exists")
    engine = None
    identity = {"revision": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                                                    text=True).strip(),
                "python": platform.python_version()}
    config = {"mode": "identity"}
    if method != "B0":
        engine, identity, config = runtime(method, cache, device, head)
    predictions = []
    # Reference file is never opened here; no gold boundaries, classes, or caller locks.
    for row in inputs:
        output = row["text"] if engine is None else engine.normalize(
            row["text"], format_locale=row["format_locale"]).text
        if not isinstance(output, str):
            raise ValueError("Non-string output")
        predictions.append({"id": row["id"], "output": output})
    write_rows(path, predictions)
    write(meta_path, {"schema": "tn-dev-method-run-1", "scope": SCOPE, "method": method,
                      "inputs_sha256": m["inputs_sha256"], "predictions_sha256": sha(path),
                      "records": len(predictions), "identity": identity, "config": config})
    print(json.dumps({"status": "DEV_PREDICTIONS_WRITTEN", "method": method,
                      "records": len(predictions)}, sort_keys=True))


def best_distance(output, accepted, units):
    """Min raw edit distance; ties: larger reference length, then lexical reference."""
    observed = units(output)
    options = []
    for reference in accepted:
        target = units(reference)
        options.append((distance(observed, target), -len(target), reference))
    edits, neg_length, _ = min(options)
    return edits, -neg_length


def ratio(n, d):
    return {"numerator": n, "denominator": d, "value": n / d if d else None}


def score_rows(inputs, references, predictions):
    ids = [r["id"] for r in inputs]
    if [r["id"] for r in references] != ids or [r["id"] for r in predictions] != ids:
        raise ValueError("Prediction/reference identity or ordering mismatch")
    counts = Counter()
    correctness = {}
    for ref, pred in zip(references, predictions, strict=True):
        accepted, output = ref["accepted_outputs"], pred["output"]
        if not accepted or any(not isinstance(x, str) or not x for x in accepted) or not isinstance(output, str):
            raise ValueError("Invalid sentence references/prediction")
        exact = output in accepted
        correctness[ref["id"]] = exact
        counts["exact"] += exact
        w, wn = best_distance(output, accepted, str.split)
        c, cn = best_distance(output, accepted, list)
        counts["word_edits"] += w
        counts["words"] += wn
        counts["char_edits"] += c
        counts["chars"] += cn
    return {"records": len(ids), "exact_sentence": ratio(counts["exact"], len(ids)),
            "wer": ratio(counts["word_edits"], counts["words"]),
            "cer": ratio(counts["char_edits"], counts["chars"]),
            "native_span_metrics": None}, correctness


def score(directory):
    m, inputs = checked_inputs(directory)
    ref_path = directory / "references.jsonl"
    if sha(ref_path) != m["references_sha256"]:
        raise ValueError("Reference digest mismatch")
    references = read_rows(ref_path)
    results, matches, missing, artifacts = {}, {}, [], {}
    for method in METHODS:
        path = directory / (method + ".predictions.jsonl")
        meta_path = directory / (method + ".run.json")
        if not path.exists() and not meta_path.exists():
            missing.append(method)
            continue
        meta = load(meta_path)
        if (meta.get("schema") != "tn-dev-method-run-1" or meta.get("scope") != SCOPE
                or meta.get("method") != method or meta.get("inputs_sha256") != m["inputs_sha256"]
                or meta.get("predictions_sha256") != sha(path) or meta.get("records") != len(inputs)
                or not meta.get("identity") or not meta.get("config")):
            raise ValueError("Invalid method run metadata")
        predictions = read_rows(path)
        if any(set(r) != {"id", "output"} for r in predictions):
            raise ValueError("Unexpected prediction fields")
        results[method], matches[method] = score_rows(inputs, references, predictions)
        artifacts[method] = {"run_sha256": sha(meta_path), "predictions_sha256": sha(path)}
    if not results:
        raise ValueError("No completed predictions")
    paired = {}
    for a in results:
        for b in results:
            if a == b:
                continue
            paired[a + "_to_" + b] = {
                "improvements": sum(not x and matches[b][k] for k, x in matches[a].items()),
                "regressions": sum(x and not matches[b][k] for k, x in matches[a].items())}
    report = {"scope": SCOPE, "input_manifest_sha256": sha(directory / "manifest.json"),
              "results": results, "missing_methods": missing, "artifacts": artifacts,
              "paired_sentence_differences": paired,
              "metric_policy": "Strict exact; WER whitespace tokens; CER Unicode code points; minimum raw edits among whole accepted references, ties longer reference then lexical; corpus micro sums. No punctuation/case folding.",
              "limitations": ["DEV calibration only, not independent TEST.",
                              "No caller locks; 15 lock-containing rows excluded from common track.",
                              "No native span comparisons or timing claims in this experiment."]}
    # Score snapshots are immutable, numbered for incremental method imports.
    index = 1
    while (directory / f"comparison-{index:02d}.json").exists():
        index += 1
    write(directory / f"comparison-{index:02d}.json", report)
    print(json.dumps({"status": "DEV_COMPARISON_SCORED", "results": results,
                      "missing_methods": missing, "paired_sentence_differences": paired}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "outputs/m06b-dev-calibration-v1")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare")
    pred = commands.add_parser("predict")
    pred.add_argument("--method", choices=("B0", "B2", "B3", "H1"), required=True)
    pred.add_argument("--cache-dir", type=Path, default=ROOT / ".cache/strict")
    pred.add_argument("--semantic-head", type=Path, default=ROOT / ".cache/semantic-head-v2.json")
    pred.add_argument("--device", choices=("auto", "cpu", "mps", "cuda"), default="auto")
    commands.add_parser("score")
    a = parser.parse_args()
    directory = a.directory.resolve()
    if not directory.is_relative_to((ROOT / "outputs").resolve()):
        parser.error("DEV experiment output must be under repository outputs/")
    if a.command == "prepare":
        prepare(directory)
    elif a.command == "predict":
        predict(directory, a.method, a.cache_dir, a.device, a.semantic_head)
    else:
        score(directory)


if __name__ == "__main__":
    main()
