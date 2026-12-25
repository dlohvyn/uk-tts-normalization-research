"""Explicit DATE reading; format locale is not the verbalization locale."""
import argparse
import json
from nemo_text_processing.text_normalization.uk.taggers.date_extended import LOCALES, read_date

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--format-locale", choices=LOCALES, default="uk-UA")
    args = parser.parse_args()
    print(json.dumps({"input": args.text, "format_locale": args.format_locale,
                      "verbalization_locale": "uk-UA",
                      "output": read_date(args.text, format_locale=args.format_locale)},
                     ensure_ascii=False))

if __name__ == "__main__":
    main()
