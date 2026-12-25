"""EXP-06: UNLP 2025 lexical stress benchmark and end-to-end TTS Frontend integration.

1. Evaluates both integrated stress methods on the pinned UNLP 2025 dataset
   (1,026 sentences, 492 heteronyms) using the exact scoring rules from
   lexical_stress_benchmark/benchmark/sentence_stress_evaluator.py (stdlib + marisa_trie):
     - UkrainianWordStressAdapter (dictionary, OnAmbiguity.First policy via adapter)
     - LilStressorAdapter (neural ONNX v17, CPU, 1 thread)
   Converts adapter output U+0301 -> '+' (same post-vowel stress mark position).
   Also records exact latency and Peak RSS per stress engine.

2. Executes end-to-end TTS Frontend Pipeline scenarios (literary/mixed/technical/protected)
   combining:
     - StanzaSentenceSegmenter (or RuleSentenceSegmenter)
     - Normalizers: rule_based, nemo_uk (hybrid_spacy_pll h2e), lilnormalizer_uk, custom_cascade
     - Stress markers: ukrainian_word_stress, lilstressor_uk
     - Phonemizers: ukrainian_phonemizer (senyk-uk-allophonic-v1), phonemizer_espeak_uk
   Records stage statuses, warnings, intermediate texts, and contract compatibility.
"""

from __future__ import annotations

import csv
import json
import os
import re
import resource
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "Research/Experiments"))

# Make checked-in submodules importable.
for sub in (
    REPO_ROOT / "Research/Methods/External/ukrainian-word-stress",
    REPO_ROOT / "Research/Methods/External/ukrainian-tts-preprocessing",
    REPO_ROOT / "Research/Methods/External/lilstressor-uk",
    REPO_ROOT / "Research/Methods/External/phonemizer",
    REPO_ROOT / "Research/Methods/External/lilnormalizer-uk",
    REPO_ROOT / "Research/Methods/Own/uk-rule-based-tn",
    REPO_ROOT / "Research/Methods/Own/uk-custom-cascade-tn/src",
):
    if str(sub) not in sys.path:
        sys.path.insert(0, str(sub))

import marisa_trie  # noqa: E402
from metrics import latency_summary, rss_to_mib, safe_ratio  # noqa: E402
from tts_frontend import Pipeline  # noqa: E402
from tts_frontend.adapters.custom_cascade import CODE_REVISION as CC_REV, CustomCascadeAdapter  # noqa: E402
from tts_frontend.adapters.lilnormalizer import CODE_REVISION as LIL_REV, LilNormalizerAdapter  # noqa: E402
from tts_frontend.adapters.lilstressor import LilStressorAdapter  # noqa: E402
from tts_frontend.adapters.nemo_uk import NemoUKAdapter  # noqa: E402
from tts_frontend.adapters.phonemizer_espeak import PhonemizerEspeakAdapter  # noqa: E402
from tts_frontend.adapters.rule_based import RuleBasedAdapter  # noqa: E402
from tts_frontend.adapters.stanza import StanzaSentenceSegmenter  # noqa: E402
from tts_frontend.adapters.ukrainian_phonemizer import UkrainianPhonemizerAdapter  # noqa: E402
from tts_frontend.adapters.ukrainian_word_stress import UkrainianWordStressAdapter  # noqa: E402
from tts_frontend.analysis import RuleSentenceSegmenter, TextAnalyzer  # noqa: E402
from tts_frontend.normalization import EngineRegistry, NormalizationConfig, TextNormalizationTool, TextNormalizer  # noqa: E402
from tts_frontend.phonemization import G2PEngineRegistry, PhonemizationConfig, PhonemizationTool, Phonemizer  # noqa: E402
from tts_frontend.preprocessing import InputPreprocessor  # noqa: E402
from tts_frontend.stress import StressEngineRegistry, StressMarker, StressMarkingConfig, StressMarkingTool  # noqa: E402
from tts_frontend.stress.contracts import ACUTE, StressMarkingInput  # noqa: E402

VOWEL_RE = re.compile(r"[АаЕеЄєИиІіЇїОоУуЮюЯя]")
BENCH_DIR = REPO_ROOT / "Research/Methods/External/ukrainian-tts-preprocessing/lexical_stress_benchmark/data"


class _ContextOnlyDetector:
    method = "caller-context"

    def rank(self, texts: list[str]) -> list[list[tuple[str, float]]]:
        return [[] for _ in texts]


