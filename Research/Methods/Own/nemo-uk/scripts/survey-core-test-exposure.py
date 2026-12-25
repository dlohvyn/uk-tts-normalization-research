"""TEST-04B2a: read-only historical exposure inventory survey, no TEST access."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs/CORE-TEST-EXPOSURE-INVENTORY.json"
FIELDS = ("text", "original_text", "raw_original_text", "raw_text", "input",
          "source", "sentence", "written", "input_text", "source_text", "parts",
          "id", "record_id", "sample_id", "source_id", "document_id", "split_group_id",
          "provenance", "input_provenance", "spans", "family", "split")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_source(name, dissertation, legacy):
    """Only paths named by the historical manifest, within explicit roots."""
    prefix = "../text-normalization-dataset/"
    if name.startswith(prefix):
        root, relative = legacy, name[len(prefix):]
    else:
        root, relative = dissertation, name
    path = Path(relative)
    if (path.is_absolute() or ".." in path.parts or path.suffix != ".jsonl"
            or "test-reserve" in relative.casefold()):
        raise ValueError("Forbidden inventory path")
    root = root.resolve()
    result = (root / path).resolve()
    if not result.is_relative_to(root):
        raise ValueError("Source escapes root")
    return result


def covered_sources(manifest_path):
    """Validate existing ledger byte hashes before crediting source identity."""
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    if m.get("schema") != "tn-exposure-ledgers-1" or m.get("extraction_failures"):
        raise ValueError("Expected successful tracked-source export")
    covered = set()
    ids = set()
    for entry in m["ledgers"]:
        if entry["id"] in ids:
            raise ValueError("Duplicate ledger")
        ids.add(entry["id"])
        path = (manifest_path.parent / entry["path"]).resolve()
        if not path.is_relative_to(manifest_path.parent.resolve()):
            raise ValueError("Ledger escapes export directory")
        if sha(path) != entry["sha256"]:
            raise ValueError("Ledger checksum mismatch")
        with path.open("rb") as stream:
            count = sum(bool(line.strip()) for line in stream)
        if count != entry["records"] or count <= 0:
            raise ValueError("Ledger count mismatch")
        source_hash, source_count = entry["source_sha256"], entry["source_records"]
        if not re.fullmatch("[a-f0-9]{64}", source_hash) or type(source_count) is not int or source_count <= 0:
            raise ValueError("Invalid source identity")
        covered.add((source_hash, source_count))
    return covered


def schema(row):
    """Only fixed field names and JSON types, never text, IDs or arbitrary keys."""
    if not isinstance(row, dict):
        raise ValueError("Expected JSON object")
    if row.get("reserved_split") == "test":
        raise ValueError("Reserved TEST row")
    names = {str: "str", list: "list", dict: "dict", int: "int",
             bool: "bool", float: "float", type(None): "null"}
    return "|".join(f"{k}:{names.get(type(row[k]), 'other')}" for k in FIELDS if k in row) or "other"


def inspect(entry, dissertation, legacy, covered):
    info = {"path": entry["path"], "expected_sha256": entry["sha256"],
            "expected_records": entry["records"]}
    try:
        if (entry["sha256"], entry["records"]) in covered:
            return {**info, "status": "covered_by_source_identity"}
        path = safe_source(entry["path"], dissertation, legacy)
        if not path.is_file():
            return {**info, "status": "missing"}
        actual = sha(path)
        if actual != entry["sha256"]:
            return {**info, "status": "hash_mismatch", "actual_sha256": actual}
        shapes = Counter()
        count = 0
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    shapes[schema(json.loads(line))] += 1
                    count += 1
        if count != entry["records"] or sha(path) != actual:
            return {**info, "status": "count_or_integrity_mismatch", "actual_records": count}
        return {**info, "status": "verified_needs_adapter", "schema_counts": dict(shapes)}
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return {**info, "status": "inspection_failed", "error_type": type(exc).__name__}


def survey(inventory, manifest_path, dissertation, legacy):
    covered = covered_sources(manifest_path)
    results = [inspect(e, dissertation, legacy, covered)
               for e in inventory["historical_usage_inputs"]]
    statuses = Counter(r["status"] for r in results)
    shapes = Counter()
    for row in results:
        shapes.update(row.get("schema_counts", {}))
    summary = {"status": "HISTORICAL_INVENTORY_SURVEY_ONLY",
               "historical_artifacts": len(results),
               "artifact_status_counts": dict(sorted(statuses.items())),
               "artifact_row_counts": {s: sum(r["expected_records"] for r in results
                                              if r["status"] == s) for s in sorted(statuses)},
               "verified_schema_counts": dict(sorted(shapes.items())),
               "annotation_release_authorized": False}
    return {"summary": summary, "artifacts": results,
            "base_manifest_sha256": sha(manifest_path),
            "limitations": ["Artifact counts include duplicate inputs.",
                            "Hash identity credit is not proof of complete provenance coverage.",
                            "Verified sources are not yet exported; adapters require schema review.",
                            "Historical inventory is not an exhaustive training or later-exposure ledger."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dissertation-root", type=Path, required=True)
    p.add_argument("--legacy-root", type=Path)
    p.add_argument("--private-dir", type=Path, required=True)
    a = p.parse_args()
    try:
        dissertation = a.dissertation_root.resolve()
        legacy = (a.legacy_root or dissertation.parent / "text-normalization-dataset").resolve()
        private = a.private_dir.resolve()
        if not dissertation.is_dir() or not private.is_dir() or any(
                private.is_relative_to(r) for r in (ROOT, dissertation, legacy)):
            raise ValueError("Invalid custody roots")
        manifest = (private / "exposure-export-v2/exposure-ledgers.json").resolve()
        output = private / "historical-inventory-survey-v1.json"
        if not manifest.is_relative_to(private) or output.exists():
            raise ValueError("Invalid manifest location or report already exists")
        report = survey(json.loads(INVENTORY.read_text(encoding="utf-8")),
                        manifest, dissertation, legacy)
        report["inventory_sha256"] = sha(INVENTORY)
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(json.dumps(report["summary"], sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "SURVEY_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
