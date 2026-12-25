"""TEST-04 natural intake exposure diagnostic. No model, no annotation, no network."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import unicodedata

ROLES = {"canonical_dev", "legacy", "historical_corpus", "nemo",
         "rule_based", "neural", "later_local"}
POLICY = "natural-exposure-v1"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def fold(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def grams(tokens, n):
    return {tuple(tokens[i:i+n]) for i in range(len(tokens)-n+1)}


def keys(row, kind):
    field = kind + "_id" if kind == "document" else "split_group_id"
    aliases = row.get(kind + "_aliases", [])
    if not isinstance(aliases, list) or any(not isinstance(x, str) or not x for x in aliases):
        raise ValueError("Invalid alias list")
    value = row.get(field)
    if value is not None and (not isinstance(value, str) or not value):
        raise ValueError("Invalid provenance ID")
    return set(aliases) | ({value} if value else set())


class Index:
    """Index only the selected natural sample; stream historical exposure."""
    def __init__(self, samples):
        self.maps = {k: defaultdict(set) for k in ("exact", "document", "group", "passage", "shingle")}
        self.sizes = {}
        for row in samples:
            sid = row["sample_id"]
            if sid in self.sizes:
                raise ValueError("Duplicate sample")
            text = fold(row["raw_text"])
            tokens = text.split()
            shingles = grams(tokens, 5)
            self.sizes[sid] = len(shingles)
            terms = {"exact": {text}, "document": keys(row, "document"),
                     "group": keys(row, "group"), "passage": grams(tokens, 12),
                     "shingle": shingles}
            for kind, values in terms.items():
                for v in values:
                    self.maps[kind][v].add(sid)

    def match(self, row):
        text = fold(row["text"])
        if not text:
            raise ValueError("Empty exposure text")
        tokens = text.split()
        matches = defaultdict(set)
        terms = {"exact": {text}, "document": keys(row, "document"),
                 "group": keys(row, "group"), "passage": grams(tokens, 12)}
        for kind, values in terms.items():
            for value in values:
                for sid in self.maps[kind].get(value, ()):
                    matches[sid].add(kind)
        shingles = grams(tokens, 5)
        counts = Counter()
        for g in shingles:
            counts.update(self.maps["shingle"].get(g, ()))
        for sid, shared in counts.items():
            denominator = min(len(shingles), self.sizes[sid])
            if shared >= 4 and 100 * shared >= 85 * denominator:
                matches[sid].add("shingle")
        return matches


def selected(reserve, intake):
    helper = runpy.run_path(str(Path(__file__).with_name("prepare-core-test-intake.py")))
    # Reuse full verification, including the earlier reserve disjointness checks.
    import contextlib
    import io
    from unittest.mock import patch
    with patch.object(sys, "argv", ["intake", "--reserve-dir", str(reserve),
                                    "--verify-existing", str(intake)]):
        with contextlib.redirect_stdout(io.StringIO()):
            helper["main"]()
    manifest = json.loads(intake.read_text(encoding="utf-8"))
    wanted = {r["id"]: r for r in manifest["samples"]}
    result = []
    for row in rows(reserve / "test-reserve.jsonl"):
        if row["id"] in wanted:
            result.append({**row, "sample_id": wanted[row["id"]]["sample_id"]})
    if len(result) != len(wanted) or len(result) != 600:
        raise ValueError("Intake mismatch")
    return result


def audit(samples, manifest_path):
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    if m.get("schema") != "tn-exposure-ledgers-1":
        raise ValueError("Unknown manifest schema")
    if not isinstance(m.get("missing"), list) or any(not isinstance(x, str) or not x for x in m["missing"]):
        raise ValueError("Explicit missing inventory required")
    index = Index(samples)
    reasons = defaultdict(set)
    findings = []
    ledgers = []
    seen = set()
    present_roles = set()
    for entry in m["ledgers"]:
        name, role = entry["id"], entry["role"]
        if not isinstance(name, str) or not name or name in seen or role not in ROLES:
            raise ValueError("Invalid ledger identity")
        seen.add(name)
        if not isinstance(entry.get("provenance"), str) or not entry["provenance"].strip():
            raise ValueError("Missing ledger provenance")
        path = (manifest_path.parent / entry["path"]).resolve()
        if not path.is_relative_to(manifest_path.parent.resolve()):
            raise ValueError("Ledger must be inside private manifest directory")
        if not re.fullmatch("[a-f0-9]{64}", entry["sha256"]) or sha(path) != entry["sha256"]:
            raise ValueError("Ledger hash mismatch")
        count = 0
        row_ids = set()
        provenance_counts = Counter()
        for row in rows(path):
            rid = row["id"]
            if not isinstance(rid, str) or not rid or rid in row_ids or not isinstance(row["text"], str):
                raise ValueError("Invalid exposure record")
            row_ids.add(rid)
            count += 1
            for kind in ("document", "group"):
                provenance_counts[kind] += bool(keys(row, kind))
            for sid, kinds in sorted(index.match(row).items()):
                for kind in kinds:
                    reasons[kind].add(sid)
                findings.append({"sample_id": sid, "ledger": name, "row_id": rid,
                                 "reasons": sorted(kinds)})
        if type(entry["records"]) is not int or count != entry["records"] or not count or sha(path) != entry["sha256"]:
            raise ValueError("Ledger count/hash mismatch or empty ledger")
        present_roles.add(role)
        ledgers.append({"id": name, "role": role, "sha256": entry["sha256"],
                        "records": count, "provenance_counts": dict(provenance_counts)})
    unmatched_roles = sorted(ROLES - present_roles)
    matched = set().union(*reasons.values())
    summary = {"status": "DIAGNOSTIC_ONLY_REVIEW_REQUIRED", "policy": POLICY,
               "sample_count": len(samples), "ledger_count": len(ledgers),
               "exposure_rows": sum(x["records"] for x in ledgers),
               "flagged_samples": len(matched),
               "unflagged_samples": len(samples) - len(matched),
               "reason_sample_counts": {k: len(reasons[k]) for k in sorted(index.maps)},
               "missing_role_count": len(unmatched_roles),
               "declared_missing_count": len(m["missing"]),
               "annotation_release_authorized": False}
    return {"summary": summary, "ledgers": ledgers, "missing_roles": unmatched_roles,
            "declared_missing": m["missing"], "findings": findings,
            "limitations": ["No evidence of complete source extraction from role coverage alone.",
                            "Whitespace tokenization is explicit; historical short-passage and semantic review remain pending.",
                            "Aliases require custodian mapping on exposure rows.",
                            "Masked skeleton comparison requires annotated TEST; not run here.",
                            "Unflagged does not mean independent or certified."]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reserve-dir", type=Path, required=True)
    p.add_argument("--intake", type=Path, required=True)
    p.add_argument("--ledgers", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    try:
        repo = Path(__file__).resolve().parents[1]
        private = a.intake.resolve().parent
        for path in (a.intake, a.ledgers, a.output):
            resolved = path.resolve()
            if resolved.is_relative_to(repo) or not resolved.is_relative_to(private):
                raise ValueError("Custodian paths must be under private intake directory, outside repository")
        if a.output.exists():
            raise ValueError("Refuse to overwrite report")
        samples = selected(a.reserve_dir, a.intake)
        result = audit(samples, a.ledgers)
        result["intake_sha256"] = sha(a.intake)
        result["ledger_manifest_sha256"] = sha(a.ledgers)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(a.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(json.dumps(result["summary"], sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        # No raw text, paths, record IDs or exception payloads on stdout/stderr.
        print(json.dumps({"status": "AUDIT_FAILED", "error_type": type(exc).__name__}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
