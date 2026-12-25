"""Explicit DIGIT readings, without automatic class recognition."""
import argparse
import json
from nemo_text_processing.text_normalization.uk.taggers.digit_sequence import (
    read_digit_sequence, GroupingStrategy, GroupingDirection,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--strategy", choices=[s.value for s in GroupingStrategy])
    parser.add_argument("--group-size", type=int)
    parser.add_argument("--direction", choices=[d.value for d in GroupingDirection],
                        default=GroupingDirection.LEFT_TO_RIGHT.value)
    parser.add_argument("--custom-groups", type=int, nargs="+")
    args = parser.parse_args()
    result = read_digit_sequence(args.text, strategy=args.strategy,
                                 group_size=args.group_size, direction=args.direction,
                                 custom_groups=args.custom_groups)
    print(json.dumps({"input": args.text, "output": result,
                      "strategy": args.strategy or "DIGIT_BY_DIGIT"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
