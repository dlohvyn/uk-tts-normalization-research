"""Explicit clock or elapsed-duration reading; no semantic guessing."""
import argparse
from dataclasses import asdict
import json

from nemo_text_processing.text_normalization.uk.taggers.time_extended import read_clock
from nemo_text_processing.text_normalization.uk.taggers.duration_positional import (
    FORMATS, positional_duration_candidates,
)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--interpretation", choices=("TIME", *FORMATS), required=True)
    parser.add_argument("--simplify", action="store_true")
    args = parser.parse_args()
    if args.interpretation == "TIME":
        if args.simplify:
            parser.error("TIME simplification is not implemented")
        candidates = [{"text": read_clock(args.text), "cost": 0.0}]
        kind = "TIME"
    else:
        candidates = [asdict(c) for c in positional_duration_candidates(
            args.text, duration_format=args.interpretation, simplify=args.simplify)]
        kind = "DURATION"
    print(json.dumps({"input": args.text, "class": kind, "interpretation": args.interpretation,
                      "simplify": args.simplify, "candidates": candidates}, ensure_ascii=False))

if __name__ == "__main__":
    main()
