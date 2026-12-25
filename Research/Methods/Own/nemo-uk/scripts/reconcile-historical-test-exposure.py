"""TEST-04B2c: nested manual review and scoped silver-log joins, no TEST."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import runpy
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
H = runpy.run_path(str(ROOT / "scripts/export-historical-test-exposure.py"))
sha, rows, direct = H["sha"], H["rows"], H["direct"]
private_open, safe_source, INVENTORY = H["private_open"], H["safe_source"], H["INVENTORY"]
PREFIX = "datasets/uk-tn-corpus-v1/annotated/tn-v1-agent-merge-pass9/"
MANUAL = PREFIX + "tn-agent-manual-review-v1.jsonl"
LOG = PREFIX + "tn-agent-validation-log-v1.jsonl"
SILVER = (PREFIX + "tn-silver-v1.jsonl", PREFIX + "tn-silver-outside-review-v1.jsonl")


def nested(row, line):
    if not isinstance(row, dict) or row.get("reserved_split") == "test":
        raise ValueError("Invalid outer record")
    record = row.get("record")
    if not isinstance(record, dict) or not isinstance(record.get("original_text"), str):
        raise ValueError("Missing nested original text")
    result = direct(record, line)
    if not result:
        raise ValueError("Empty nested original text")
    return result


def checked_source(entry, dissertation, legacy):
    path = safe_source(entry["path"], dissertation, legacy)
    if sha(path) != entry["expected_sha256"]:
        raise ValueError("Historical source digest mismatch")
    return path


def check_after(path, entry, count):
    if count != entry["expected_records"] or sha(path) != entry["expected_sha256"]:
        raise ValueError("Historical source count/hash mismatch")


def sample_id(row):
    value = row.get("sample_id")
    if not isinstance(value, str) or not value.strip() or row.get("reserved_split") == "test":
        raise ValueError("Invalid silver/log sample ID")
    return value


def log_ids(path, entry):
    ids = set()
    count = 0
    for _, row in rows(path):
        ids.add(sample_id(row))
        count += 1
    check_after(path, entry, count)
    return ids


def silver_index(sources, wanted):
    """Keep only requested IDs from two explicitly related source files."""
    index = defaultdict(dict)
    for path, entry in sources:
        count = 0
        for line, row in rows(path):
            count += 1
            sid = sample_id(row)
            if sid not in wanted:
                continue
            # Original text only; no targets and no inferred provenance.
            text = row.get("original_text")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Silver row lacks original text")
            doc = row.get("document_id")
            group = row.get("split_group_id")
            if any(v is not None and not isinstance(v, str) for v in (doc, group)):
                raise ValueError("Invalid silver provenance")
            key = (text, doc or None, group or None)
            index[sid].setdefault(key, []).append(
                {"path": entry["path"], "line": line, "sha256": entry["expected_sha256"]})
        check_after(path, entry, count)
    return index


def joined(row, line, index):
    sid = sample_id(row)
    candidates = index.get(sid, {})
    if not candidates:
        return "unmatched", []
    if len(candidates) != 1:
        return "ambiguous", []
    (text, document, group), provenance = next(iter(candidates.items()))
    for field, value in (("document_id", document), ("split_group_id", group)):
        if row.get(field) is not None and row[field] != value:
            return "provenance_conflict", []
    result = {"id": f"{line}:1", "text": text, "source_line": line,
              "original_sample_id": sid, "reference_sources": provenance}
    if document:
        result["document_id"] = document
    if group:
        result["split_group_id"] = group
    return "resolved", [result]


def export_rows(path, entry, out, label, adapter, index=None):
    counts = Counter()
    seen = exported = 0
    temp = out / (label + ".partial")
    target = out / (label + ".jsonl")
    try:
        with private_open(temp) as stream:
            for line, row in rows(path):
                seen += 1
                if adapter == "nested_manual":
                    values = nested(row, line)
                    status = "resolved"
                elif adapter == "silver_log_join":
                    status, values = joined(row, line, index)
                else:
                    raise ValueError("Unknown adapter")
                counts[status] += 1
                for value in values:
                    stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
                    exported += 1
        check_after(path, entry, seen)
        ledger = None
        if exported:
            temp.rename(target)
            ledger = {"id": label, "role": "historical_corpus",
                      "path": "ledgers/" + target.name, "records": exported,
                      "sha256": sha(target), "source_records": seen,
                      "source_sha256": entry["expected_sha256"],
                      "covered_source_records": counts["resolved"],
                      "unresolved_source_records": seen - counts["resolved"],
                      "adapter": adapter,
                      "provenance": json.dumps({"historical_path": entry["path"],
                                                "source_sha256": entry["expected_sha256"],
                                                "adapter": adapter,
                                                "join_sources": list(SILVER) if index is not None else []},
                                               sort_keys=True)}
        return ledger, dict(counts)
    finally:
        if temp.exists():
            temp.unlink()


def copy_ledgers(base, base_path, out):
    entries, ids = [], set()
    for entry in base["ledgers"]:
        label = entry["id"]
        if not isinstance(label, str) or not label or label in ids:
            raise ValueError("Invalid ledger identity")
        ids.add(label)
        source = (base_path.parent / entry["path"]).resolve()
        target = out / (label + ".jsonl")
        if not source.is_relative_to(base_path.parent.resolve()) or not target.resolve().is_relative_to(out):
            raise ValueError("Ledger path escape")
        if sha(source) != entry["sha256"]:
            raise ValueError("Ledger digest mismatch")
        with source.open("rb") as src, os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as dst:
            shutil.copyfileobj(src, dst)
        if sha(target) != entry["sha256"]:
            raise ValueError("Copied ledger mismatch")
        with target.open("rb") as stream:
            if sum(bool(line.strip()) for line in stream) != entry["records"]:
                raise ValueError("Ledger count mismatch")
        entries.append({**entry, "path": "ledgers/" + target.name})
    return entries


def build(private, dissertation, legacy):
    base_path = private / "exposure-export-v3/exposure-ledgers.json"
    report_path = private / "historical-inventory-survey-v1.json"
    prev_path = private / "exposure-export-v3/historical-extraction-report.json"
    for path in (base_path, report_path, prev_path):
        if not path.resolve().is_relative_to(private):
            raise ValueError("Custody path escape")
    base = json.loads(base_path.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    prev = json.loads(prev_path.read_text(encoding="utf-8"))
    if (base["schema"] != "tn-exposure-ledgers-1" or base["extraction_failures"]
            or base["survey_sha256"] != sha(report_path)
            or report["inventory_sha256"] != sha(INVENTORY)
            or prev["failures"] or prev["summary"]["failed_sources"]):
        raise ValueError("Base or survey integrity mismatch")
    if (sum(e["records"] for e in base["ledgers"]) != prev["summary"]["exposure_rows"]
            or len(base["ledgers"]) != prev["summary"]["ledgers"]):
        raise ValueError("Base report count mismatch")
    entries = {e["path"]: e for e in report["artifacts"]}
    inv = {e["path"]: (e["sha256"], e["records"]) for e in
           json.loads(INVENTORY.read_text(encoding="utf-8"))["historical_usage_inputs"]}
    previous = {e["path"]: e for e in prev["artifacts"]}
    for name in (MANUAL, LOG, *SILVER):
        e = entries[name]
        if e["status"] != "verified_needs_adapter" or inv[name] != (e["expected_sha256"], e["expected_records"]):
            raise ValueError("Required source not verified")
    for name in (MANUAL, LOG):
        if previous[name]["unresolved_rows"] != entries[name]["expected_records"]:
            raise ValueError("Expected wholly unresolved historical source")
    for name in SILVER:
        if previous[name]["unresolved_rows"] or previous[name]["exported_source_rows"] != entries[name]["expected_records"]:
            raise ValueError("Expected fully extracted silver source")
    manual = checked_source(entries[MANUAL], dissertation, legacy)
    log = checked_source(entries[LOG], dissertation, legacy)
    sources = [(checked_source(entries[name], dissertation, legacy), entries[name]) for name in SILVER]
    wanted = log_ids(log, entries[LOG])
    index = silver_index(sources, wanted)
    dest = private / "exposure-export-v4"
    dest.mkdir(mode=0o700)
    out = dest / "ledgers"
    out.mkdir(mode=0o700)
    ledgers = copy_ledgers(base, base_path, out)
    results = {}
    for path, name, label, adapter, lookup in (
            (manual, MANUAL, "historical-nested-manual", "nested_manual", None),
            (log, LOG, "historical-silver-log", "silver_log_join", index)):
        ledger, counts = export_rows(path, entries[name], out, label, adapter, lookup)
        results[adapter] = counts
        if ledger:
            ledgers.append(ledger)
    resolved = sum(c.get("resolved", 0) for c in results.values())
    unresolved = prev["summary"]["historical_unresolved_rows"] - resolved
    if unresolved < 0:
        raise ValueError("Historical accounting mismatch")
    manifest = {**base, "ledgers": ledgers,
                "parent_manifest_sha256": sha(base_path),
                "historical_extraction_report_sha256": sha(prev_path),
                "historical_reference_reconciliation": results,
                "historical_unresolved_rows": unresolved,
                "historical_source_coverage_partial": True}
    with private_open(dest / "exposure-ledgers.json") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    summary = {"status": "PARTIAL_HISTORICAL_RECONCILIATION",
               "ledgers": len(ledgers), "exposure_rows": sum(e["records"] for e in ledgers),
               "additional_exposure_rows": sum(e["records"] for e in ledgers[len(base["ledgers"]):]),
               "historical_rows_resolved": resolved, "historical_unresolved_rows": unresolved,
               "nested_manual": results["nested_manual"], "silver_log_join": results["silver_log_join"],
               "annotation_release_authorized": False}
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
        print(json.dumps(build(private, dissertation, legacy), sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"status": "RECONCILIATION_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
