"""EXP-07 Phase 1: Select stratified Core+Ext+stress inputs, apply TTS Frontend
stress marking + apostrophe adapter, and synthesize waveforms via Piper
`uk_UA-ukrainian_tts-medium` (ONNX Runtime, CPU, 1 thread).

Saves:
  - Research/Experiments/runs/exp07_tts_signals/inputs.json
  - Research/Experiments/runs/exp07_tts_signals/piper_results.json
  - Research/Experiments/runs/exp07_tts_signals/wav_piper/*.wav
  - Research/Experiments/runs/exp07_tts_signals/samples/piper_*.wav
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import resource
import sys
import time
import unicodedata
import wave
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = Path.home() / ".cache/tts_signal_eval/piper_uk"
ONNX_PATH = MODEL_DIR / "uk_UA-ukrainian_tts-medium.onnx"
CFG_PATH = MODEL_DIR / "uk_UA-ukrainian_tts-medium.onnx.json"

CORE_DIR = REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/records"
CORE_TO_INPUTS = REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/text-only/inputs.jsonl"
CORE_TO_REFS = REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/text-only/references.jsonl"
EXT_PATH = REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-extension/test/records.jsonl"
EXP02_CORE = REPO_ROOT / "Research/Experiments/runs/exp02_core_text_only_full_20261223_233911"
EXP02_EXT = REPO_ROOT / "Research/Experiments/runs/exp02_extension_test_merged"
OUT_DIR = REPO_ROOT / "Research/Experiments/runs/exp07_tts_signals"

# Unambiguous minimal-context Ukrainian stress-homograph pairs
STRESS_CONTROLS = [
    {"id": "stress_zamok_1", "word": "замок", "text": "У центрі міста стоїть старий замок.", "expected_stress": "за\u0301мок"},
    {"id": "stress_zamok_2", "word": "замок", "text": "Він повісив важкий замок на двері.", "expected_stress": "замо\u0301к"},
    {"id": "stress_muka_1", "word": "мука", "text": "Для випічки хліба потрібна біла мука.", "expected_stress": "мука\u0301"},
    {"id": "stress_muka_2", "word": "мука", "text": "Чекати без відповіді було справжньою мукою.", "expected_stress": "му\u0301кою"},
    {"id": "stress_organ_1", "word": "орган", "text": "У старому соборі урочисто звучав орган.", "expected_stress": "орга\u0301н"},
    {"id": "stress_organ_2", "word": "орган", "text": "Серце — це життєво важливий орган людини.", "expected_stress": "о\u0301рган"},
]

APOSTROPHES = ("\u2019", "\u02bc", "\u2018", "`")


def apply_text_adapter(text: str, *, unify_apostrophe: bool = True, normalize_dash: bool = True, form: str = "NFC") -> str:
    """Engine-specific output adapter converting pipeline Unicode conventions to TTS vocab."""
    s = unicodedata.normalize(form, text)
    if unify_apostrophe:
        for ch in APOSTROPHES:
            s = s.replace(ch, "'")
    if normalize_dash:
        s = s.replace("–", "—")
    return s


def load_jsonl_map(paths: list[Path]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for p in paths:
        for ln in p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            rows[r["id"]] = r
    return rows


def build_gold_spoken(record: dict[str, Any]) -> str:
    """Reconstruct gold spoken text by applying targets[0] spans right-to-left."""
    text = record["text"]
    spans = sorted(record.get("spans") or [], key=lambda s: (s["start"], s["end"]), reverse=True)
    for sp in spans:
        targets = sp.get("targets") or []
        if not targets:
            continue
        tgt = targets[0]
        rep = tgt["text"] if isinstance(tgt, dict) else str(tgt)
        text = text[: sp["start"]] + rep + text[sp["end"] :]
    return text


def select_inputs(seed: int = 42) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = random.Random(seed)
    core_records = load_jsonl_map([CORE_DIR / n for n in ("natural.jsonl", "targeted.jsonl", "controls.jsonl", "supplement.jsonl")])
    core_inputs = load_jsonl_map([CORE_TO_INPUTS])
    core_refs = load_jsonl_map([CORE_TO_REFS])
    ext_all = load_jsonl_map([EXT_PATH])

    # Load saved EXP-02 outputs
    core_preds: dict[str, dict[str, str]] = {}
    ext_preds: dict[str, dict[str, str]] = {}
    methods = ("identity", "rule_based", "nemo_uk_hybrid_spacy_pll", "lilnormalizer_uk_v10")
    for m in methods:
        core_preds[m] = {r["id"]: r["text"] for r in (json.loads(ln) for ln in (EXP02_CORE / m / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip())}
        ext_preds[m] = {r["id"]: r["text"] for r in (json.loads(ln) for ln in (EXP02_EXT / m / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip())}
    core_ids = sorted(core_inputs.keys())

    # Bucket Core positives by primary class (concise <= 130 chars, all 4 predictions non-empty)
    by_core_cls: dict[str, list[str]] = defaultdict(list)
    core_neg: list[str] = []
    for rid in core_ids:
        inp = core_inputs[rid]
        ref = core_refs[rid]
        rec = core_records[ref["original_id"]]
        txt = inp["text"]
        if len(txt) > 130:
            continue
        if any(rid not in core_preds[m] for m in methods):
            continue
        spans = rec.get("spans") or []
        if not spans:
            if len(txt) >= 15 and ref.get("cohort", "").startswith("negative"):
                core_neg.append(rid)
        else:
            primary = spans[0]["class"]
            by_core_cls[primary].append(rid)

    selected: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    core_classes = sorted(by_core_cls.keys())
    per_cls = {c: 3 for c in core_classes}
    picked_core_pos: list[str] = []
    for c in core_classes:
        pool = sorted(by_core_cls[c])
        rng.shuffle(pool)
        pool.sort(key=lambda rid: (len(core_records[core_refs[rid]["original_id"]]["spans"]) != 1, len(core_inputs[rid]["text"])))
        take = pool[: per_cls[c]]
        for rid in take:
            if rid not in used_ids:
                used_ids.add(rid)
                picked_core_pos.append(rid)
    if len(picked_core_pos) > 35:
        keep, extra = [], []
        cnt = Counter()
        for rid in picked_core_pos:
            c = core_records[core_refs[rid]["original_id"]]["spans"][0]["class"]
            if cnt[c] < 2:
                keep.append(rid)
                cnt[c] += 1
            else:
                extra.append(rid)
        rng.shuffle(extra)
        picked_core_pos = keep + extra[: max(0, 35 - len(keep))]

    for rid in sorted(picked_core_pos):
        inp = core_inputs[rid]
        ref = core_refs[rid]
        rec = core_records[ref["original_id"]]
        selected.append({
            "id": rid,
            "original_id": ref["original_id"],
            "subset": "core_pos",
            "primary_class": rec["spans"][0]["class"],
            "raw_text": inp["text"],
            "gold_spoken": ref["reference_text"],
            "outputs": {m: core_preds[m][rid] for m in methods},
        })

    # 5 Core clean negatives
    core_neg = sorted(core_neg)
    rng.shuffle(core_neg)
    for rid in sorted(core_neg[:5]):
        inp = core_inputs[rid]
        ref = core_refs[rid]
        selected.append({
            "id": rid,
            "original_id": ref["original_id"],
            "subset": "core_neg",
            "primary_class": "CLEAN_NEG",
            "raw_text": inp["text"],
            "gold_spoken": ref["reference_text"],
            "outputs": {m: core_preds[m][rid] for m in methods},
        })

    # 15 Extension positives (3 each of ADDRESS, ELECTRONIC, IDENTIFIER, MATH, TELEPHONE)
    ext_targets = ("ADDRESS", "ELECTRONIC", "IDENTIFIER", "MATH", "TELEPHONE")
    by_ext_cls: dict[str, list[str]] = defaultdict(list)
    for rid, rec in sorted(ext_all.items()):
        if len(rec["text"]) > 130 or not rec.get("spans"):
            continue
        if any(rid not in ext_preds[m] for m in methods):
            continue
        c = rec["spans"][0]["class"]
        if c in ext_targets:
            by_ext_cls[c].append(rid)

    for c in ext_targets:
        pool = sorted(by_ext_cls[c])
        rng.shuffle(pool)
        pool.sort(key=lambda rid: (len(ext_all[rid]["spans"]) != 1, len(ext_all[rid]["text"])))
        for rid in sorted(pool[:3]):
            rec = ext_all[rid]
            selected.append({
                "id": rid,
                "subset": "ext_pos",
                "primary_class": c,
                "raw_text": rec["text"],
                "gold_spoken": build_gold_spoken(rec),
                "outputs": {m: ext_preds[m][rid] for m in methods},
            })

    # Add 6 stress controls
    for sc in STRESS_CONTROLS:
        selected.append({
            "id": sc["id"],
            "subset": "stress_control",
            "primary_class": "HOMOGRAPH",
            "word": sc["word"],
            "expected_stress": sc["expected_stress"],
            "raw_text": sc["text"],
            "gold_spoken": sc["text"],
            "outputs": {m: sc["text"] for m in methods},
        })

    digest = hashlib.sha256(json.dumps([x["id"] for x in selected], ensure_ascii=False).encode("utf-8")).hexdigest()
    meta = {
        "seed": seed,
        "total_items": len(selected),
        "subset_counts": dict(Counter(x["subset"] for x in selected)),
        "core_class_counts": dict(sorted(Counter(x["primary_class"] for x in selected if x["subset"] == "core_pos").items())),
        "ext_class_counts": dict(sorted(Counter(x["primary_class"] for x in selected if x["subset"] == "ext_pos").items())),
        "ids_sha256": digest,
    }
    return selected, meta


def attach_stress_marks(items: list[dict[str, Any]]) -> dict[str, Any]:
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    for sub in (
        REPO_ROOT / "Research/Methods/External/ukrainian-word-stress",
        REPO_ROOT / "Research/Methods/External/lilstressor-uk",
    ):
        if str(sub) not in sys.path:
            sys.path.insert(0, str(sub))

    from tts_frontend.adapters.lilstressor import LilStressorAdapter
    from tts_frontend.adapters.ukrainian_word_stress import UkrainianWordStressAdapter
    from tts_frontend.stress import StressEngineRegistry, StressMarkingConfig, StressMarkingTool

    reg = StressEngineRegistry()
    reg.register(UkrainianWordStressAdapter.engine_id, UkrainianWordStressAdapter)
    reg.register(
        LilStressorAdapter.engine_id,
        lambda: LilStressorAdapter(REPO_ROOT / "Code/tts_frontend/.models/lilstressor-uk", threads=1),
    )
    tool = StressMarkingTool(registry=reg)

    def mark(engine_id: str, txt: str) -> tuple[str, int]:
        if not txt.strip():
            return txt, 0
        res = tool.mark(txt, config=StressMarkingConfig(engine=engine_id, default_language="uk"))
        return res.stressed_text, res.stressed_text.count("\u0301")

    stress_stats: dict[str, int] = defaultdict(int)
    for item in items:
        item["stressed"] = {}
        # rule_based -> Ukrainian Word Stress (OnAmbiguity.Skip)
        s_rb, c_rb = mark("ukrainian_word_stress", item["outputs"]["rule_based"])
        item["stressed"]["rule_based_dict"] = s_rb
        stress_stats["rule_based_dict_marks"] += c_rb
        # nemo_uk -> LilStressor-UK v17
        s_nm, c_nm = mark("lilstressor_uk", item["outputs"]["nemo_uk_hybrid_spacy_pll"])
        item["stressed"]["nemo_uk_lil"] = s_nm
        stress_stats["nemo_uk_lil_marks"] += c_nm
        # lilnormalizer_uk -> LilStressor-UK v17
        s_ln, c_ln = mark("lilstressor_uk", item["outputs"]["lilnormalizer_uk_v10"])
        item["stressed"]["lilnorm_lil"] = s_ln
        stress_stats["lilnorm_lil_marks"] += c_ln
        if item["subset"] == "stress_control":
            item["stressed"]["raw_dict"] = mark("ukrainian_word_stress", item["raw_text"])[0]
            item["stressed"]["raw_lil"] = mark("lilstressor_uk", item["raw_text"])[0]

    return dict(stress_stats)


def analyze_vocab_and_encode_piper(text: str, id_map: dict[str, list[int]], form: str = "NFC") -> tuple[list[int], dict[str, int]]:
    s = unicodedata.normalize(form, text.lower())
    ids: list[int] = list(id_map["^"]) + list(id_map["_"])
    dropped = {"digits": 0, "latin": 0, "apos_typographic": 0, "stress_u0301": 0, "other": 0}
    for ch in s:
        if ch in id_map:
            ids.extend(id_map[ch])
            ids.extend(id_map["_"])
        else:
            if ch.isdigit():
                dropped["digits"] += 1
            elif "a" <= ch <= "z":
                dropped["latin"] += 1
            elif ch in APOSTROPHES:
                dropped["apos_typographic"] += 1
            elif ch == "\u0301":
                dropped["stress_u0301"] += 1
            else:
                dropped["other"] += 1
    ids.extend(id_map["$"])
    dropped["total"] = sum(dropped.values())
    return ids, dropped


def signal_metrics(wav_f32: np.ndarray, sr: int) -> dict[str, Any]:
    n = len(wav_f32)
    dur = n / float(sr) if sr > 0 else 0.0
    if n == 0:
        return {"duration_s": 0.0, "peak_abs": 0.0, "rms_dbfs": -120.0, "clip_ratio": 0.0, "dc_offset": 0.0, "silence_ratio": 1.0, "degenerate": True}
    peak = float(np.max(np.abs(wav_f32)))
    rms = float(np.sqrt(np.mean(wav_f32 ** 2)))
    rms_dbfs = float(20.0 * math.log10(max(rms, 1e-6)))
    clip_ratio = float(np.mean(np.abs(wav_f32) >= 0.999))
    dc = float(np.mean(wav_f32))
    # Frame-level silence (< -40 dBFS equivalent RMS 0.01) over 25 ms frames
    hop = max(1, int(0.025 * sr))
    n_frames = max(1, n // hop)
    trimmed = wav_f32[: n_frames * hop].reshape(n_frames, hop)
    f_rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
    sil_ratio = float(np.mean(f_rms < 0.01))
    degenerate = bool(dur < 0.25 or peak < 0.01 or rms < 1e-4)
    return {
        "duration_s": round(dur, 4),
        "peak_abs": round(peak, 5),
        "rms_dbfs": round(rms_dbfs, 2),
        "clip_ratio": round(clip_ratio, 6),
        "dc_offset": round(dc, 6),
        "silence_ratio": round(sil_ratio, 4),
        "degenerate": degenerate,
    }


def save_wav_i16(path: Path, wav_f32: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(wav_f32, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--unicode-form", choices=("NFC", "NFD"), default="NFD")
    args = ap.parse_args()
    uform = args.unicode_form
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wav_dir = OUT_DIR / "wav_piper"
    samples_dir = OUT_DIR / "samples"
    wav_dir.mkdir(exist_ok=True)
    samples_dir.mkdir(exist_ok=True)

    print("[Phase 1] Selecting stratified inputs...")
    items, meta = select_inputs(seed=42)
    print("  Selected:", json.dumps(meta, ensure_ascii=False))

    print("[Phase 1] Running stress engines (Ukrainian Word Stress + LilStressor-UK v17)...")
    t_st = time.perf_counter()
    stress_stats = attach_stress_marks(items)
    print(f"  Stress done in {time.perf_counter() - t_st:.2f}s:", stress_stats)

    inputs_payload = {"meta": meta, "stress_stats": stress_stats, "items": items}
    (OUT_DIR / "inputs.json").write_text(json.dumps(inputs_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Initialize Piper ONNX Runtime (CPU, 1 thread)
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    sr = int(cfg["audio"]["sample_rate"])
    id_map = cfg["phoneme_id_map"]
    inf = cfg["inference"]
    scales = np.array([float(inf["noise_scale"]), float(inf["length_scale"]), float(inf["noise_w"])], dtype=np.float32)

    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    t_load = time.perf_counter()
    sess = ort.InferenceSession(str(ONNX_PATH), sess_options=so, providers=["CPUExecutionProvider"])
    load_s = time.perf_counter() - t_load
    input_names = {i.name for i in sess.get_inputs()}
    print(f"[Phase 1] Piper loaded in {load_s:.2f}s, sr={sr}, inputs={sorted(input_names)}")

    def synth_piper(text: str, *, use_adapter: bool = True, unicode_form: str = "NFC", speaker_id: int = 0) -> tuple[np.ndarray, dict[str, Any]]:
        prepared = apply_text_adapter(text, unify_apostrophe=use_adapter, normalize_dash=use_adapter, form=unicode_form)
        ids, dropped = analyze_vocab_and_encode_piper(prepared, id_map, form=unicode_form)
        inp_arr = np.array([ids], dtype=np.int64)
        len_arr = np.array([len(ids)], dtype=np.int64)
        feeds: dict[str, Any] = {"input": inp_arr, "input_lengths": len_arr, "scales": scales}
        if "sid" in input_names:
            feeds["sid"] = np.array([speaker_id], dtype=np.int64)
        t0 = time.perf_counter()
        out = sess.run(None, feeds)[0]
        synth_ms = (time.perf_counter() - t0) * 1000.0
        wav = np.asarray(out, dtype=np.float32).squeeze()
        sm = signal_metrics(wav, sr)
        sm["synth_ms"] = round(synth_ms, 2)
        sm["rtf"] = round((synth_ms / 1000.0) / sm["duration_s"], 4) if sm["duration_s"] > 0 else None
        sm["dropped"] = dropped
        sm["prepared_len"] = len(prepared)
        sm["token_len"] = len(ids)
        return wav, sm

    # Quick warmup
    _ = synth_piper("Приві\u0301т, це те\u0301стове ре\u0301чення.")

    # Quick check NFC vs NFD dropped tokens on "українська мова"
    nfc_ids, nfc_drop = analyze_vocab_and_encode_piper("украї\u0301нська мо\u0301ва", id_map, "NFC")
    nfd_ids, nfd_drop = analyze_vocab_and_encode_piper("украї\u0301нська мо\u0301ва", id_map, "NFD")
    print(f"  Unicode check NFC len={len(nfc_ids)} drop={nfc_drop} | NFD len={len(nfd_ids)} drop={nfd_drop}")

    # Conditions for 55 Core+Ext items
    conds = [
        ("raw_identity", lambda it: it["raw_text"], False),
        ("rule_based_stress", lambda it: it["stressed"]["rule_based_dict"], True),
        ("nemo_uk_stress", lambda it: it["stressed"]["nemo_uk_lil"], True),
        ("lilnorm_stress", lambda it: it["stressed"]["lilnorm_lil"], True),
    ]

    results: list[dict[str, Any]] = []
    core_ext = [it for it in items if it["subset"] != "stress_control"]
    for cname, getter, use_ad in conds:
        print(f"  Synthesizing Piper condition: {cname} ({len(core_ext)} items)...")
        for it in core_ext:
            txt = getter(it)
            wav, sm = synth_piper(txt, use_adapter=use_ad, unicode_form=uform)
            wpath = wav_dir / f"{cname}__{it['id']}.wav"
            save_wav_i16(wpath, wav, sr)
            results.append({
                "backend": "piper_uk_medium",
                "condition": cname,
                "id": it["id"],
                "subset": it["subset"],
                "primary_class": it["primary_class"],
                "input_text": txt,
                "gold_spoken": it["gold_spoken"],
                "wav_path": str(wpath.relative_to(REPO_ROOT)),
                **sm,
            })

    # Apostrophe adapter ablation (OFF vs ON) on nemo_uk_stress items containing typographic ’
    apos_items = [it for it in core_ext if "\u2019" in it["stressed"]["nemo_uk_lil"]]
    print(f"  Apostrophe adapter ablation on {len(apos_items)} NeMo-UK items containing U+2019...")
    apos_ablation: list[dict[str, Any]] = []
    for it in apos_items:
        txt = it["stressed"]["nemo_uk_lil"]
        wav_off, sm_off = synth_piper(txt, use_adapter=False, unicode_form=uform)
        wav_on, sm_on = synth_piper(txt, use_adapter=True, unicode_form=uform)
        apos_ablation.append({
            "id": it["id"],
            "dropped_off": sm_off["dropped"]["apos_typographic"],
            "dropped_on": sm_on["dropped"]["apos_typographic"],
            "dur_off": sm_off["duration_s"],
            "dur_on": sm_on["duration_s"],
        })

    # Stress control pairs (plain vs LilStressor U+0301 vs Dict)
    stress_results: list[dict[str, Any]] = []
    for it in [x for x in items if x["subset"] == "stress_control"]:
        for mode, txt in [("plain", it["raw_text"]), ("lilstressor_u0301", it["stressed"]["raw_lil"])]:
            wav, sm = synth_piper(txt, use_adapter=True, unicode_form="NFD")
            wpath = wav_dir / f"stress_{mode}__{it['id']}.wav"
            save_wav_i16(wpath, wav, sr)
            stress_results.append({
                "backend": "piper_uk_medium",
                "id": it["id"],
                "word": it["word"],
                "mode": mode,
                "text": txt,
                "wav_path": str(wpath.relative_to(REPO_ROOT)),
                **sm,
            })

    # Save 4 showcase pairs (raw vs nemo_uk_stress vs lilnorm_stress) into samples/
    showcase_picks = []
    for target_cls in ("DATE", "MEASURE", "MONEY", "ELECTRONIC"):
        for it in core_ext:
            if it["primary_class"] == target_cls:
                showcase_picks.append(it["id"])
                break
    for sid in showcase_picks:
        for cname in ("raw_identity", "rule_based_stress", "nemo_uk_stress", "lilnorm_stress"):
            src = wav_dir / f"{cname}__{sid}.wav"
            dst = samples_dir / f"piper_{sid}__{cname}.wav"
            if src.exists():
                dst.write_bytes(src.read_bytes())

    peak_rss_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)
    out_payload = {
        "backend": "piper_uk_medium",
        "model_path": str(ONNX_PATH),
        "sample_rate": sr,
        "load_s": round(load_s, 3),
        "peak_rss_mib": round(peak_rss_mib, 2),
        "threads": 1,
        "unicode_form": uform,
        "nfc_vs_nfd_check": {"nfc_len": len(nfc_ids), "nfc_drop": nfc_drop, "nfd_len": len(nfd_ids), "nfd_drop": nfd_drop},
        "showcase_ids": showcase_picks,
        "results": results,
        "apos_ablation": apos_ablation,
        "stress_controls": stress_results,
    }
    (OUT_DIR / "piper_results.json").write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Phase 1] DONE. Peak RSS={peak_rss_mib:.1f} MiB, results={len(results)}, apos_ablation={len(apos_ablation)}")


if __name__ == "__main__":
    main()
