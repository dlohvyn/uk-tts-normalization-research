"""Prepare local exposure-review evidence; never decide or release TEST."""
import argparse
from collections import Counter, defaultdict
import difflib
import json
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
A = runpy.run_path(str(ROOT / "scripts/audit-core-test-exposure.py"))
sha, fold, grams, rows = A["sha"], A["fold"], A["grams"], A["rows"]


def metrics(test, exposed):
    a, b = fold(test).split(), fold(exposed).split()
    ga, gb = grams(a, 5), grams(b, 5)
    shared = len(ga & gb)
    denominator = min(len(ga), len(gb))
    match = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    return {"test_tokens": len(a), "exposure_tokens": len(b),
            "shared_shingles": shared, "containment_denominator": denominator,
            "containment": shared / denominator if denominator else None,
            "longest_shared_token_count": match.size,
            "longest_shared_normalized_passage": " ".join(a[match.a:match.a + match.size])}


def validate_report(saved, actual, intake, manifest):
    if saved["intake_sha256"] != sha(intake) or saved["ledger_manifest_sha256"] != sha(manifest):
        raise ValueError("Audit binding mismatch")
    for key in ("summary", "findings", "ledgers", "missing_roles", "declared_missing"):
        if saved[key] != actual[key]:
            raise ValueError("Audit reproducibility mismatch")


def assemble(samples, manifest, report):
    entries = {e["id"]: e for e in manifest["ledgers"]}
    by_ledger = defaultdict(lambda: defaultdict(list))
    by_sample = defaultdict(list)
    source_rows = {r["sample_id"]: r for r in samples}
    for f in report["findings"]:
        if f["sample_id"] not in source_rows or f["ledger"] not in entries:
            raise ValueError("Unknown finding reference")
        by_ledger[f["ledger"]][f["row_id"]].append(f)
    for name, wanted in by_ledger.items():
        e = entries[name]
        path = (manifest["_path"].parent / e["path"]).resolve()
        if not path.is_relative_to(manifest["_path"].parent.resolve()) or sha(path) != e["sha256"]:
            raise ValueError("Evidence integrity mismatch")
        seen = set()
        for row in rows(path):
            if row["id"] not in wanted:
                continue
            if row["id"] in seen:
                raise ValueError("Duplicate evidence row")
            seen.add(row["id"])
            for f in wanted[row["id"]]:
                by_sample[f["sample_id"]].append(
                    {"ledger": name, "row_id": row["id"], "role": e["role"],
                     "ledger_provenance": e["provenance"], "ledger_sha256": e["sha256"],
                     "reasons": f["reasons"], "exposure": row})
        if seen != set(wanted) or sha(path) != e["sha256"]:
            raise ValueError("Missing or changed evidence")
    cases = []
    for sid, findings in sorted(by_sample.items()):
        sample = source_rows[sid]
        grouped = {}
        for f in findings:
            # Group byte-identical evidence text for readability; retain every occurrence.
            text = f["exposure"]["text"]
            if text not in grouped:
                grouped[text] = {"text": text, "metrics": metrics(sample["raw_text"], text),
                                 "occurrences": []}
            grouped[text]["occurrences"].append({**f, "exposure": {
                k: v for k, v in f["exposure"].items() if k != "text"}})
        evidence = sorted(grouped.values(), key=lambda e: -e["metrics"]["longest_shared_token_count"])
        reasons = sorted({r for f in findings for r in f["reasons"]})
        cases.append({"sample_id": sid, "source": sample["source"],
                      "document_id": sample["document_id"], "split_group_id": sample["split_group_id"],
                      "text": sample["raw_text"], "reasons": reasons,
                      "evidence": evidence, "decision": "PENDING", "rationale": ""})
    if len(cases) != report["summary"]["flagged_samples"]:
        raise ValueError("Review case count mismatch")
    return cases


def summarize(cases):
    source_counts = Counter(c["source"] for c in cases)
    reasons = Counter("+".join(c["reasons"]) for c in cases)
    role_counts = Counter()
    occurrences = 0
    evidence_groups = 0
    for c in cases:
        role_counts.update({o["role"] for e in c["evidence"] for o in e["occurrences"]})
        evidence_groups += len(c["evidence"])
        occurrences += sum(len(e["occurrences"]) for e in c["evidence"])
    return {"status": "PRIVATE_REVIEW_PREPARED", "review_cases": len(cases),
            "evidence_occurrences": occurrences, "distinct_evidence_groups_per_case": evidence_groups,
            "flagged_by_source": dict(sorted(source_counts.items())),
            "flagged_by_role": dict(sorted(role_counts.items())),
            "reason_combinations": dict(sorted(reasons.items())),
            "annotation_release_authorized": False}


def write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reserve-dir", type=Path, required=True)
    p.add_argument("--private-dir", type=Path, required=True)
    a = p.parse_args()
    try:
        private = a.private_dir.resolve()
        intake = private / "natural-intake.json"
        manifest_path = private / "exposure-export-v7/exposure-ledgers.json"
        audit_path = private / "exposure-audit-v7.json"
        output = private / "exposure-review-v7.json"
        if not private.is_dir() or private.is_relative_to(ROOT) or output.exists():
            raise ValueError("Invalid custody directory or output exists")
        for path in (intake, manifest_path, audit_path):
            if not path.resolve().is_relative_to(private):
                raise ValueError("Custody path escape")
        samples = A["selected"](a.reserve_dir, intake)
        saved = json.loads(audit_path.read_text(encoding="utf-8"))
        actual = A["audit"](samples, manifest_path)
        validate_report(saved, actual, intake, manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["_path"] = manifest_path
        cases = assemble(samples, manifest, actual)
        summary = summarize(cases)
        write_private(output, {"schema": "tn-exposure-review-1", "summary": summary,
                               "audit_sha256": sha(audit_path),
                               "ledger_manifest_sha256": sha(manifest_path),
                               "intake_sha256": sha(intake),
                               "allowed_decisions": ["PENDING", "CONFIRMED_EXPOSURE",
                                                     "INCIDENTAL_OVERLAP", "UNRESOLVED"],
                               "cases": cases})
        print(json.dumps(summary, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError) as exc:
        print(json.dumps({"status": "REVIEW_PREPARATION_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
