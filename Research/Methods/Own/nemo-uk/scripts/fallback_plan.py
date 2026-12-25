"""Export closed-set requests for a future batch resolver; no network calls."""
import argparse
from dataclasses import asdict
import json
from nemo_text_processing.text_normalization.uk.contextual_selection import (
    normalize_contextual, resolve_fallback,
)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("text")
    p.add_argument("--format-locale", choices=("uk-UA", "en-GB", "en-US"))
    p.add_argument("--cache-dir")
    p.add_argument("--max-requests", type=int, default=32)
    p.add_argument("--max-options", type=int, default=64)
    a = p.parse_args()
    analysis, selection = normalize_contextual(a.text, format_locale=a.format_locale,
                                              cache_dir=a.cache_dir)
    outcome = resolve_fallback(analysis, selection, max_requests=a.max_requests,
                               max_options=a.max_options)
    print(json.dumps(asdict(outcome), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
