"""TEST-04B3a: pinned generator examples, engineering fixtures and probes."""
import argparse
import ast
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import random
import runpy
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / "scripts/reconcile-historical-test-exposure.py"))
H = R["H"]
sha, private_open = R["sha"], R["private_open"]
NEURAL_REV = "b0f289d3c71468f3a3e72b370619fdc93b790d32"
DISS_REV = "5c440b896050c1d8c5ff24cdd0d162d2636644dd"
GEN_PATH = "datasets/TN_RESEARCH_BASELINE_v1.0/releases/TN-Dataset-Generator-v1.0.0.zip"
GEN_SHA = "549411e8cf5f6b055ad121a1c62b01221bfa6ce823309a8290fca8442bd45c3a"
PREFIX = "dataset-generation/"
VIEWS = {"examples/combined/data.jsonl": 10000,
         "examples/context/data.jsonl": 1000,
         "examples/dev/data.jsonl": 1000,
         "examples/diversified/data.jsonl": 10000,
         "examples/duration/data.jsonl": 1000,
         "examples/gen20-1/data.jsonl": 68,
         "examples/gen22-combined/data.jsonl": 10000,
         "examples/gen22-gaps/data.jsonl": 68,
         "examples/lexical/data.jsonl": 1000,
         "examples/numeric/data.jsonl": 3000,
         "examples/quantities/data.jsonl": 2000,
         "examples/temporal/data.jsonl": 2000,
         "reference/core.jsonl": 1000, "reference/pilot.jsonl": 75}
