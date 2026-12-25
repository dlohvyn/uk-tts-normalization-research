"""Analyze ambiguous spans and optionally reconstruct explicit choices."""
import argparse
from dataclasses import asdict
import json
from nemo_text_processing.text_normalization.uk.hypothesis_analysis import analyze_sentence
from nemo_text_processing.text_normalization.uk.reconstruction import Choice, reconstruct


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("text")
    p.add_argument("--profile", choices=("strict", "simplify", "expand"), default="strict")
    p.add_argument("--format-locale", choices=("uk-UA", "en-GB", "en-US"))
    p.add_argument("--cache-dir")
    p.add_argument("--max-paths", type=int, default=8)
    p.add_argument("--cost-delta", type=float, default=2.0)
    p.add_argument("--max-probes", type=int, default=32)
    p.add_argument("--max-candidates", type=int, default=8)
    p.add_argument("--select", action="append", default=[], metavar="ALT:CANDIDATE")
    a = p.parse_args()
    result = analyze_sentence(a.text, profile=a.profile, format_locale=a.format_locale,
                              cache_dir=a.cache_dir, max_paths=a.max_paths,
                              cost_delta=a.cost_delta, max_probes=a.max_probes,
                              max_candidates=a.max_candidates)
    output = asdict(result)
    if a.select:
        try:
            choices = [Choice(*map(int, value.split(":"))) for value in a.select]
            output["reconstructed"] = reconstruct(result, choices)
        except (TypeError, ValueError) as exc:
            p.error(str(exc))
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