def _stress_positions(word: str, sym: str = "+") -> list[int]:
    pos = []
    idx = 0
    for ch in word:
        if ch == sym:
            pos.append(idx)
        else:
            idx += 1
    return pos


def _eval_word(correct: str, candidate: str, sym: str = "+") -> bool:
    if correct.replace(sym, "") != candidate.replace(sym, ""):
        return False
    if correct == candidate:
        return True
    if len(VOWEL_RE.findall(candidate)) == 1:
        return True
    if sym not in candidate:
        return False
    return set(_stress_positions(candidate, sym)).issubset(_stress_positions(correct, sym))


def _eval_stress_engine(name: str, adapter, config: StressMarkingConfig, rows: list[dict], heteronyms: set[str], vocab) -> dict:
    tot_words = ok_words = 0
    tot_het = ok_het = 0
    tot_unamb = ok_unamb = 0
    sent_ok = sent_tot = sent_mismatch = 0
    het_forms: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    lat_ms: list[float] = []
    errors = 0

    for row in rows:
        gold = row["StressedSentence"].strip().lower()
        plain = gold.replace("+", "")
        raw_input = row["StressedSentence"].replace("+", "")
        t0 = time.perf_counter()
        try:
            res = adapter.mark(StressMarkingInput(text=raw_input, context_language="uk"), config)
            lat_ms.append((time.perf_counter() - t0) * 1000.0)
            cand_raw = (res.stressed_text or "").replace(ACUTE, "+").strip().lower()
        except Exception:
            lat_ms.append((time.perf_counter() - t0) * 1000.0)
            errors += 1
            sent_mismatch += 1
            continue

        g_words = re.findall(r"\S+", gold)
        c_words = re.findall(r"\S+", cand_raw)
        if plain != cand_raw.replace("+", "") or len(g_words) != len(c_words):
            sent_mismatch += 1
            continue

        s_tot = s_ok = 0
        for gw, cw in zip(g_words, c_words):
            vowels = len(VOWEL_RE.findall(gw))
            if vowels <= 1:
                continue
            if gw.count("+") == 0:
                continue
            pw = gw.replace("+", "")
            s_tot += 1
            is_het = pw in heteronyms
            is_unamb = any(w in vocab and len(vocab[w][0]) <= 1 for w in (pw, pw.upper()))
            if is_het:
                tot_het += 1
                het_forms[pw][gw].append(cw)
            if is_unamb:
                tot_unamb += 1
            if _eval_word(gw, cw, "+"):
                s_ok += 1
                if is_het:
                    ok_het += 1
                if is_unamb:
                    ok_unamb += 1

        if s_tot == 0:
            continue
        sent_tot += 1
        if s_ok == s_tot:
            sent_ok += 1
        tot_words += s_tot
        ok_words += s_ok

    # Compute macro-average F1 across heteronyms matching benchmark definition.
    per_het_f1 = []
    for _, forms in het_forms.items():
        if len(forms) < 1:
            continue
        form_f1s = []
        for g_form, preds in forms.items():
            tp = sum(1 for p in preds if _eval_word(g_form, p, "+"))
            fp = sum(1 for f2, p2 in forms.items() if f2 != g_form for p in p2 if _eval_word(g_form, p, "+"))
            fn = len(preds) - tp
            denom = 2 * tp + fp + fn
            form_f1s.append((2 * tp / denom) if denom else 0.0)
        if form_f1s:
            per_het_f1.append(sum(form_f1s) / len(form_f1s))

    return {
        "engine": name,
        "sentences_total": len(rows),
        "sentences_evaluated": sent_tot,
        "sentences_mismatched": sent_mismatch,
        "errors": errors,
        "sentence_accuracy": safe_ratio(sent_ok, sent_tot),
        "word_accuracy": safe_ratio(ok_words, tot_words),
        "words_ok": ok_words,
        "words_total": tot_words,
        "unambiguous_accuracy": safe_ratio(ok_unamb, tot_unamb),
        "unambiguous_ok": ok_unamb,
        "unambiguous_total": tot_unamb,
        "heteronym_accuracy": safe_ratio(ok_het, tot_het),
        "heteronyms_ok": ok_het,
        "heteronyms_total": tot_het,
        "heteronym_macro_f1": safe_ratio(sum(per_het_f1), len(per_het_f1)),
        "latency": latency_summary(lat_ms),
    }


