"""Frozen pretrained encoder + logistic head, compared to saved LM-07 audit.

No encoder fine-tuning, no WFST construction, no independent TEST use.
Same synthetic splits, gold decisions and candidate masks as LM-07.
"""
import argparse
from collections import defaultdict, Counter
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter

from generate_context_dev import ROOT, validate
from context_classifier import features, choose, summarize, SHAPE_LABELS, LABELS


def marked_input(record, mode):
    if mode not in ("original", "masked"):
        raise ValueError("Unsupported input mode")
    start = len(record["text"][:record["start"]] + " [SPAN] ")
    surface = record["surface"] if mode == "original" else record["shape"]
    return features(record, mode), start, start + len(surface)


def token_indices(offsets, attention, special, start, end):
    if not (len(offsets) == len(attention) == len(special)):
        raise ValueError("Inconsistent tokenizer output")
    valid = [i for i, ((a,b), active, sp) in enumerate(zip(offsets, attention, special))
             if active and not sp and b > a]
    target = [i for i in valid if offsets[i][0] < end and offsets[i][1] > start]
    if not valid or not target:
        raise ValueError("No target token in encoder input")
    return valid, target


def group_metrics(rows, records):
    family, contrast = defaultdict(list), defaultdict(list)
    for row in rows:
        r = records[row["id"]]
        good = row["prediction"] == r["decision"]
        family[r["family"]].append(good)
        contrast[r["contrast_group"]].append(good)
    def summarize_groups(groups):
        n = len(groups)
        return {"groups": n, "all_correct": sum(all(v) for v in groups.values()),
                "macro_accuracy": sum(sum(v)/len(v) for v in groups.values())/n if n else None,
                "exact_group_accuracy": sum(all(v) for v in groups.values())/n if n else None,
                "details": [{"group": k, "correct": sum(v), "total": len(v)}
                            for k,v in sorted(groups.items())]}
    return {"families": summarize_groups(family), "contrast_groups": summarize_groups(contrast)}


def read_baseline(report, rows, digest):
    if report["scope"] != "SYNTHETIC_DEV_NOT_INDEPENDENT_TEST" or report["dataset_sha256"] != digest:
        raise ValueError("Baseline and fixture differ")
    if report["split_counts"] != dict(Counter(r["split"] for r in rows)):
        raise ValueError("Split counts differ")
    masks, metrics = {}, {}
    for split in ("calibration", "validation"):
        records = {r["id"]: r for r in rows if r["split"] == split}
        metrics[split] = {}
        for mode in ("shape", "original", "masked"):
            data = report["modes"][mode]["splits"][split]
            audited = data.get("wfst_rows")
            if not audited or len(audited) != len(records) or {r["id"] for r in audited} != set(records):
                raise ValueError("Complete LM-07 WFST audit required")
            for row in audited:
                r = records[row["id"]]
                allowed = tuple(sorted(row["permitted"]))
                if (row["gold"] != r["decision"] or row["family"] != r["family"] or
                        "KEEP" not in allowed or len(set(allowed)) != len(allowed) or
                        not set(allowed) <= set(SHAPE_LABELS[r["shape"]]) or
                        row["prediction"] not in allowed):
                    raise ValueError("Invalid baseline audit row")
                if masks.setdefault(row["id"], allowed) != allowed:
                    raise ValueError("WFST masks differ across baseline modes")
            recomputed = summarize(audited)
            if recomputed != data["wfst_constrained"]:
                raise ValueError("Baseline metrics differ from recorded predictions")
            metrics[split][mode] = {"metrics": recomputed,
                                    "group_metrics": group_metrics(audited, records)}
    return masks, metrics


