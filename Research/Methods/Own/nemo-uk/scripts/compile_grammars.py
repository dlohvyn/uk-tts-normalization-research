"""Precompile a sentence WFST profile into reusable FAR artifacts."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform
from time import perf_counter

from nemo_text_processing.text_normalization.uk.graph_utils import fingerprint
from nemo_text_processing.text_normalization.uk.reading_policy import ReadingProfile
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    prepare_sentence_graphs, generate_sentence_candidates, _classifier_profile,
)
from run_tests import ROOT, revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=[p.value for p in ReadingProfile], default="strict")
    parser.add_argument("--cache-dir", type=Path, required=True)
    args = parser.parse_args()
    profile = ReadingProfile(args.profile)
    directory = args.cache_dir.expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    ident = fingerprint()
    keys = ("raw_classifier_" + _classifier_profile(profile).value,
            "candidate_verbalizer_" + profile.value)
    files = [directory / f"uk_tn_{key}_{ident}.far" for key in keys]
    preexisted = [p.is_file() for p in files]
    start = perf_counter()
    classifier, verbalizer = prepare_sentence_graphs(profile, cache_dir=directory)
    prepare_s = perf_counter() - start
    sample = "Маса 2½ кг, ціна 1,50 грн."
    candidates = generate_sentence_candidates(sample, 1, profile=profile, cache_dir=directory)
    report = {
        "profile": profile.value, "fingerprint": ident,
        "revision": revision(ROOT), "upstream_revision": revision(ROOT / "NeMo-text-processing"),
        "python": platform.python_version(), "platform": platform.platform(),
        "pynini": version("pynini"), "nemo": version("nemo-text-processing"),
        "utc": datetime.now(timezone.utc).isoformat(), "prepare_s": prepare_s,
        "files": [{"name": p.name, "size_bytes": p.stat().st_size,
                   "preexisted": existed, "states": graph.num_states()}
                  for p, existed, graph in zip(files, preexisted, (classifier, verbalizer))],
        "smoke_input": sample, "smoke_output": candidates[0].text,
    }
    target = directory / f"manifest-{profile.value}-{ident}.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Profile: {profile.value}; preparation: {prepare_s:.3f}s")
    print(f"Manifest: {target}")


if __name__ == "__main__":
    main()
