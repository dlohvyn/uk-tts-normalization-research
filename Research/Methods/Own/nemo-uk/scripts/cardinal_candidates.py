"""Inspect isolated cardinal WFST candidates from the command line."""
import argparse
from dataclasses import asdict
import json

from nemo_text_processing.text_normalization.uk.candidates import generate_cardinal_candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", help="One complete integer expression")
    parser.add_argument("--max-candidates", type=int, default=32)
    args = parser.parse_args()
    candidates = generate_cardinal_candidates(args.text, args.max_candidates)
    print(json.dumps([asdict(c) for c in candidates], ensure_ascii=False, indent=2))
    return 0 if candidates else 1


if __name__ == "__main__":
    raise SystemExit(main())
