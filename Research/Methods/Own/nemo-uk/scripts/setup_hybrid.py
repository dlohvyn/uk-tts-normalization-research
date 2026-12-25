"""Provision the pinned hybrid assets or test the installed providers offline."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path

from uk_tn_runtime.semantic_head import MODEL, MODEL_REV, load

ROOT = Path(__file__).resolve().parents[1]
HEAD = ROOT / ".cache/semantic-head-v2.json"


def verify(path, expected):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Checksum mismatch at {path}. Preserve local changes before reinstalling.")


def prepare(check):
    from huggingface_hub import hf_hub_download, try_to_load_from_cache

    manifest = json.loads((ROOT / "models/hybrid.json").read_text())
    if (manifest["model"], manifest["revision"]) != (MODEL, MODEL_REV):
        raise ValueError("Hybrid manifest and runtime revisions differ")
    source = ROOT / "models" / HEAD.name
    verify(source, manifest["head"])
    if not check and not HEAD.exists():
        HEAD.parent.mkdir(exist_ok=True)
        with HEAD.open("xb") as out:
            out.write(source.read_bytes())
    verify(HEAD, manifest["head"])
    load(HEAD)
    for name, expected in manifest["files"].items():
        path = try_to_load_from_cache(MODEL, name, revision=MODEL_REV)
        if not isinstance(path, str):
            if check:
                raise FileNotFoundError(f"Missing {name}. Run ./setup.sh --hybrid")
            path = hf_hub_download(MODEL, name, revision=MODEL_REV)
        verify(Path(path), expected)
    print(f"Verified {MODEL}@{MODEL_REV} and {HEAD}")


def smoke_test():
    from uk_tn_runtime.config import RuntimeConfig
    from uk_tn_runtime.providers import LocalProviders

    providers = LocalProviders(RuntimeConfig(mode="hybrid_spacy_pll", device="cpu",
                                             semantic_head_path=str(HEAD), local_files_only=True))
    scores = providers.semantic(dict(text="Я маю 2 книжки.", start=6, end=7, surface="2"))
    text = "Я маю дві книжки."
    score = providers.score(text, 6, 9)
    tokens = providers.parse(text)
    if not tokens or not math.isfinite(score.pll) or len(scores) != 8 or not all(
            math.isfinite(v) for v in scores.values()):
        raise RuntimeError("Invalid hybrid provider output")
    print("Offline CPU check passed for semantic classification, masked scoring and spaCy")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify locally without provisioning")
    args = parser.parse_args()
    if args.check:
        os.environ["HF_HUB_OFFLINE"] = "1"
    prepare(args.check)
    if args.check:
        smoke_test()
