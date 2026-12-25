"""Inspect contextual decisions, abstentions and reconstructed text."""
import argparse
from collections import Counter
from dataclasses import asdict
import json
from nemo_text_processing.text_normalization.uk.contextual_selection import normalize_contextual


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("text")
    p.add_argument("--profile", default="strict", choices=("strict", "simplify", "expand"))
    p.add_argument("--format-locale", choices=("uk-UA", "en-GB", "en-US"))
    p.add_argument("--cache-dir")
    p.add_argument("--max-paths", type=int, default=8)
    p.add_argument("--max-probes", type=int, default=32)
    p.add_argument("--max-candidates", type=int, default=8)
    p.add_argument("--show-analysis", action="store_true")
    a = p.parse_args()
    analysis, selection = normalize_contextual(
        a.text, profile=a.profile, format_locale=a.format_locale,
        cache_dir=a.cache_dir, max_paths=a.max_paths, max_probes=a.max_probes,
        max_candidates=a.max_candidates)
    result = asdict(selection)
    result["input"] = a.text
    result["counts"] = dict(Counter(d.status for d in selection.decisions))
    result["limits"] = {"path_limit_reached": analysis.path_limit_reached,
                        "probe_limit_reached": analysis.probe_limit_reached}
    if a.show_analysis:
        result["analysis"] = asdict(analysis)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
