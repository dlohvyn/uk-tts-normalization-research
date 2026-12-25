"""Find historical generator payload directories by pinned qualification manifests."""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
B = runpy.run_path(str(ROOT / "scripts/export-final-test-exposure.py"))
sha = B["sha"]
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", "tn-test-private"}


def locate(roots, specs):
    by_hash = {hashes["manifest.json"]: label for label, (hashes, _) in specs.items()}
    if len(by_hash) != len(specs):
        raise ValueError("Ambiguous manifest hashes")
    found = []
    scanned = 0
    seen = set()
    errors = 0
    def onerror(_):
        nonlocal errors
        errors += 1
    for root in roots:
        for directory, subdirs, files in os.walk(root, followlinks=False, onerror=onerror):
            subdirs[:] = [d for d in subdirs if d not in SKIP
                          and "test-reserve" not in d.casefold()
                          and not (Path(directory) / d).is_symlink()]
            if "manifest.json" not in files:
                continue
            folder = Path(directory).resolve()
            path = folder / "manifest.json"
            if path.is_symlink() or folder in seen:
                continue
            seen.add(folder)
            try:
                if path.stat().st_size > 10 * 1024 * 1024:
                    continue
                scanned += 1
                label = by_hash.get(sha(path))
                if not label:
                    continue
                try:
                    B["scale_sources"](specs, [folder])
                    status = "VERIFIED_PAYLOAD"
                except (OSError, ValueError, KeyError):
                    status = "MANIFEST_MATCH_PAYLOAD_MISSING_OR_CHANGED"
                found.append({"run": label, "directory": str(folder), "status": status})
            except OSError:
                errors += 1
    return {"status": "HISTORICAL_SCALE_SEARCH_ONLY", "manifests_scanned": scanned,
            "filesystem_errors": errors, "matches": sorted(found, key=lambda r: (r["run"], r["directory"])),
            "verified_runs": sorted({r["run"] for r in found if r["status"] == "VERIFIED_PAYLOAD"}),
            "unverified_runs": sorted(set(specs) - {r["run"] for r in found if r["status"] == "VERIFIED_PAYLOAD"}),
            "annotation_release_authorized": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dissertation-root", type=Path, required=True)
    p.add_argument("--neural-root", type=Path, required=True)
    p.add_argument("--search-root", type=Path, action="append", required=True)
    a = p.parse_args()
    try:
        roots = [r.resolve() for r in a.search_root]
        if any(not r.is_dir() or r == Path("/") or r == Path.home().resolve()
               or "tn-test-private" in r.parts or "test-reserve" in str(r).casefold() for r in roots):
            raise ValueError("Use specific research directories outside TEST custody")
        specs = B["scale_specs"](B["qualification"](a.neural_root.resolve(),
                                                   a.dissertation_root.resolve()))
        print(json.dumps(locate(roots, specs), sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "SCALE_SEARCH_FAILED", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
