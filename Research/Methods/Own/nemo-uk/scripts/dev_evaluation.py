"""Shared runners for paired hybrid and native WFST development experiments."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from .dev_metrics import SPLITS, metrics, reference, score
else:
    from dev_metrics import SPLITS, metrics, reference, score


# Each comparison enables one more pass on top of the preceding configuration.
HYBRID_STEPS = {
    "P13": ("P12", "compound_quantities"),
    "P21": ("P13", "measure_realization"),
    "P22": ("P21", "math_realization"),
}


def add_options(parser, *, native=False, identifiers=False):
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True, help="New directory for results")
    parser.add_argument("--cache-dir", type=Path)
    if native:
        parser.add_argument("--profile", choices=("legacy", "strict", "simplify", "expand"), default="strict")
    if not identifiers:
        parser.add_argument("--semantic-head", type=Path, required=not native,
                            help="Use local hybrid models with this semantic head")
        parser.add_argument("--threads", type=int, default=3)
        parser.add_argument("--limit", type=int, help="Optional per-split smoke-test limit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for step, (_, feature) in HYBRID_STEPS.items():
        add_options(modes.add_parser(step.lower(), help=feature.replace("_", " ")))
    for mode in ("expressions", "identifiers"):
        add_options(modes.add_parser(mode, help=f"native WFST {mode}"),
                    native=True, identifiers=mode == "identifiers")
    args = parser.parse_args()
    identifiers = args.mode == "identifiers"
    native = args.mode in ("expressions", "identifiers")
    if not identifiers:
        if args.threads < 1 or (args.limit is not None and args.limit < 1):
            parser.error("Threads and limit must be positive")
        if native and args.semantic_head and args.profile != "strict":
            parser.error("The P2.1/P2.2 hybrid comparison uses the strict profile")
    args.cache_dir = str(args.cache_dir) if args.cache_dir else None
    if native:
        run_wfst(args, identifiers=identifiers)
    else:
        run_hybrid(args, args.mode.upper())


def records(data, limit):
    seen = set()
    for line in data.decode("utf-8").splitlines():
        if limit is not None and len(seen) >= limit:
            break
        row = json.loads(line)
        if row["id"] in seen:
            raise ValueError("Duplicate record ID")
        seen.add(row["id"])
        yield row


def evaluate(args, summary, evaluate_split):
    """Hash complete input files even when the runner scores a limited sample."""
    args.output_dir.mkdir(parents=True, exist_ok=False)
    for split, filename in SPLITS.items():
        data = (args.dataset / filename).read_bytes()
        summary["input_sha256"][filename] = sha256(data).hexdigest()
        rows = records(data, getattr(args, "limit", None))
        with (args.output_dir / f"{split}-changes.jsonl").open("x", encoding="utf-8") as changes:
            summary["splits"][split] = evaluate_split(split, rows, changes)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def hybrid_pair(args, step):
    """Share one local provider stack between both settings, as in the original runs."""
    import torch
    from uk_tn_runtime import HybridRuntime, RuntimeConfig

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    baseline, feature = HYBRID_STEPS[step]
    config = RuntimeConfig(
        mode="hybrid_spacy_pll", device="cpu", local_files_only=True,
        semantic_head_path=str(args.semantic_head), cache_dir=args.cache_dir,
        optimization_profile="h2e", morphology_strategy="agreement", structural_protection=True,
        integer_evidence=True, temporal_realization=True, compound_composition=True,
        numeric_context=True, quantity_realization=True, lexical_context=True,
        temporal_digit_context=True, compound_quantities=step in ("P21", "P22"),
        measure_realization=step == "P22",
    )
    model = HybridRuntime(config)
    settings = {baseline: config, step: replace(config, **{feature: True})}

    def predict(text):
        outputs = {}
        for name, setting in settings.items():
            model.config = setting
            result = model.normalize(text, include_analysis=True)
            if any(t.get("reason") == "hybrid_provider_error" for t in result.trace):
                raise RuntimeError("Hybrid provider failure")
            outputs[name] = result.text
        return outputs

    return config, predict


def scored_rows(rows, predict, totals):
    for row in rows:
        text, spans = row["text"], row["spans"]
        gold = reference(text, spans)
        outputs = predict(text)
        scores = {m: score(text, spans, gold, outputs[m]) for m in totals}
        for method, result in scores.items():
            totals[method].update(result)
        yield row, gold, outputs, scores


def match_changes(a, b):
    return dict(exact_gain=int(not a["exact"] and b["exact"]),
                exact_loss=int(a["exact"] and not b["exact"]),
                accepted_loss=int(a["accepted"] and not b["accepted"]))


def run_hybrid(args, step):
    baseline, _ = HYBRID_STEPS[step]
    config, predict = hybrid_pair(args, step)
    summary = {f"config_{baseline}": asdict(config), "input_sha256": {}, "splits": {}}

    def evaluate_split(split, rows, changes):
        totals = {baseline: Counter(), step: Counter()}
        for row, gold, outputs, scores in scored_rows(rows, predict, totals):
            if outputs[baseline] == outputs[step]:
                continue
            a, b = scores[baseline], scores[step]
            change = dict(id=row["id"], text=row["text"], **outputs, reference=gold,
                          delta_words=b["word_edits"] - a["word_edits"],
                          delta_chars=b["char_edits"] - a["char_edits"],
                          **match_changes(a, b), negative_changed=a["negative"], keep_changed=a["keep"])
            print(json.dumps(change, ensure_ascii=False), file=changes)
        return {m: metrics(counts) for m, counts in totals.items()}

    evaluate(args, summary, evaluate_split)
    print(json.dumps(summary["splits"], ensure_ascii=False, indent=2))


def comparison(outputs, scores, baseline, target):
    a, b = scores[baseline], scores[target]
    changed = outputs[baseline] != outputs[target]
    return dict(changed=int(changed), **match_changes(a, b),
                word_regression=int(b["word_edits"] > a["word_edits"]),
                char_regression=int(b["char_edits"] > a["char_edits"]),
                negative_changed=int(a["negative"] and changed),
                keep_changed=int(a["keep"] and changed))


def run_wfst(args, *, identifiers):
    from nemo_text_processing.text_normalization.uk.sentence_candidates import normalize_sentence

    # P22 in the identifier report denotes native expressions. In the expression
    # report P22 denotes the optional hybrid, so preserve the two report schemas.
    hybrid = None
    if identifiers:
        summary = {"profile": args.profile, "input_sha256": {}, "splits": {}}
        variants = {"P22": dict(wfst_extensions=True),
                    "P23": dict(wfst_extensions=True, identifier_extensions=True)}
        target, baselines = "P23", ["P22"]
    else:
        if args.semantic_head:
            _, hybrid = hybrid_pair(args, "P22")
        summary = {"input_sha256": {}, "profile": args.profile, "hybrid": bool(hybrid), "splits": {}}
        variants = {"native": dict(wfst_extensions=False), "wfst": dict(wfst_extensions=True)}
        target, baselines = "wfst", ["native"]
        if hybrid:
            baselines.append("P22")

    methods = list(variants) + (["P21", "P22"] if hybrid else [])

    def predict(text):
        outputs = {m: normalize_sentence(text, profile=args.profile, cache_dir=args.cache_dir, **options)
                   for m, options in variants.items()}
        if hybrid:
            outputs.update(hybrid(text))
        return outputs

    def evaluate_split(split, rows, changes):
        totals = {m: Counter() for m in methods}
        strata = defaultdict(lambda: {m: Counter() for m in methods})
        counts = Counter()
        with (args.output_dir / f"{split}-predictions.jsonl").open("x", encoding="utf-8") as predictions:
            for row, gold, outputs, scores in scored_rows(rows, predict, totals):
                print(json.dumps(dict(id=row["id"], **outputs), ensure_ascii=False), file=predictions)
                kinds = sorted({s["class"] for s in row["spans"]}) or ["NEGATIVE"]
                for kind in kinds:
                    for method in methods:
                        strata[kind][method].update(scores[method])
                flags = {m: comparison(outputs, scores, m, target) for m in baselines}
                for method, values in flags.items():
                    prefix = "" if identifiers else method + "_"
                    counts.update({prefix + k: v for k, v in values.items()})
                if any(f["changed"] for f in flags.values()):
                    change = dict(id=row["id"], text=row["text"], classes=kinds,
                                  reference=gold, outputs=outputs)
                    if identifiers:
                        change["flags"] = flags["P22"]
                    else:
                        change["comparisons"] = flags
                    print(json.dumps(change, ensure_ascii=False), file=changes)
        result = dict(metrics={m: metrics(totals[m]) for m in methods}, changes=dict(counts),
                      sentence_class_metrics={k: {m: metrics(v[m]) for m in methods}
                                              for k, v in sorted(strata.items())})
        print(split, json.dumps(result["metrics"]), flush=True)
        return result

    evaluate(args, summary, evaluate_split)


if __name__ == "__main__":
    main()
