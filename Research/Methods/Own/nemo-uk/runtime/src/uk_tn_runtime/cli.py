"""Normalize a single arbitrary sentence or a stream of lines."""
import argparse
from dataclasses import asdict, fields
import json
import sys

from .config import RuntimeConfig, MODES, OPTIMIZATION_PROFILES
from .runtime import HybridRuntime
from .selector import MORPHOLOGY_POLICIES
from .morphology import MORPHOLOGY_STRATEGIES


def build_parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("text",nargs="?")
    p.add_argument("--mode",choices=MODES,default="rules")
    p.add_argument("--optimization-profile",choices=OPTIMIZATION_PROFILES,default="h1",
                   help="h1 reference; h2d optimized; h2e optimized with candidate packing")
    p.add_argument("--cache-dir")
    p.add_argument("--format-locale",choices=("uk-UA","en-US","en-GB"))
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--allow-download", dest="local_files_only", action="store_false")
    p.add_argument("--json",action="store_true")
    p.add_argument("--semantic-head", dest="semantic_head_path", metavar="SEMANTIC_HEAD", help="Path to a compatible JSON semantic head")
    p.add_argument("--separate-backbone", dest="shared_backbone", action="store_false", help="Use independent encoder and MLM models for comparison")
    p.add_argument("--morphology-policy",choices=MORPHOLOGY_POLICIES)
    p.add_argument("--morphology-penalty",type=float,default=0.0)
    p.add_argument("--morphology-strategy",choices=MORPHOLOGY_STRATEGIES,default="dependency")
    p.add_argument("--semantic-margin",type=float,default=0.0)
    p.add_argument("--pll-margin",type=float,default=0.0)
    p.add_argument("--max-candidates",type=int,default=32)
    p.add_argument("--max-scored-spans",type=int,default=16)
    p.add_argument("--structural-protection",action="store_true")
    p.add_argument("--lexical-context",action="store_true",help="Experimental registry-backed lexical resolution")
    p.add_argument("--quantity-realization",action="store_true",help="Experimental quantity and textual date inflection")
    p.add_argument("--numeric-context",action="store_true",help="Experimental grouped cardinal, ordinal and fraction evidence")
    p.add_argument("--compound-composition",action="store_true",help="Experimental lossless duration composition")
    p.add_argument("--math-realization",action="store_true",help="Experimental whole-span mathematical readings")
    p.add_argument("--measure-realization",action="store_true",help="Experimental whole-span measurement readings")
    p.add_argument("--compound-quantities",action="store_true",help="Experimental whole-span amounts, durations and ranges")
    p.add_argument("--temporal-digit-context",action="store_true",help="Experimental local clock, duration and digit disambiguation")
    p.add_argument("--temporal-realization",action="store_true",help="Experimental feature-conditioned temporal readings")
    p.add_argument("--integer-evidence",action="store_true",help="Experimental source-only integer semantic cues")
    p.add_argument("--protect",action="append",default=[],metavar="START:END",
                   help="Explicit original-source character interval; single text argument only")
    return p


def runtime_config(args):
    """Only forward runtime settings. Text, locks and output format belong to the CLI."""
    options = vars(args)
    return RuntimeConfig(**{
        field.name: options[field.name] for field in fields(RuntimeConfig) if field.name in options
    })


def main():
    p = build_parser()
    a = p.parse_args()
    if a.protect and a.text is None:
        p.error("--protect requires a single text argument")
    locks=[]
    for interval in a.protect:
        try:
            start,end=map(int,interval.split(":"))
            if not 0<=start<end<=len(a.text):
                raise ValueError("Out of range")
            locks.append({"start":start,"end":end,"surface":a.text[start:end]})
        except ValueError:
            p.error("Invalid --protect interval")
    if a.mode.startswith("hybrid_") and not a.semantic_head_path:
        p.error("--semantic-head is required for hybrid modes")
    try:
        config = runtime_config(a)
    except ValueError as exc:
        p.error(str(exc))
    runtime=HybridRuntime(config)
    texts=[a.text] if a.text is not None else (line.rstrip("\r\n") for line in sys.stdin)
    for text in texts:
        r=runtime.normalize(text,format_locale=a.format_locale,protected_spans=locks)
        print(json.dumps(asdict(r),ensure_ascii=False,allow_nan=False) if a.json else r.text,flush=True)


if __name__=="__main__":
    main()