FIXTURE_SHA = "30f4ae6eca627509f05975ec107cf3175a850b187ae0ad7cbf67b3533ccc44ee"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(root, rev, path):
    return subprocess.run(["git", "-C", str(root), "show", rev + ":" + path],
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def raw_jsonl(raw):
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def make_items(data, field):
    for n, row in enumerate(data, 1):
        if not isinstance(row, dict) or row.get("reserved_split") == "test":
            raise ValueError("Invalid or reserved row")
        value = row.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Missing input")
        item = {"id": str(n), "text": value}
        for key in ("id", "request_id", "sample_id", "family"):
            if isinstance(row.get(key), str):
                item["original_" + key] = row[key]
        for key in ("document_id", "split_group_id"):
            if isinstance(row.get(key), str) and row[key]:
                item[key] = row[key]
        yield item


def emit(out, label, role, items, expected, source_sha, provenance):
    target = out / (label + ".jsonl")
    temp = out / (label + ".partial")
    count = 0
    try:
        with private_open(temp) as stream:
            for item in items:
                stream.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
                count += 1
        if count != expected or not count:
            raise ValueError("Unexpected input count")
        temp.rename(target)
        return {"id": label, "role": role, "path": "ledgers/" + target.name,
                "records": count, "sha256": sha(target), "source_records": expected,
                "source_sha256": source_sha, "provenance": json.dumps(provenance, sort_keys=True)}
    finally:
        if temp.exists():
            temp.unlink()


def generator_archive(neural, dissertation):
    candidates = (dissertation / GEN_PATH,
                  neural / "assets/TN-OWN-15C-01-Priority-A" / GEN_PATH)
    for path in candidates:
        if path.is_file() and sha(path) == GEN_SHA:
            return path
    raise ValueError("Pinned generator archive unavailable")


def archive_views(path, out):
    if sha(path) != GEN_SHA:
        raise ValueError("Archive checksum mismatch")
    entries = []
    with ZipFile(path) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Duplicate archive member")
        # No extraction or archive code execution. Only explicit data views.
        for i, (name, count) in enumerate(VIEWS.items(), 1):
            raw = z.read(PREFIX + name)
            data = raw_jsonl(raw)
            entries.append(emit(out, f"b3-generator-{i:02d}", "canonical_dev",
                                make_items(data, "text"), count, digest(raw),
                                {"archive_sha256": GEN_SHA, "member": PREFIX + name}))
    if sha(path) != GEN_SHA:
        raise ValueError("Archive changed")
    return entries


def fixture_rows(source, seed, steps, expected_digest):
    """Run only the pinned standalone fixture function, never import/train torch."""
    tree = ast.parse(source)
    constants = []
    functions = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("LABELS", "PLAIN"):
                constants.append((node.targets[0].id, ast.literal_eval(node.value)))
        if isinstance(node, ast.FunctionDef) and node.name == "fixture":
            functions.append(node)
    if len(functions) != 1 or set(k for k, _ in constants) != {"LABELS", "PLAIN"}:
        raise ValueError("Fixture definition mismatch")
    scope = dict(constants)
    scope["__builtins__"] = {"range": range, "str": str, "int": int, "len": len}
    module = ast.Module(body=functions, type_ignores=[])
    exec(compile(module, "<pinned fixture>", "exec"), scope)
    rng = random.Random(seed)
    rows = [scope["fixture"](rng) for _ in range(steps * 8)]
    if digest(json.dumps(rows).encode()) != expected_digest:
        raise ValueError("Reconstructed fixture checksum mismatch")
    return rows


def build(private, dissertation, neural):
    base_path = private / "exposure-export-v5/exposure-ledgers.json"
    report_path = private / "exposure-export-v5/historical-recovery-report.json"
    for path in (base_path, report_path):
        if not path.resolve().is_relative_to(private):
            raise ValueError("Custody path escape")
    base = json.loads(base_path.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))["summary"]
    if (base["schema"] != "tn-exposure-ledgers-1" or base["extraction_failures"]
            or base["historical_unresolved_rows"] or report["failed_sources"]
            or report["historical_missing_artifacts"]
            or report["historical_unresolved_rows"]
            or report["ledgers"] != len(base["ledgers"])
            or report["exposure_rows"] != sum(e["records"] for e in base["ledgers"])):
        raise ValueError("Historical recovery not complete")
    dest = private / "exposure-export-v6"
    dest.mkdir(mode=0o700)
    out = dest / "ledgers"
    out.mkdir(mode=0o700)
    ledgers = R["copy_ledgers"](base, base_path, out)
    added = archive_views(generator_archive(neural, dissertation), out)
    # B02 exact input reconstruction, with the originally recorded digest.
    fixture_source = blob(neural, NEURAL_REV, "train_spans.py")
    meta = json.loads(blob(neural, NEURAL_REV, "research/span-rich/b02/run.json"))
    if (meta["steps"], meta["seed"], meta["rows"], meta["fixture_sha256"]) != (600, 23, 4800, FIXTURE_SHA):
        raise ValueError("Pinned fixture metadata mismatch")
    fixtures = fixture_rows(fixture_source, 23, 600, FIXTURE_SHA)
    added.append(emit(out, "b3-neural-b02-train", "neural",
                      make_items(({"text": t} for t, _ in fixtures), "text"), 4800,
                      FIXTURE_SHA, {"revision": NEURAL_REV, "script": "train_spans.py",
                                    "script_sha256": digest(fixture_source), "seed": 23,
                                    "steps": 600, "digest_encoding": "json.dumps(rows).encode()"}))
    for label, path, field, wrapper in (
            ("b3-neural-own01", "research/tn-own-01/examples.json", "source", "cases"),
            ("b3-neural-own13", "research/tn-own-13/smoke.json", "source", None)):
        raw = blob(neural, NEURAL_REV, path)
        data = json.loads(raw)
        if wrapper:
            data = data[wrapper]
        if not isinstance(data, list):
            raise ValueError("Unexpected probe schema")
        added.append(emit(out, label, "neural", make_items(data, field), len(data),
                          digest(raw), {"revision": NEURAL_REV, "path": path}))
    raw = blob(dissertation, DISS_REV, "experiments/exp-02/details1.jsonl")
    added.append(emit(out, "b3-exp02", "rule_based", make_items(raw_jsonl(raw), "text"),
                      1000, digest(raw), {"revision": DISS_REV, "path": "experiments/exp-02/details1.jsonl"}))
    ledgers.extend(added)
    summary = {"status": "PARTIAL_EXPOSURE_B3A", "ledgers": len(ledgers),
               "exposure_rows": sum(e["records"] for e in ledgers),
               "additional_ledgers": len(added),
               "additional_exposure_rows": sum(e["records"] for e in added),
               "generator_view_rows": sum(VIEWS.values()), "b02_fixture_rows": 4800,
               "additional_by_role": dict(Counter({role: sum(e["records"] for e in added if e["role"] == role)
                                                   for role in {e["role"] for e in added}})),
               "annotation_release_authorized": False}
    manifest = {**base, "ledgers": ledgers, "parent_manifest_sha256": sha(base_path),
                "b3a_summary": summary, "historical_inventory_recovery_complete": True,
                "missing": base["missing"] + [
                    "Historical scale payloads (dev10/scale20/scale50/scale100 and repeat) require identity checks; qualification archive contains hashes/logs only",
                    "Remaining neural numeral fixture runs, later uk15 candidates, TN-OWN-14 qualification excerpts, independent and NeMo regression inputs and local training artifacts",
                    "Document/group alias mapping and short-template review remain incomplete"
                ]}
    with private_open(dest / "exposure-ledgers.json") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dissertation-root", type=Path, required=True)
    p.add_argument("--neural-root", type=Path, required=True)
    p.add_argument("--private-dir", type=Path, required=True)
    a = p.parse_args()
    try:
        roots = [a.dissertation_root.resolve(), a.neural_root.resolve()]
        private = a.private_dir.resolve()
        if not private.is_dir() or not all(r.is_dir() for r in roots) or any(
                private.is_relative_to(r) for r in (ROOT, *roots)):
            raise ValueError("Invalid custody roots")
        print(json.dumps(build(private, *roots), sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "B3A_EXPORT_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