def _run_stress_benchmark() -> dict:
    with (BENCH_DIR / "lexical_stress_dataset.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with (BENCH_DIR / "heteronyms_list.csv").open(encoding="utf-8") as f:
        heteronyms = {r["Heteronym"].strip().lower() for r in csv.DictReader(f) if r.get("Heteronym")}
    vocab = marisa_trie.BytesTrie().load(str(BENCH_DIR / "stress.trie"))

    # Run dictionary and neural stress adapters sequentially (recording RSS delta).
    uws = UkrainianWordStressAdapter()
    uws_cfg = StressMarkingConfig(engine=uws.engine_id)
    uws_res = _eval_stress_engine("ukrainian_word_stress", uws, uws_cfg, rows, heteronyms, vocab)
    rss_after_uws = rss_to_mib(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

    lil_model_dir = REPO_ROOT / "Code/tts_frontend/.models/lilstressor-uk"
    lil = LilStressorAdapter(lil_model_dir, threads=1)
    lil_cfg = StressMarkingConfig(engine=lil.engine_id)
    lil_res = _eval_stress_engine("lilstressor_uk_v17", lil, lil_cfg, rows, heteronyms, vocab)
    rss_after_lil = rss_to_mib(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)

    return {
        "dataset": "UNLP 2025 Ukrainian Lexical Stress Benchmark",
        "rows": len(rows),
        "heteronyms_list_count": len(heteronyms),
        "ukrainian_word_stress": {**uws_res, "peak_rss_mib": rss_after_uws},
        "lilstressor_uk_v17": {**lil_res, "peak_rss_mib_combined_proc": rss_after_lil},
    }


def _run_pipeline_integration() -> list[dict]:
    from src.phonemizer import UkrainianPhonemizer

    # Build registries once.
    tn_reg = EngineRegistry()
    tn_reg.register(RuleBasedAdapter.engine_id, lambda: RuleBasedAdapter(source_revision="7991a515497782f7ddf88102d67c65a2287f1686"))
    tn_reg.register(LilNormalizerAdapter.engine_id, lambda: LilNormalizerAdapter(REPO_ROOT / "Code/tts_frontend/.models/lilnormalizer-uk/onnx", source_revision=LIL_REV))
    tn_reg.register(CustomCascadeAdapter.engine_id, lambda: CustomCascadeAdapter(source_revision=CC_REV))
    nemo_py = REPO_ROOT / "Research/Methods/Own/nemo-uk/.venv/bin/python"
    nemo_adapter = NemoUKAdapter(nemo_py)
    tn_reg.register(NemoUKAdapter.engine_id, lambda: nemo_adapter)

    st_reg = StressEngineRegistry()
    st_reg.register(UkrainianWordStressAdapter.engine_id, UkrainianWordStressAdapter)
    st_reg.register(LilStressorAdapter.engine_id, lambda: LilStressorAdapter(REPO_ROOT / "Code/tts_frontend/.models/lilstressor-uk", threads=1))

    g2p_reg = G2PEngineRegistry()
    g2p_reg.register(
        UkrainianPhonemizerAdapter.engine_id,
        lambda: UkrainianPhonemizerAdapter(UkrainianPhonemizer.phonemize, revision="f090a78a2a03fe94840013baafd6073a25dffa47"),
    )
    g2p_reg.register(PhonemizerEspeakAdapter.engine_id, PhonemizerEspeakAdapter)

    stanza_seg = StanzaSentenceSegmenter(REPO_ROOT / "Code/tts_frontend/.models/stanza")

    scenarios = [
        {
            "id": "literary_measure",
            "text": "Вона купила 2 книжки і 5 кг яблук. Ціна замовлення — 145 грн.",
            "protected": [],
        },
        {
            "id": "protected_code",
            "text": "На кабелі видно напис 42, а кількість становить 5 шт.",
            "protected": [{"start": 22, "end": 24, "kind": "protected"}],
        },
    ]

    combos = [
        ("rule_based", {}, "ukrainian_word_stress", "ukrainian_phonemizer"),
        ("nemo_uk", {"runtime_config": {"mode": "hybrid_spacy_pll", "device": "cpu", "optimization_profile": "h2e", "cache_dir": str(REPO_ROOT / "Research/Methods/Own/nemo-uk/.cache/regression"), "semantic_head_path": str(REPO_ROOT / "Research/Methods/Own/nemo-uk/.cache/semantic-head-v2.json")}}, "lilstressor_uk", "ukrainian_phonemizer"),
        ("lilnormalizer_uk", {"threads": 1}, "lilstressor_uk", "phonemizer_espeak_uk"),
        ("custom_cascade", {"diagnostics_level": "basic"}, "ukrainian_word_stress", "ukrainian_phonemizer"),
    ]

    results = []
    try:
        for tn_id, tn_opts, st_id, g2p_id in combos:
            pipe = Pipeline.from_stages(
                preprocessing=InputPreprocessor(),
                analysis=TextAnalyzer(segmenter=stanza_seg, detector=_ContextOnlyDetector()),
                normalization=TextNormalizer(NormalizationConfig(engine=tn_id, engine_options=tn_opts), tool=TextNormalizationTool(tn_reg)),
                stress_marking=StressMarker(StressMarkingConfig(engine=st_id), tool=StressMarkingTool(st_reg)),
                phonemization=Phonemizer(PhonemizationConfig(engine=g2p_id), tool=PhonemizationTool(g2p_reg)),
            )
            for sc in scenarios:
                t0 = time.perf_counter()
                try:
                    doc = pipe.process(sc["text"], language="uk", annotations=sc["protected"] or None)
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    norm_m = doc.metadata.get("text_normalization") or {}
                    str_m = doc.metadata.get("stress_marking") or {}
                    g2p_m = doc.metadata.get("phonemization") or {}
                    results.append(
                        {
                            "scenario": sc["id"],
                            "pipeline": f"stanza -> {tn_id} -> {st_id} -> {g2p_id}",
                            "input": sc["text"],
                            "normalized": norm_m.get("normalized_text"),
                            "norm_status": norm_m.get("status"),
                            "norm_warnings": [w.get("code") if isinstance(w, dict) else str(w) for w in (norm_m.get("warnings") or [])],
                            "stressed": str_m.get("stressed_text"),
                            "stress_status": str_m.get("status"),
                            "phonemized": doc.text,
                            "g2p_status": g2p_m.get("status"),
                            "g2p_warnings": [w.get("code") if isinstance(w, dict) else str(w) for w in (g2p_m.get("warnings") or [])],
                            "elapsed_ms": elapsed_ms,
                            "error": None,
                        }
                    )
                except Exception as exc:  # noqa: BLE001 - capture real contract rejections
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    results.append(
                        {
                            "scenario": sc["id"],
                            "pipeline": f"stanza -> {tn_id} -> {st_id} -> {g2p_id}",
                            "input": sc["text"],
                            "normalized": None,
                            "norm_status": "rejected",
                            "norm_warnings": [],
                            "stressed": None,
                            "stress_status": None,
                            "phonemized": None,
                            "g2p_status": None,
                            "g2p_warnings": [],
                            "elapsed_ms": elapsed_ms,
                            "error": f"{type(exc).__name__} ({getattr(exc, 'code', 'N/A')}): {exc}",
                        }
                    )
    finally:
        nemo_adapter.close()
    return results


def main() -> None:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    print("Running UNLP 2025 stress benchmark...")
    stress = _run_stress_benchmark()
    for k in ("ukrainian_word_stress", "lilstressor_uk_v17"):
        r = stress[k]
        print(
            f"  {k:24s}: sent={r['sentence_accuracy']*100:.2f}%  word={r['word_accuracy']*100:.2f}%  "
            f"unamb={r['unambiguous_accuracy']*100:.2f}%  het={r['heteronym_accuracy']*100:.2f}%  "
            f"het_F1={r['heteronym_macro_f1']*100:.2f}%  mean={r['latency']['mean_ms']:.2f}ms  "
            f"mismatch={r['sentences_mismatched']}"
        )

    print("\nRunning end-to-end TTS Frontend Pipeline scenarios...")
    pipe_res = _run_pipeline_integration()
    for r in pipe_res:
        print(f"  [{r['scenario']}] {r['pipeline']}: norm={r['norm_status']} stress={r['stress_status']} g2p={r['g2p_status']} ({r['elapsed_ms']:.1f}ms)")

    out_dir = REPO_ROOT / "Research/Experiments/runs/exp06_pipeline_and_stress"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps({"stress_benchmark": stress, "pipeline_integration": pipe_res}, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {out_dir / 'report.json'}")


if __name__ == "__main__":
    main()
