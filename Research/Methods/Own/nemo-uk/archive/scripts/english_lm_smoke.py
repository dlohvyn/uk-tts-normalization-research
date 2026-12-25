"""Small English smoke reproduction using the installed upstream implementation."""
import argparse
import sys
import json
from pathlib import Path
import subprocess
from time import perf_counter
import re

# Shared tools remain in the active repository.
sys.path.insert(1, str(Path(__file__).resolve().parents[2] / "scripts"))
from run_tests import ROOT, revision


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir", default=".cache/english-lm")
    p.add_argument("--output", type=Path, default=ROOT / "outputs" / "lm-english-smoke.json")
    p.add_argument("--model", default="bert-base-uncased")
    a = p.parse_args()
    from nemo_text_processing.hybrid.mlm_scorer import MLMScorer
    from nemo_text_processing.hybrid.model_utils import get_masked_score
    from nemo_text_processing.text_normalization.normalize_with_audio import NormalizerWithAudio
    start = perf_counter()
    normalizer = NormalizerWithAudio(input_case="cased", lang="en", lm=True, cache_dir=a.cache_dir)
    model = MLMScorer(model_name=a.model, device="cpu")
    prepare = perf_counter()-start
    rows = []
    for raw in ("St. Patrick's Day", "I live on Main St.", "I have 123 books.", "The time is 2:30."):
        candidates, weights = normalizer.normalize(raw, n_tagged=100, punct_post_process=False)
        pairs = list(zip(candidates, weights))
        minimum = min(float(w) for _, w in pairs)
        filtered = [(re.sub(r"<\s*(.+?)\s*>", r"< \1 >", text), float(w))
                    for text, w in pairs if float(w) < minimum + 0.2]
        import math
        scored = []
        for text, weight in filtered:
            cost = get_masked_score(text, model)
            scored.append({"text": text, "wfst_weight": weight,
                           "lm_cost": cost if math.isfinite(cost) else None})
        scored.sort(key=lambda r: (r["lm_cost"] is None, r["lm_cost"] or 0))
        rows.append({"input": raw, "generated": len(pairs), "retained": len(filtered), "ranking": scored})
    upstream = subprocess.check_output(["git", "-C", str(ROOT / "NeMo-text-processing"), "rev-parse", "HEAD"], text=True).strip()
    report = {"scope": "ENGLISH_SMOKE_NOT_ENGCONF_REPRODUCTION", "revision": revision(ROOT),
              "upstream_revision": upstream, "model": a.model, "device": "cpu",
              "model_revision": getattr(model.model.config, "_commit_hash", None),
              "prepare_seconds": prepare, "rows": rows}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(a.output)


if __name__ == "__main__":
    main()
