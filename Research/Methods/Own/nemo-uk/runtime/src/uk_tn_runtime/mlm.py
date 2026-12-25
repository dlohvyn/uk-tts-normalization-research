"""Optional local masked-LM scoring. No imports of torch at module import."""
from dataclasses import dataclass
import math
from time import perf_counter


MODES = ("pll", "mean_pll", "span_mean_pll")


@dataclass(frozen=True)
class Scores:
    pll: float
    mean_pll: float
    span_mean_pll: float
    tokens: int
    span_tokens: int


def aggregate_scores(values, span_positions):
    if not values or not span_positions or any(not math.isfinite(v) for v in values):
        raise ValueError("No finite token scores")
    if len(set(span_positions)) != len(span_positions) or any(
            type(i) is not int or not 0 <= i < len(values) for i in span_positions):
        raise ValueError("Invalid target positions")
    total = sum(values)
    return Scores(total, total / len(values),
                  sum(values[i] for i in span_positions) / len(span_positions),
                  len(values), len(span_positions))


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


class LocalMLM:
    """One forward row per masked subword; batch rows, not vocabulary logits.

    Preserve model casing, use tokenizer IDs directly (no retokenization of
    masks), exclude added special tokens and use stable log_softmax.
    """
    def __init__(self, model_name, *, revision=None, device="cpu",
                 batch_size=8, max_tokens=128, local_files_only=False, projection="full"):
        if type(batch_size) is not int or not 1 <= batch_size <= 64:
            raise ValueError("batch_size must be 1..64")
        if type(max_tokens) is not int or not 8 <= max_tokens <= 512:
            raise ValueError("max_tokens must be 8..512")
        import torch
        from transformers import AutoModelForMaskedLM, AutoTokenizer
        self.torch = torch
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else (
                "mps" if torch.backends.mps.is_available() else "cpu")
        self.device = device
        self.batch_size = batch_size
        self.max_tokens = max_tokens
        started = perf_counter()
        kwargs = dict(revision=revision, local_files_only=local_files_only,
                      trust_remote_code=False)
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, use_fast=True, **kwargs)
        if not self.tokenizer.is_fast or self.tokenizer.mask_token_id is None:
            raise ValueError("Fast tokenizer with mask token required")
        self.model = AutoModelForMaskedLM.from_pretrained(model_name, **kwargs).to(device).eval()
        if projection not in ("full", "masked_positions"):
            raise ValueError("Unknown MLM projection")
        if projection == "masked_positions":
            verify_architecture(self.model)
        self.projection = projection
        self.projected_positions = self.full_equivalent_positions = 0
        self.projected_logit_elements = self.full_equivalent_logit_elements = 0
        self.model_name = model_name
        self.revision = getattr(self.model.config, "_commit_hash", None) or revision
        self.load_seconds = perf_counter() - started
        self.forward_batches = 0
        self.masked_rows = 0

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
                if getattr(self, "projection", "full") == "masked_positions":
                    logits = masked_logits(self.model, inputs, rows, cols).float()
                    self.projected_positions += n
                    self.full_equivalent_positions += n * int(inputs["input_ids"].shape[1])
                    self.projected_logit_elements += int(logits.numel())
                    self.full_equivalent_logit_elements += int(logits.numel()) * int(inputs["input_ids"].shape[1])
                else:
                    logits = self.model(**inputs).logits[rows, cols, :].float()
                logp = torch.log_softmax(logits, dim=-1)[rows, truth]
                values.extend(logp.cpu().tolist())
                self.forward_batches += 1
                self.masked_rows += n
        return aggregate_scores(values, target)


def score_packet(request, scorer):
    """Score unique replacement strings, retain all original candidate IDs."""
    cached, rows = {}, []
    for option in request.options:
        replacement = option.text
        if replacement not in cached:
            start = len(request.left_context)
            sentence = request.left_context + replacement + request.right_context
            cached[replacement] = scorer.score(sentence, start, start + len(replacement))
        scores = cached[replacement]
        rows.append({"candidate_id": option.candidate_id,
                     "class": option.semiotic_class,
                     "interpretation": option.interpretation,
                     "text": replacement,
                     "scores": scores})
    return rows


def choose_scored(rows, mode, *, min_margin=0.0):
    """Select unique semantic/readout winner. Ties abstain. No WFST cost fusion."""
    if mode not in MODES or not math.isfinite(min_margin) or min_margin < 0:
        raise ValueError("Invalid scoring policy")
    groups = {}
    for row in rows:
        key = (row["class"], row["interpretation"], row["text"])
        score = getattr(row["scores"], mode)
        if not math.isfinite(score):
            raise ValueError("Nonfinite candidate score")
        if key in groups and groups[key][0] != score:
            raise ValueError("Inconsistent duplicate score")
        groups.setdefault(key, (score, row["candidate_id"]))
    ranking = sorted(groups.values(), key=lambda item: (-item[0], item[1]))
    if len(ranking) < 2:
        return None, None
    margin = ranking[0][0] - ranking[1][0]
    # Numerical near-ties are not a semantic preference.
    return (ranking[0][1] if margin > max(min_margin, 1e-6) else None), margin


class MLMResolver:
    """Adapter implementing the ARCH-04 BatchResolver contract."""
    def __init__(self, scorer, *, mode="mean_pll", min_margin=0.0):
        self.scorer = scorer
        self.mode = mode
        self.min_margin = min_margin
        self.trace = []

    def resolve_batch(self, requests):
        from nemo_text_processing.text_normalization.uk.contextual_selection import FallbackResponse
        responses = []
        for request in requests:
            try:
                rows = score_packet(request, self.scorer)
                choice, margin = choose_scored(rows, self.mode, min_margin=self.min_margin)
                self.trace.append({"request_id": request.request_id, "rows": rows,
                                   "selected": choice, "margin": margin})
            except ValueError as exc:
                # Budget/tokenizer rejection: abstain on whole request.
                choice = None
                self.trace.append({"request_id": request.request_id,
                                   "error": type(exc).__name__, "reason": str(exc)})
            responses.append(FallbackResponse(request.request_id, choice))
        return tuple(responses)
