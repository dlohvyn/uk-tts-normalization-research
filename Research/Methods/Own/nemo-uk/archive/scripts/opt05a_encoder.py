"""OPT-05A: same frozen semantic encoder, omit unused span pooling."""
from time import perf_counter


def encoder_type():
    from uk_tn_runtime.encoder import Encoder, marked_input, token_indices

    def sentence_only(self, records, mode):
        import numpy as np
        torch = self.torch
        vectors = {"sentence_mean": []}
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
                    vec = hidden[i, torch.tensor(valid, device=self.device)].mean(dim=0)
                    vectors["sentence_mean"].append(vec.cpu().numpy())
                    token_counts.append({"sentence": len(valid), "span": len(target)})
        return {k: np.stack(v) for k,v in vectors.items()}, token_counts

    return Encoder, sentence_only


class PoolObserver:
    """Identical wrapper for baseline and candidate, no extra synchronization."""
    def __init__(self, fn, *, reduced):
        self.fn = fn
        self.reduced = reduced
        self.calls = self.records = self.pooled_vectors = 0
        self.seconds = 0.

    def __call__(self, encoder, records, mode):
        self.calls += 1
        started = perf_counter()
        try:
            result = self.fn(encoder, records, mode)
        finally:
            self.seconds += perf_counter()-started
        self.records += len(records)
        self.pooled_vectors += len(records) * (1 if self.reduced else 2)
        return result

    def stats(self):
        return {"calls":self.calls,"records":self.records,
                "pooled_vectors":self.pooled_vectors,"seconds":self.seconds}
