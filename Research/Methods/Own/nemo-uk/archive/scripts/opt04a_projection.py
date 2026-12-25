"""OPT-04A experimental XLM-R projection; frozen H1 runtime is untouched.

Same per-candidate score algorithm as v1.0.0, with only the vocabulary
projection site changed. Integrate into the public runtime after qualification.
"""
from time import perf_counter


def verify_architecture(model):
    from transformers import XLMRobertaForMaskedLM
    from transformers.models.xlm_roberta.modeling_xlm_roberta import XLMRobertaLMHead
    if (type(model) is not XLMRobertaForMaskedLM or model.config.model_type != "xlm-roberta"
            or type(model.lm_head) is not XLMRobertaLMHead
            or model.base_model is not model.roberta or model.training or model.lm_head.training):
        raise ValueError("OPT-04A requires the standard evaluation-mode XLM-R MLM")


def masked_logits(model, inputs, rows, cols):
    hidden = model.roberta(**inputs, return_dict=True).last_hidden_state
    return model.lm_head(hidden[rows, cols, :])


def provider_type():
    from uk_tn_runtime.mlm import LocalMLM, aggregate_scores
    from uk_tn_runtime.runtime import LocalProviders, MODEL, MODEL_REV

    class MaskedPositionMLM(LocalMLM):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            verify_architecture(self.model)
            self.projected_positions = 0
            self.full_equivalent_positions = 0
            self.projected_logit_elements = 0
            self.full_equivalent_logit_elements = 0

        def score(self, text, start, end):
            if not 0 <= start < end <= len(text):
                raise ValueError("Invalid replacement span")
            t = self.tokenizer(text, return_tensors="pt", return_offsets_mapping=True,
                               return_special_tokens_mask=True, truncation=False)
            offsets = t.pop("offset_mapping")[0].tolist()
            special = t.pop("special_tokens_mask")[0].tolist()
            original = t["input_ids"][0]
            maximum = min(self.max_tokens, self.tokenizer.model_max_length)
            if len(original) > maximum:
                raise ValueError("Token budget exceeded")
            positions = [i for i, ((a, b), s) in enumerate(zip(offsets, special))
                         if not s and b > a]
            target = [j for j, i in enumerate(positions)
                      if offsets[i][0] < end and start < offsets[i][1]]
            if not target:
                raise ValueError("No subword overlaps replacement")
            if any(original[i].item() == self.tokenizer.mask_token_id for i in positions):
                raise ValueError("Literal mask in input")
            if any(original[positions[j]].item() == self.tokenizer.unk_token_id for j in target):
                raise ValueError("Unknown replacement subword")
            torch = self.torch
            values = []
            with torch.inference_mode():
                for begin in range(0, len(positions), self.batch_size):
                    chunk = positions[begin:begin+self.batch_size]
                    n = len(chunk)
                    rows = torch.arange(n, device=self.device)
                    cols = torch.tensor(chunk, device=self.device)
                    inputs = {k: v.repeat(n, 1).to(self.device) for k, v in t.items()}
                    truth = inputs["input_ids"][rows, cols].clone()
                    inputs["input_ids"][rows, cols] = self.tokenizer.mask_token_id
                    logits = masked_logits(self.model, inputs, rows, cols).float()
                    self.projected_positions += n
                    self.full_equivalent_positions += n * int(inputs["input_ids"].shape[1])
                    self.projected_logit_elements += int(logits.numel())
                    self.full_equivalent_logit_elements += int(logits.numel()) * int(inputs["input_ids"].shape[1])
                    logp = torch.log_softmax(logits, dim=-1)[rows, truth]
                    values.extend(logp.cpu().tolist())
                    self.forward_batches += 1
                    self.masked_rows += n
            return aggregate_scores(values, target)


        def projection_stats(self):
            return {name: getattr(self, name) for name in (
                "projected_positions", "full_equivalent_positions",
                "projected_logit_elements", "full_equivalent_logit_elements")}

    class MaskedPositionProviders(LocalProviders):
        def _load_mlm(self):
            if self.mlm is None:
                start = perf_counter()
                model = MaskedPositionMLM(MODEL, revision=MODEL_REV, device=self.config.device,
                                          local_files_only=self.config.local_files_only)
                self.mlm = model
                self.prepare_seconds["mlm"] = perf_counter() - start
                self.metadata["mlm"] = {"model": MODEL, "revision": model.revision,
                                        "device": model.device, "projection": "masked_positions"}
            return self.mlm

    return MaskedPositionProviders
