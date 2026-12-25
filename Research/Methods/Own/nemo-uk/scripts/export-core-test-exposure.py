"""TEST-04B: export known exposed inputs from pinned Git blobs, never TEST."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs/CORE-TEST-EXTRACTION-PLAN.json"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git_blob(root, rev, path):
    if not re.fullmatch("[0-9a-f]{40}", rev):
        raise ValueError("Expected full Git revision")
    if Path(path).is_absolute() or ".." in Path(path).parts or "test-reserve" in path.casefold():
        raise ValueError("Forbidden source path")
    return subprocess.run(["git", "-C", str(root), "show", rev + ":" + path],
                          check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def parse(raw):
    for line_number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if line.strip():
            yield line_number, json.loads(line)


def extract(row, adapter, line):
    if not isinstance(row, dict) or row.get("reserved_split") == "test":
        raise ValueError("Invalid or reserved TEST source row")
    if adapter == "reserve":
        if row.get("reserved_split") not in ("development", "validation"):
            raise ValueError("Non-development reserve row")
        variants = [row["raw_text"]]
    elif adapter == "legacy":
        variants = [row["original_text"]]
        if "raw_original_text" in row:
            variants.append(row["raw_original_text"])
    elif adapter == "parts":
        if not isinstance(row["parts"], list):
            raise ValueError("Invalid parts")
        variants = ["".join(p if isinstance(p, str) else p["surface"] for p in row["parts"])]
    elif adapter == "probe":
        variants = [row["input"]]
    elif adapter in ("text", "source"):
        variants = [row[adapter]]
    else:
        raise ValueError("Unknown extraction adapter")
    if any(not isinstance(t, str) or not t.strip() for t in variants):
        raise ValueError("Missing original input")
    source_id = row.get("id")
    if source_id is None and adapter == "probe":
        source_id = f"probe-line:{line}"
    if not isinstance(source_id, str) or not source_id:
        raise ValueError("Missing source ID")
    # Row/variant IDs are unique even when a historical file repeats an ID.
    # Retain the original ID and unmodified source text.
    for i, value in enumerate(dict.fromkeys(variants), 1):
        item = {"id": f"{line}:{i}", "source_id": source_id, "text": value}
        if adapter == "probe" and "id" not in row:
            item["source_id_origin"] = "derived_from_source_line"
        for field in ("document_id", "split_group_id", "document_aliases", "group_aliases"):
            if row.get(field) is not None:
                item[field] = row[field]
        if isinstance(row.get("family"), str):
            item["source_family"] = row["family"]
        if isinstance(row.get("source"), dict):
            item["source_metadata"] = row["source"]
        yield item


def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def export_one(raw, adapter, out, ledger_id, role, provenance, expected=None):
    items = []
    source_count = 0
    for line, row in parse(raw):
        items.extend(extract(row, adapter, line))
        source_count += 1
    if not items or (expected is not None and source_count != expected):
        raise ValueError("Empty source or source count mismatch")
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n"
                   for r in items).encode("utf-8")
    path = out / (ledger_id + ".jsonl")
    write_private(path, data)
    return {"id": ledger_id, "role": role, "path": "ledgers/" + path.name,
            "records": len(items), "sha256": digest(data),
            "provenance": provenance, "source_records": source_count,
            "source_sha256": digest(raw), "adapter": adapter}


def generate_known(root, rev, generated):
    """Only the two explicitly allowlisted, pinned NeMo generators."""
    names = ("generate_context_dev.py", "generate_context_dev_v02.py")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        hashes = {}
        for name in names:
            raw = git_blob(root, rev, "scripts/" + name)
            hashes[name] = digest(raw)
            (folder / name).write_bytes(raw)
        for spec in generated:
            name = spec["script"]
            if name not in names:
                raise ValueError("Unknown generator")
            target = folder / (name + ".jsonl")
            cmd = [sys.executable, str(folder / name), "--output", str(target)]
            if name.endswith("_v02.py"):
                cmd.extend(["--review-output", str(folder / "review.jsonl")])
            subprocess.run(cmd, cwd=folder, check=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=60)
            provenance = {"revision": rev, "script": name, "script_hashes": hashes}
            yield spec, target.read_bytes(), json.dumps(provenance, sort_keys=True)


def build(plan, roots, destination):
    if plan.get("schema") != "tn-exposure-extraction-plan-1":
        raise ValueError("Unknown extraction plan")
    # Exclusive new directory; never modify earlier manifests or intake.
    destination.mkdir(mode=0o700)
    out = destination / "ledgers"
    out.mkdir(mode=0o700)
    entries, failures = [], []
    for repo, spec in plan["repositories"].items():
        for i, item in enumerate(spec["files"], 1):
            label = f"{repo}-{i:03d}"
            try:
                raw = git_blob(roots[repo], spec["revision"], item["path"])
                provenance = json.dumps({"project": spec["project"],
                                         "revision": spec["revision"],
                                         "path": item["path"]}, sort_keys=True)
                entries.append(export_one(raw, item["adapter"], out, label,
                                          item["role"], provenance, item.get("expected_records")))
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
                # No exception payloads or source rows written to console.
                failures.append({"id": label, "project": spec["project"],
                                 "path": item["path"], "error_type": type(e).__name__})
    try:
        for i, (spec, raw, provenance) in enumerate(generate_known(
                roots["nemo"], plan["repositories"]["nemo"]["revision"], plan["generated"]), 1):
            entries.append(export_one(raw, "text", out, f"nemo-generated-{i:03d}",
                                      "nemo", provenance, spec["records"]))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        failures.append({"id": "nemo-generated", "error_type": type(e).__name__})
    missing = list(plan["missing"])
    missing.extend("Extraction failure: " + f["id"] for f in failures)
    manifest = {"schema": "tn-exposure-ledgers-1", "missing": missing,
                "ledgers": entries, "extraction_failures": failures,
                "plan_sha256": digest(PLAN.read_bytes())}
    write_private(destination / "exposure-ledgers.json",
                  (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    summary = {"status": "PARTIAL_EXPOSURE_EXPORT", "ledgers": len(entries),
               "exposure_rows": sum(e["records"] for e in entries),
               "source_rows": sum(e["source_records"] for e in entries),
               "failed_sources": len(failures), "declared_missing_count": len(missing),
               "annotation_release_authorized": False,
               "by_role": {role: sum(e["records"] for e in entries if e["role"] == role)
                           for role in sorted({e["role"] for e in entries})}}
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dissertation-root", type=Path, required=True)
    p.add_argument("--neural-root", type=Path, required=True)
    p.add_argument("--private-dir", type=Path, required=True,
                   help="Existing private intake directory, outside all repositories")
    p.add_argument("--export-name", default="exposure-export-v1",
                   help="New versioned export directory (never overwrite)")
    a = p.parse_args()
    try:
        roots = {"nemo": ROOT, "dissertation": a.dissertation_root.resolve(),
                 "neural": a.neural_root.resolve()}
        private = a.private_dir.resolve()
        if not re.fullmatch(r"exposure-export-v[1-9][0-9]*", a.export_name):
            raise ValueError("Invalid export directory name")
        if not private.is_dir() or any(private.is_relative_to(root) for root in roots.values()):
            raise ValueError("Private directory must exist outside repositories")
        for root in roots.values():
            if not root.is_dir():
                raise ValueError("Missing repository")
        summary = build(json.loads(PLAN.read_text(encoding="utf-8")), roots,
                        private / a.export_name)
        print(json.dumps(summary, sort_keys=True))
        return 0 if summary["failed_sources"] == 0 else 2
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
        print(json.dumps({"status": "EXPORT_FAILED", "error_type": type(e).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
