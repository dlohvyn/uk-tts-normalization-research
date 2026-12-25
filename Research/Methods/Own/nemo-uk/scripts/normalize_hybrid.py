"""Normalize a single arbitrary sentence or a stream of lines."""
import argparse
from dataclasses import asdict
import json
import sys

from hybrid_runtime import HybridRuntime, RuntimeConfig, MODES


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("text",nargs="?")
    p.add_argument("--mode",choices=MODES,default="rules")
    p.add_argument("--cache-dir")
    p.add_argument("--format-locale",choices=("uk-UA","en-US","en-GB"))
    p.add_argument("--device",choices=("auto","cpu","mps","cuda"),default="auto")
    p.add_argument("--allow-download",action="store_true")
    p.add_argument("--json",action="store_true")
    p.add_argument("--semantic-head",help="Path to a compatible JSON semantic head")
    p.add_argument("--shared-backbone",action="store_true",help="Reuse the MLM backbone for semantic embeddings")
    a=p.parse_args()
    runtime=HybridRuntime(RuntimeConfig(mode=a.mode,cache_dir=a.cache_dir,
        device=a.device,local_files_only=not a.allow_download,semantic_head_path=a.semantic_head,shared_backbone=a.shared_backbone))
    texts=[a.text] if a.text is not None else (line.rstrip("\r\n") for line in sys.stdin)
    for text in texts:
        r=runtime.normalize(text,format_locale=a.format_locale)
        print(json.dumps(asdict(r),ensure_ascii=False,allow_nan=False) if a.json else r.text,flush=True)


if __name__=="__main__":
    main()
