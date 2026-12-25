"""Inspect full-sentence WFST candidates without a contextual ranker."""
import argparse
from dataclasses import asdict
import json

from nemo_text_processing.text_normalization.uk.taggers.date_extended import LOCALES
from nemo_text_processing.text_normalization.uk.reading_policy import ReadingProfile, describe_profile
from nemo_text_processing.text_normalization.uk.sentence_candidates import (
    classify_sentence, generate_sentence_candidates,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--max-candidates", type=int, default=32)
    parser.add_argument("--show-tags", action="store_true")
    parser.add_argument("--cache-dir", help="Optional profile-specific FAR directory")
    parser.add_argument("--format-locale", choices=LOCALES, help="Explicit DATE and standalone numeric input format; output remains Ukrainian")
    parser.add_argument("--profile", choices=[p.value for p in ReadingProfile], default="strict")
    args = parser.parse_args()
    result = {"format_locale": args.format_locale, "policy": describe_profile(args.profile), "candidates": [asdict(c) for c in
                             generate_sentence_candidates(args.text, args.max_candidates, profile=args.profile, cache_dir=args.cache_dir, format_locale=args.format_locale)]}
    if args.show_tags:
        result["classification"] = classify_sentence(args.text, profile=args.profile, cache_dir=args.cache_dir, format_locale=args.format_locale)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
