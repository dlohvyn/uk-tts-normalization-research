"""TEST-04B2d: recover historical orig_text and byte-identical Git artifacts."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
R = runpy.run_path(str(ROOT / "scripts/reconcile-historical-test-exposure.py"))
H = R["H"]
sha, safe_source, direct, private_open = R["sha"], R["safe_source"], R["direct"], R["private_open"]
INVENTORY = R["INVENTORY"]
REVISIONS = ("446b9f6b897eb961b1b8b11892763760695b563d",
             "5c440b896050c1d8c5ff24cdd0d162d2636644dd")
DEV = "project/dataset-formation/dev/"


def orig_text(row, line):
    # Recover only a field explicitly recognized by the historical usage audit.
    if row.get("reserved_split") == "test":
        raise ValueError("Reserved row")
    value = row.get("orig_text")
    if not isinstance(value, str) or not value.strip():
        return []
    return direct({**row, "original_text": value}, line)


def recover_git(entry, dissertation):
    name = entry["path"]
    if not name.startswith(DEV) or ".." in Path(name).parts or not name.endswith(".jsonl"):
        return None
    for rev in REVISIONS:
        result = subprocess.run(["git", "-C", str(dissertation), "show", rev + ":" + name],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode == 0 and hashlib.sha256(result.stdout).hexdigest() == entry["expected_sha256"]:
            return result.stdout, rev
    return None


def source_rows(stream):
    for line, raw in enumerate(stream, 1):
        if raw.strip():
            row = json.loads(raw)
            if not isinstance(row, dict) or row.get("reserved_split") == "test":
                raise ValueError("Invalid or reserved source")
            yield line, row


def extract(stream, entry, out, label, mode, provenance):
    temp, target = out / (label + ".partial"), out / (label + ".jsonl")
    counts, shapes = Counter(), Counter()
    emitted = 0
    try:
        with private_open(temp) as writer:
            for line, row in source_rows(stream):
                counts["source_rows"] += 1
                if mode == "unresolved_orig_text" and direct(row, line):
                    counts["previously_exported"] += 1
                    continue
                values = orig_text(row, line) if mode == "unresolved_orig_text" else (
                    direct(row, line) or orig_text(row, line))
                if not values:
                    counts["unresolved"] += 1
                    shapes[H["unresolved_shape"](row)] += 1
                    continue
                counts["resolved"] += 1
                for value in values:
                    writer.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")
                    emitted += 1
        if counts["source_rows"] != entry["expected_records"]:
            raise ValueError("Source count mismatch")
        info = {"path": entry["path"], "mode": mode, "counts": dict(counts),
                "unresolved_schema_counts": dict(shapes), "exposure_rows": emitted}
        ledger = None
        if emitted:
            temp.rename(target)
            ledger = {"id": label, "role": "historical_corpus",
                      "path": "ledgers/" + target.name, "records": emitted,
                      "sha256": sha(target), "source_records": counts["source_rows"],
                      "source_sha256": entry["expected_sha256"],
                      "covered_source_records": counts["resolved"],
                      "unresolved_source_records": counts["unresolved"],
                      "previously_exported_source_records": counts["previously_exported"],
                      "adapter": mode, "provenance": json.dumps(provenance, sort_keys=True)}
        return ledger, info
    finally:
        if temp.exists():
            temp.unlink()


def build(private, dissertation, legacy):
    base_path = private / "exposure-export-v4/exposure-ledgers.json"
    v3_path = private / "exposure-export-v3/exposure-ledgers.json"
    prev_path = private / "exposure-export-v3/historical-extraction-report.json"
    survey_path = private / "historical-inventory-survey-v1.json"
    for path in (base_path, v3_path, prev_path, survey_path):
        if not path.resolve().is_relative_to(private):
            raise ValueError("Custody path escape")
    base = json.loads(base_path.read_text(encoding="utf-8"))
    previous = json.loads(prev_path.read_text(encoding="utf-8"))
    survey = json.loads(survey_path.read_text(encoding="utf-8"))
    if (base["schema"] != "tn-exposure-ledgers-1" or base["extraction_failures"]
            or base["parent_manifest_sha256"] != sha(v3_path)
            or base["historical_extraction_report_sha256"] != sha(prev_path)
            or base["survey_sha256"] != sha(survey_path)
            or survey["inventory_sha256"] != sha(INVENTORY)):
        raise ValueError("Historical binding mismatch")
    reconciled = base["historical_reference_reconciliation"]
    if any(set(reconciled[k]) != {"resolved"} for k in ("nested_manual", "silver_log_join")):
        raise ValueError("Prior reference reconciliation incomplete")
    previous_by_path = {x["path"]: x for x in previous["artifacts"]}
    inv = [(x["path"], x["sha256"], x["records"]) for x in
           json.loads(INVENTORY.read_text(encoding="utf-8"))["historical_usage_inputs"]]
    if inv != [(x["path"], x["expected_sha256"], x["expected_records"]) for x in survey["artifacts"]]:
        raise ValueError("Inventory mismatch")
    dest = private / "exposure-export-v5"
    dest.mkdir(mode=0o700)
    out = dest / "ledgers"
    out.mkdir(mode=0o700)
    ledgers = R["copy_ledgers"](base, base_path, out)
    results, missing, failed = [], [], []
    for i, entry in enumerate(survey["artifacts"], 1):
        name = entry["path"]
        label = f"historical-recovered-{i:03d}"
        status = entry["status"]
        try:
            if status == "verified_needs_adapter" and name not in (R["MANUAL"], R["LOG"]):
                prior = previous_by_path[name]
                if not prior["unresolved_rows"]:
                    continue
                path = R["checked_source"](entry, dissertation, legacy)
                with path.open("rb") as stream:
                    ledger, info = extract(stream, entry, out, label, "unresolved_orig_text",
                                           {"path": name, "source_sha256": entry["expected_sha256"],
                                            "field": "orig_text"})
                R["check_after"](path, entry, info["counts"]["source_rows"])
                if info["counts"].get("previously_exported", 0) != prior["exported_source_rows"]:
                    raise ValueError("Prior extraction accounting mismatch")
            elif status == "missing":
                recovered = recover_git(entry, dissertation)
                if recovered is None:
                    missing.append(name)
                    continue
                raw, revision = recovered
                ledger, info = extract(io.BytesIO(raw), entry, out, label, "recovered_git",
                                       {"path": name, "revision": revision,
                                        "source_sha256": entry["expected_sha256"]})
            else:
                continue
            results.append(info)
            if ledger:
                ledgers.append(ledger)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # Do not publish an unverified partial ledger.
            target = out / (label + ".jsonl")
            if target.exists():
                target.unlink()
            failed.append({"path": name, "error_type": type(exc).__name__})
    counts = {mode: Counter() for mode in ("unresolved_orig_text", "recovered_git")}
    shapes = Counter()
    for info in results:
        counts[info["mode"]].update(info["counts"])
        shapes.update(info["unresolved_schema_counts"])
    remaining = (base["historical_unresolved_rows"]
                 - counts["unresolved_orig_text"]["resolved"]
                 + counts["recovered_git"]["unresolved"])
    if remaining < 0:
        raise ValueError("Invalid accounting")
    manifest = {**base, "ledgers": ledgers, "parent_manifest_sha256": sha(base_path),
                "historical_unresolved_rows": remaining,
                "missing": base["missing"] + ["Historical recovery failure: " + x["path"] for x in failed],
                "extraction_failures": failed,
                "historical_recovery_counts": {k: dict(v) for k, v in counts.items()}}
    summary = {"status": "PARTIAL_HISTORICAL_RECOVERY", "ledgers": len(ledgers),
               "exposure_rows": sum(e["records"] for e in ledgers),
               "orig_text_rows_resolved": counts["unresolved_orig_text"]["resolved"],
               "git_artifacts_recovered": sum(x["mode"] == "recovered_git" for x in results),
               "git_source_rows_recovered": counts["recovered_git"]["source_rows"],
               "git_rows_resolved": counts["recovered_git"]["resolved"],
               "historical_unresolved_rows": remaining,
               "historical_missing_artifacts": len(missing),
               "failed_sources": len(failed),
               "unresolved_schema_counts": dict(sorted(shapes.items())),
               "annotation_release_authorized": False}
    with private_open(dest / "exposure-ledgers.json") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    with private_open(dest / "historical-recovery-report.json") as stream:
        json.dump({"summary": summary, "artifacts": results, "missing": missing, "failures": failed},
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
        result = build(private, dissertation, legacy)
        print(json.dumps(result, sort_keys=True))
        return 2 if result["failed_sources"] else 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "HISTORICAL_RECOVERY_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
