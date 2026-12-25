"""TEST-04B2b: supplement verified historical input ledgers, no TEST access."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import runpy
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
S = runpy.run_path(str(ROOT / "scripts/survey-core-test-exposure.py"))
sha, safe_source, covered_sources = S["sha"], S["safe_source"], S["covered_sources"]
INVENTORY = S["INVENTORY"]
TEXT_FIELDS = ("original_text", "raw_original_text", "text")
# Explicit keys only; report schema metadata, not arbitrary field names or values.
NESTED_KEYS = ("text", "original_text", "raw_text", "raw_original_text", "input",
               "input_text", "source_text", "sentence", "written", "surface",
               "id", "sample_id", "record_id", "source_id", "document_id",
               "split_group_id", "ref", "locator", "source", "provenance", "spans",
               "record", "sample", "example", "data", "annotation", "decision",
               "normalized_text", "before", "after", "input_provenance")


def private_open(path):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                     "w", encoding="utf-8")


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for n, line in enumerate(stream, 1):
            if line.strip():
                yield n, json.loads(line)


def direct(row, line):
    if not isinstance(row, dict) or row.get("reserved_split") == "test":
        raise ValueError("Invalid or reserved row")
    texts = list(dict.fromkeys(row[k] for k in TEXT_FIELDS
                               if isinstance(row.get(k), str) and row[k].strip()))
    result = []
    for i, value in enumerate(texts, 1):
        item = {"id": f"{line}:{i}", "text": value, "source_line": line}
        for key in ("id", "sample_id", "record_id", "source_id", "family"):
            if isinstance(row.get(key), str) and row[key]:
                item["original_" + key] = row[key]
        for key in ("document_id", "split_group_id"):
            if isinstance(row.get(key), str) and row[key]:
                item[key] = row[key]
        for key in ("document_aliases", "group_aliases"):
            if key in row and row[key] is not None:
                if not isinstance(row[key], list) or any(not isinstance(x, str) or not x for x in row[key]):
                    raise ValueError("Invalid aliases")
                item[key] = row[key]
        result.append(item)
    return result


def unresolved_shape(row):
    """Counts of known field paths/types only; no text, IDs or dynamic keys."""
    found = []
    def visit(obj, prefix, depth):
        if not isinstance(obj, dict):
            return
        for key in NESTED_KEYS:
            if key not in obj:
                continue
            value = obj[key]
            kind = type(value).__name__
            path = prefix + key
            found.append(path + ":" + kind)
            if depth and isinstance(value, dict):
                visit(value, path + ".", depth - 1)
    visit(row, "", 1)
    return "|".join(found) or "other"


def extract_file(path, entry, out, label):
    if sha(path) != entry["expected_sha256"]:
        raise ValueError("Source digest changed")
    temp = out / (label + ".partial")
    dest = out / (label + ".jsonl")
    seen = exported = source_rows = 0
    shapes = Counter()
    unresolved = 0
    try:
        with private_open(temp) as stream:
            for line, row in rows(path):
                seen += 1
                values = direct(row, line)
                if not values:
                    unresolved += 1
                    shapes[unresolved_shape(row)] += 1
                    continue
                source_rows += 1
                for value in values:
                    stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
                    exported += 1
        if seen != entry["expected_records"] or sha(path) != entry["expected_sha256"]:
            raise ValueError("Source count or digest changed")
        ledger = None
        if exported:
            temp.rename(dest)
            ledger = {"id": label, "role": "historical_corpus",
                      "path": "ledgers/" + dest.name, "records": exported,
                      "sha256": sha(dest), "source_records": seen,
                      "source_sha256": entry["expected_sha256"],
                      "covered_source_records": source_rows,
                      "unresolved_source_records": unresolved,
                      "adapter": "historical_direct_v1",
                      "provenance": json.dumps({"historical_path": entry["path"],
                                                "source_sha256": entry["expected_sha256"],
                                                "extraction": "explicit original fields only"},
                                               sort_keys=True)}
        return ledger, {"path": entry["path"], "source_rows": seen,
                        "exported_source_rows": source_rows, "exposure_rows": exported,
                        "unresolved_rows": unresolved, "unresolved_schema_counts": dict(shapes)}
    finally:
        if temp.exists():
            temp.unlink()


def build(private, dissertation, legacy):
    base_path = private / "exposure-export-v2/exposure-ledgers.json"
    report_path = private / "historical-inventory-survey-v1.json"
    for path in (base_path, report_path):
        if not path.resolve().is_relative_to(private):
            raise ValueError("Custody path escape")
    covered = covered_sources(base_path)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report["base_manifest_sha256"] != sha(base_path) or report["inventory_sha256"] != sha(INVENTORY):
        raise ValueError("Survey binding mismatch")
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))["historical_usage_inputs"]
    expected = [(r["path"], r["sha256"], r["records"]) for r in inventory]
    observed = [(r["path"], r["expected_sha256"], r["expected_records"]) for r in report["artifacts"]]
    if expected != observed:
        raise ValueError("Survey inventory mismatch")
    dest = private / "exposure-export-v3"
    dest.mkdir(mode=0o700)
    out = dest / "ledgers"
    out.mkdir(mode=0o700)
    ledgers = []
    for entry in base["ledgers"]:
        source = (base_path.parent / entry["path"]).resolve()
        target = out / (entry["id"] + ".jsonl")
        if not target.resolve().is_relative_to(out):
            raise ValueError("Invalid ledger ID")
        with source.open("rb") as src, os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as dst:
            shutil.copyfileobj(src, dst)
        if sha(target) != entry["sha256"]:
            raise ValueError("Copied ledger checksum mismatch")
        ledgers.append({**entry, "path": "ledgers/" + target.name})
    stats, failures = [], []
    missing = list(base["missing"])
    for i, entry in enumerate(report["artifacts"], 1):
        status = entry["status"]
        label = f"historical-{i:03d}"
        if status == "covered_by_source_identity":
            if (entry["expected_sha256"], entry["expected_records"]) not in covered:
                raise ValueError("Invalid covered artifact")
            continue
        if status != "verified_needs_adapter":
            continue
        try:
            path = safe_source(entry["path"], dissertation, legacy)
            ledger, info = extract_file(path, entry, out, label)
            stats.append(info)
            if ledger:
                ledgers.append(ledger)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            failures.append({"path": entry["path"], "error_type": type(exc).__name__})
    missing.extend("Historical extraction failure: " + f["path"] for f in failures)
    # Do not remove prior missing categories; partial extraction cannot certify them.
    manifest = {"schema": "tn-exposure-ledgers-1", "missing": missing,
                "ledgers": ledgers, "extraction_failures": failures,
                "base_manifest_sha256": sha(base_path), "survey_sha256": sha(report_path),
                "historical_source_coverage_partial": True}
    with private_open(dest / "exposure-ledgers.json") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    shapes = Counter()
    for info in stats:
        shapes.update(info["unresolved_schema_counts"])
    summary = {"status": "PARTIAL_HISTORICAL_EXPORT", "ledgers": len(ledgers),
               "exposure_rows": sum(e["records"] for e in ledgers),
               "historical_artifacts_processed": len(stats),
               "historical_source_rows_exported": sum(i["exported_source_rows"] for i in stats),
               "historical_exposure_rows_added": sum(i["exposure_rows"] for i in stats),
               "historical_unresolved_rows": sum(i["unresolved_rows"] for i in stats),
               "unresolved_schema_counts": dict(sorted(shapes.items())),
               "failed_sources": len(failures),
               "annotation_release_authorized": False}
    with private_open(dest / "historical-extraction-report.json") as stream:
        json.dump({"summary": summary, "artifacts": stats, "failures": failures},
                  stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return summary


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
        if not private.is_dir() or not dissertation.is_dir() or any(
                private.is_relative_to(root) for root in (ROOT, dissertation, legacy)):
            raise ValueError("Invalid custody roots")
        summary = build(private, dissertation, legacy)
        print(json.dumps(summary, sort_keys=True))
        return 2 if summary["failed_sources"] else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "HISTORICAL_EXPORT_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
