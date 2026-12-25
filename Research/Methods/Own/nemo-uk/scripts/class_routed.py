"""Inspect the experimental class-routed backend and explicit hypotheses."""
import argparse
from dataclasses import asdict
import json
from nemo_text_processing.text_normalization.uk.class_routed import routed_candidates, probe_span

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("text")
    p.add_argument("--profile", choices=("legacy", "strict", "simplify", "expand"), default="strict")
    p.add_argument("--format-locale", choices=("uk-UA", "en-GB", "en-US"))
    p.add_argument("--cache-dir")
    p.add_argument("--max-candidates", type=int, default=8)
    p.add_argument("--probe", nargs="+", help="Explicit class names, lowercase; entire input")
    a = p.parse_args()
    options = dict(profile=a.profile, cache_dir=a.cache_dir,
                   format_locale=a.format_locale, max_candidates=a.max_candidates)
    result = ([asdict(h) for h in probe_span(a.text, 0, len(a.text), a.probe, **options)]
              if a.probe else asdict(routed_candidates(a.text, **options)))
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
