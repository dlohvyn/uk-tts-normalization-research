"""Explicit numeric class and input format; Ukrainian verbalization."""
import argparse
import json
from nemo_text_processing.text_normalization.uk.taggers.number_formats import LOCALES, read_number

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text")
    parser.add_argument("--class", dest="kind", choices=("cardinal", "decimal", "ordinal"), required=True)
    parser.add_argument("--format-locale", choices=LOCALES, default="uk-UA")
    parser.add_argument("--form", default="m_nom", help="Explicit ordinal form")
    parser.add_argument("--roman", action="store_true")
    args = parser.parse_args()
    print(json.dumps({"input": args.text, "class": args.kind, "format_locale": args.format_locale,
                      "output": read_number(args.text, kind=args.kind, format_locale=args.format_locale,
                                            form=args.form, roman=args.roman)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