class Encoder:
    def __init__(self, name, revision, device, batch_size, max_tokens, local_files_only):
        import torch
        from transformers import AutoTokenizer, AutoModel
        self.torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
        self.device = device
        self.batch_size = batch_size
        self.max_tokens = max_tokens
        start = perf_counter()
        kwargs = dict(revision=revision, local_files_only=local_files_only, trust_remote_code=False)
        self.tokenizer = AutoTokenizer.from_pretrained(name, use_fast=True, **kwargs)
        if not self.tokenizer.is_fast:
            raise ValueError("Fast tokenizer required for absolute offsets")
        # MLM checkpoints do not contain the optional BERT-style pooler.
        # We pool last_hidden_state ourselves; do not create unused weights.
        self.model = AutoModel.from_pretrained(
            name, add_pooling_layer=False, **kwargs
        ).to(device).eval()
        self.model.requires_grad_(False)
        self.revision = getattr(self.model.config, "_commit_hash", None) or revision
        self.parameters = sum(p.numel() for p in self.model.parameters())
        self.load_seconds = perf_counter()-start

    @classmethod
    def from_mlm(cls, mlm, *, batch_size=16, max_tokens=128):
        """Borrow the pretrained XLM-R backbone; never call the MLM head.

        The owner remains LocalMLM. This view shares both tokenizer and
        parameter objects. Keep the original encode/pooling implementation.
        """
        start = perf_counter()
        if not 1 <= batch_size <= 64 or not 8 <= max_tokens <= 512:
            raise ValueError("Invalid shared encoder budget")
        if mlm.model.config.model_type != "xlm-roberta":
            raise ValueError("Shared encoder requires XLM-RoBERTa")
        backbone = mlm.model.base_model
        if backbone is mlm.model or getattr(backbone, "pooler", None) is not None:
            raise ValueError("Expected a pooler-free MLM backbone")
        if not mlm.tokenizer.is_fast:
            raise ValueError("Fast tokenizer required for absolute offsets")
        self = cls.__new__(cls)
        self.torch = mlm.torch
        self.device = mlm.device
        self.batch_size = batch_size
        self.max_tokens = max_tokens
        self.tokenizer = mlm.tokenizer
        self.model = backbone.eval()
        self.model.requires_grad_(False)
        self.revision = mlm.revision
        self.parameters = sum(p.numel() for p in self.model.parameters())
        self.load_seconds = perf_counter() - start
        return self

    def encode(self, records, mode):
        import numpy as np
        torch = self.torch
        vectors = {"sentence_mean": [], "span_mean": []}
        token_counts = []
        with torch.inference_mode():
            for begin in range(0, len(records), self.batch_size):
                items = [marked_input(r, mode) for r in records[begin:begin+self.batch_size]]
                batch = self.tokenizer([x[0] for x in items], padding=True, truncation=False,
                    return_tensors="pt", return_offsets_mapping=True, return_special_tokens_mask=True)
                offsets = batch.pop("offset_mapping").tolist()
                special = batch.pop("special_tokens_mask").tolist()
                attention = batch["attention_mask"].tolist()
                if batch["input_ids"].shape[1] > min(self.max_tokens, self.tokenizer.model_max_length):
                    raise ValueError("Token budget exceeded; no silent truncation")
                indices = [token_indices(offsets[i], attention[i], special[i], start, end)
                           for i, (_,start,end) in enumerate(items)]
                hidden = self.model(**{k:v.to(self.device) for k,v in batch.items()}).last_hidden_state.float()
                for i, (valid, target) in enumerate(indices):
                    # Contextualized target states still attend to the sentence.
                    for name, ix in (("sentence_mean", valid), ("span_mean", target)):
                        vec = hidden[i, torch.tensor(ix, device=self.device)].mean(dim=0)
                        vectors[name].append(vec.cpu().numpy())
                    token_counts.append({"sentence": len(valid), "span": len(target)})
        return {k: np.stack(v) for k,v in vectors.items()}, token_counts


