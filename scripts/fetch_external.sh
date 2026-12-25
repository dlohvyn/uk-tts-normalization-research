#!/usr/bin/env bash
set -euo pipefail

# Clone and pin third-party open-source repositories listed in third_party_manifest.json.
# Usage:
#   ./scripts/fetch_external.sh --code-only   # Clone 8 lightweight GitHub code repos (default)
#   ./scripts/fetch_external.sh --all         # Clone all 12 repos including HF model_lfs repos

MODE="${1:---code-only}"
if [[ "$MODE" != "--code-only" && "$MODE" != "--all" ]]; then
  echo "Usage: $0 [--code-only | --all]" >&2
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST="$REPO_ROOT/third_party_manifest.json"

if [[ ! -f "$MANIFEST" ]]; then
  echo "ERROR: Manifest not found at $MANIFEST" >&2
  exit 1
fi

if [[ "$MODE" == "--all" ]] && ! command -v git-lfs >/dev/null 2>&1; then
  echo "WARNING: git-lfs is not installed. HuggingFace model repos will contain LFS pointer files only." >&2
  echo "         Install git-lfs (e.g., 'brew install git-lfs && git lfs install') to fetch binary weights." >&2
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"
if [[ -x "/opt/homebrew/bin/python3" ]]; then
  PYTHON_BIN="/opt/homebrew/bin/python3"
fi

"$PYTHON_BIN" - "$MANIFEST" "$REPO_ROOT" "$MODE" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

manifest_path = Path(sys.argv[1])
repo_root = Path(sys.argv[2])
mode = sys.argv[3]

manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
repos = manifest["repositories"]

selected = [
    item for item in repos
    if mode == "--all" or item.get("kind") == "code"
]

print(f"Fetching {len(selected)}/{len(repos)} pinned external repositories ({mode})...")

for item in selected:
    target = repo_root / item["target_path"]
    if target.exists() and any(target.iterdir()):
        print(f"  [skip]  {item['target_path']} (already populated)")
        continue
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"  [clone] {item['name']} -> {item['target_path']} @ {item['commit'][:10]}")
    subprocess.run(["git", "clone", item["url"], str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "checkout", "--detach", item["commit"]], check=True)

print("Done. See Research/Methods/External/models.lock.json for SHA-256 weight digests.")
PY
