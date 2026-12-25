"""Frozen encoder and shared MLM backbone view; no training dependencies."""
from time import perf_counter
from .semantic import features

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

    def encode(self, records, mode, *, sentence_only=False):
        import numpy as np
        torch = self.torch
        vectors = {"sentence_mean": []} if sentence_only else {"sentence_mean": [], "span_mean": []}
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
                    pools = (("sentence_mean", valid),) if sentence_only else (("sentence_mean", valid), ("span_mean", target))
                    for name, ix in pools:
                        vec = hidden[i, torch.tensor(ix, device=self.device)].mean(dim=0)
                        vectors[name].append(vec.cpu().numpy())
                    token_counts.append({"sentence": len(valid), "span": len(target)})
        return {k: np.stack(v) for k,v in vectors.items()}, token_counts