def replay(records, scores, masks, margin):
    result = []
    for r, score in zip(records, scores, strict=True):
        permitted = masks[r["id"]]
        if not set(permitted) <= set(score) or not all(math.isfinite(x) for x in score.values()):
            raise ValueError("Missing/nonfinite classifier scores")
        prediction, gap = choose(score, permitted, margin)
        result.append({"id":r["id"], "family":r["family"], "gold":r["decision"],
                       "prediction":prediction, "margin":gap, "permitted":permitted})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT/"outputs/context-dev-v0.1.jsonl")
    p.add_argument("--baseline", type=Path, default=ROOT/"outputs/context-classifier.json")
    p.add_argument("--output", type=Path, default=ROOT/"outputs/context-encoder.json")
    p.add_argument("--model", default="ukr-models/xlm-roberta-base-uk")
    p.add_argument("--model-revision")
    p.add_argument("--device", choices=("auto","cpu","mps","cuda"), default="auto")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--max-tokens", type=int, default=128)
    p.add_argument("--local-files-only", action="store_true")
    a = p.parse_args()
    if not 1 <= a.batch_size <= 64 or not 8 <= a.max_tokens <= 512:
        p.error("batch-size must be 1..64; max-tokens 8..512")
    import numpy as np
    import sklearn
    import torch
    import transformers
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from run_tests import revision
    rows = validate([json.loads(l) for l in a.input.read_text(encoding="utf-8").splitlines() if l.strip()])
    canonical = "".join(json.dumps(r,ensure_ascii=False,sort_keys=True)+"\n" for r in rows).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    baseline = json.loads(a.baseline.read_text(encoding="utf-8"))
    masks, reference = read_baseline(baseline, rows, digest)
    splits = {s: [i for i,r in enumerate(rows) if r["split"] == s] for s in ("train","calibration","validation")}
    train = [rows[i] for i in splits["train"]]
    if set(r["decision"] for r in train) != set(LABELS):
        p.error("Missing training labels")
    model = Encoder(a.model,a.model_revision,a.device,a.batch_size,a.max_tokens,a.local_files_only)
    report = {"scope":"FROZEN_ENCODER_SYNTHETIC_DEV_ONLY","revision":revision(ROOT),
              "model":a.model,"model_revision":model.revision,"parameters":model.parameters,
              "device":model.device,"torch":torch.__version__,"transformers":transformers.__version__,
              "sklearn":sklearn.__version__,"dataset_sha256":digest,"split_counts":baseline["split_counts"],
              "baseline_sha256":hashlib.sha256(a.baseline.read_bytes()).hexdigest(),
              "mask_source":"recorded LM-07 WFST audit","batch_size":a.batch_size,
              "max_tokens":a.max_tokens,"load_seconds":model.load_seconds,
              "reference":reference,"modes":{},"embedding_preparation":{}}
    for mode in ("original","masked"):
        start = perf_counter()
        vectors, counts = model.encode(rows,mode)
        report["embedding_preparation"][mode] = {
            "seconds":perf_counter()-start,"records":len(rows),
            "mean_sentence_tokens":sum(c["sentence"] for c in counts)/len(counts),
            "mean_span_tokens":sum(c["span"] for c in counts)/len(counts)}
        for pool, x in vectors.items():
            if not np.isfinite(x).all():
                raise ValueError("Nonfinite encoder embeddings")
            start = perf_counter()
            # Standardization and head parameters fitted exclusively on TRAIN.
            head = make_pipeline(StandardScaler(),
                    LogisticRegression(max_iter=1000,class_weight="balanced",random_state=42))
            head.fit(x[splits["train"]],[r["decision"] for r in train])
            result = {"fit_seconds":perf_counter()-start,"dimension":x.shape[1],"splits":{}}
            for split in ("calibration","validation"):
                group = [rows[i] for i in splits[split]]
                start = perf_counter()
                logp = head.predict_log_proba(x[splits[split]])
                elapsed = perf_counter()-start
                scores = [dict(zip(head.classes_,map(float,v))) for v in logp]
                predicted = replay(group,scores,masks,0)
                lookup = {r["id"]:r for r in group}
                result["splits"][split] = {
                    "head_prediction_seconds":elapsed, "metrics":summarize(predicted),
                    "group_metrics":group_metrics(predicted,lookup),"rows":predicted,
                    "score_rows":[{"id":r["id"],"scores":s} for r,s in zip(group,scores)],
                    "margin_sweep":[{"margin":t,"metrics":summarize(replay(group,scores,masks,t))}
                                    for t in (0,.25,.5,1,2)]}
            report["modes"][mode+"_"+pool] = result
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    for name,v in report["modes"].items():
        print(name,v["splits"]["validation"]["metrics"]["decision_accuracy"])
    print(a.output)


if __name__ == "__main__":
    main()
