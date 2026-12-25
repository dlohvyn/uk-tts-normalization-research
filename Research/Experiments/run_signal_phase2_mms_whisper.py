"""EXP-07 Phase 2: Synthesize the exact same EXP-07 inputs with
`facebook/mms-tts-ukr` (PyTorch VITS, CPU, 1 thread), run apostrophe + U+0301
vocabulary ablations, and evaluate ALL generated Piper & MMS-TTS waveforms
via objective ASR round-trip intelligibility (`openai/whisper-small`, Ukrainian).

Saves:
  - Research/Experiments/runs/exp07_tts_signals/wav_mms/*.wav
  - Research/Experiments/runs/exp07_tts_signals/samples/mms_*.wav
  - Research/Experiments/runs/exp07_tts_signals/report.json
"""

from __future__ import annotations

import json
import math
import re
import resource
import sys
import time
import unicodedata
import wave
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import AutoProcessor, AutoTokenizer, VitsModel, WhisperForConditionalGeneration

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "Research/Experiments/runs/exp07_tts_signals"
MMS_DIR = Path.home() / ".cache/tts_signal_eval/mms_tts_ukr"
WHISPER_DIR = Path.home() / ".cache/tts_signal_eval/whisper_small"

APOSTROPHES = ("\u2019", "\u02bc", "\u2018", "`")


def apply_mms_adapter(text: str, *, unify_apostrophe: bool = True) -> str:
    s = unicodedata.normalize("NFC", text)
    if unify_apostrophe:
        for ch in APOSTROPHES:
            s = s.replace(ch, "'")
        s = s.replace("–", "—")
    return s


def count_dropped_mms(text: str, vocab: dict[str, int]) -> dict[str, int]:
    dropped = {"digits": 0, "latin": 0, "apos_typographic": 0, "stress_u0301": 0, "other": 0}
    for ch in text.lower():
        if ch in vocab:
            continue
        if ch.isdigit():
            dropped["digits"] += 1
        elif "a" <= ch <= "z":
            dropped["latin"] += 1
        elif ch in APOSTROPHES:
            dropped["apos_typographic"] += 1
        elif ch == "\u0301":
            dropped["stress_u0301"] += 1
        elif ch in (" ", "\t", "\n"):
            continue
        elif ch in ".,!?;:()\"«»":
            dropped["other"] += 1
        else:
            dropped["other"] += 1
    dropped["total"] = sum(dropped.values())
    return dropped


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
    pcm = (np.clip(wav_f32, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def load_wav_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    wav = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if sr != 16000 and len(wav) > 0:
        # Linear resampling sufficient for 22050 -> 16000 Whisper eval
        n_out = int(round(len(wav) * 16000.0 / sr))
        x_old = np.linspace(0.0, 1.0, num=len(wav), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
        wav = np.interp(x_new, x_old, wav).astype(np.float32)
    return wav


def norm_for_wer(text: str) -> str:
    s = text.lower().replace("\u0301", "")
    for ch in APOSTROPHES:
        s = s.replace(ch, "'")
    s = re.sub(r"[^\w\s'а-яіїєґ]", " ", s, flags=re.U)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def edit_dist(a: list[str] | str, b: list[str] | str) -> int:
    n, m = len(a), len(b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        curr = [i] + [0] * m
        ai = a[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ai == b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[m]


def aggregate_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {}
    durs = [r["duration_s"] for r in rows]
    rtfs = [r["rtf"] for r in rows if r["rtf"] is not None]
    smss = [r["synth_ms"] for r in rows]
    tot_cer_num = sum(r["cer_dist"] for r in rows)
    tot_cer_den = sum(r["cer_ref_len"] for r in rows)
    tot_wer_num = sum(r["wer_dist"] for r in rows)
    tot_wer_den = sum(r["wer_ref_len"] for r in rows)
    return {
        "n": n,
        "mean_synth_ms": round(float(np.mean(smss)), 2),
        "mean_duration_s": round(float(np.mean(durs)), 3),
        "total_duration_s": round(float(np.sum(durs)), 2),
        "mean_rtf": round(float(np.mean(rtfs)), 4) if rtfs else None,
        "mean_rms_dbfs": round(float(np.mean([r["rms_dbfs"] for r in rows])), 2),
        "mean_peak_abs": round(float(np.mean([r["peak_abs"] for r in rows])), 4),
        "mean_clip_ratio": round(float(np.mean([r["clip_ratio"] for r in rows])), 6),
        "mean_silence_ratio": round(float(np.mean([r["silence_ratio"] for r in rows])), 4),
        "degenerate_count": sum(1 for r in rows if r["degenerate"]),
        "total_dropped_chars": sum(r["dropped"]["total"] for r in rows),
        "dropped_digits": sum(r["dropped"]["digits"] for r in rows),
        "dropped_latin": sum(r["dropped"]["latin"] for r in rows),
        "dropped_apos": sum(r["dropped"]["apos_typographic"] for r in rows),
        "dropped_u0301": sum(r["dropped"]["stress_u0301"] for r in rows),
        "asr_cer": round(tot_cer_num / max(1, tot_cer_den), 4),
        "asr_wer": round(tot_wer_num / max(1, tot_wer_den), 4),
        "asr_digit_leak_count": sum(1 for r in rows if re.search(r"\d", r["asr_text"])),
    }


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=("both", "mms", "whisper"), default="both")
    args = ap.parse_args()
    torch.set_num_threads(1)
    inputs_data = json.loads((OUT_DIR / "inputs.json").read_text(encoding="utf-8"))
    piper_data = json.loads((OUT_DIR / "piper_results.json").read_text(encoding="utf-8"))
    items = inputs_data["items"]
    core_ext = [it for it in items if it["subset"] != "stress_control"]
    stress_items = [it for it in items if it["subset"] == "stress_control"]

    wav_dir = OUT_DIR / "wav_mms"
    samples_dir = OUT_DIR / "samples"
    wav_dir.mkdir(exist_ok=True)
    samples_dir.mkdir(exist_ok=True)

    mms_cache_path = OUT_DIR / "mms_results.json"
    if args.stage in ("both", "mms"):
        print("[Phase 2] Loading facebook/mms-tts-ukr (CPU, 1 thread)...")
        t_load = time.perf_counter()
        mms_tok = AutoTokenizer.from_pretrained(str(MMS_DIR), local_files_only=True)
        mms_model = VitsModel.from_pretrained(str(MMS_DIR), local_files_only=True).eval()
        mms_sr = int(mms_model.config.sampling_rate)
        mms_load_s = time.perf_counter() - t_load
        mms_vocab = mms_tok.get_vocab()
        print(f"  MMS-TTS loaded in {mms_load_s:.2f}s, sr={mms_sr}, vocab_size={len(mms_vocab)}")

        def synth_mms(text: str, *, use_adapter: bool = True) -> tuple[np.ndarray, dict[str, Any]]:
            prepared = apply_mms_adapter(text, unify_apostrophe=use_adapter)
            dropped = count_dropped_mms(prepared, mms_vocab)
            enc = mms_tok(prepared, return_tensors="pt")
            if enc["input_ids"].shape[1] == 0:
                wav = np.zeros(0, dtype=np.float32)
                sm = signal_metrics(wav, mms_sr)
                sm["synth_ms"] = 0.0
                sm["rtf"] = None
                sm["dropped"] = dropped
                sm["prepared_len"] = len(prepared)
                return wav, sm
            t0 = time.perf_counter()
            with torch.no_grad():
                wav = mms_model(**enc).waveform[0].cpu().numpy().astype(np.float32)
            synth_ms = (time.perf_counter() - t0) * 1000.0
            sm = signal_metrics(wav, mms_sr)
            sm["synth_ms"] = round(synth_ms, 2)
            sm["rtf"] = round((synth_ms / 1000.0) / sm["duration_s"], 4) if sm["duration_s"] > 0 else None
            sm["dropped"] = dropped
            sm["prepared_len"] = len(prepared)
            return wav, sm

        _ = synth_mms("Привіт, це тестове речення.")

        conds = [
            ("raw_identity", lambda it: it["raw_text"], False),
            ("rule_based_plain", lambda it: it["outputs"]["rule_based"], True),
            ("nemo_uk_plain", lambda it: it["outputs"]["nemo_uk_hybrid_spacy_pll"], True),
            ("lilnorm_plain", lambda it: it["outputs"]["lilnormalizer_uk_v10"], True),
        ]

        mms_results: list[dict[str, Any]] = []
        for cname, getter, use_ad in conds:
            print(f"  Synthesizing MMS-TTS condition: {cname} ({len(core_ext)} items)...")
            for it in core_ext:
                txt = getter(it)
                wav, sm = synth_mms(txt, use_adapter=use_ad)
                wpath = wav_dir / f"{cname}__{it['id']}.wav"
                save_wav_i16(wpath, wav, mms_sr)
                mms_results.append({
                    "backend": "mms_tts_ukr",
                    "condition": cname,
                    "id": it["id"],
                    "subset": it["subset"],
                    "primary_class": it["primary_class"],
                    "input_text": txt,
                    "gold_spoken": it["gold_spoken"],
                    "wav_path": str(wpath.relative_to(REPO_ROOT)),
                    **sm,
                })

        mms_u0301_check = []
        for it in stress_items:
            _, sm_p = synth_mms(it["raw_text"], use_adapter=True)
            _, sm_s = synth_mms(it["stressed"]["raw_lil"], use_adapter=True)
            mms_u0301_check.append({
                "id": it["id"],
                "word": it["word"],
                "u0301_input_count": it["stressed"]["raw_lil"].count("\u0301"),
                "u0301_dropped": sm_s["dropped"]["stress_u0301"],
                "dur_plain": sm_p["duration_s"],
                "dur_u0301": sm_s["duration_s"],
            })

        mms_apos_ablation = []
        for it in [x for x in core_ext if "\u2019" in x["outputs"]["nemo_uk_hybrid_spacy_pll"]]:
            txt = it["outputs"]["nemo_uk_hybrid_spacy_pll"]
            _, sm_off = synth_mms(txt, use_adapter=False)
            _, sm_on = synth_mms(txt, use_adapter=True)
            mms_apos_ablation.append({
                "id": it["id"],
                "dropped_off": sm_off["dropped"]["apos_typographic"],
                "dropped_on": sm_on["dropped"]["apos_typographic"],
                "dur_off": sm_off["duration_s"],
                "dur_on": sm_on["duration_s"],
            })

        for sid in piper_data["showcase_ids"]:
            for cname in ("raw_identity", "rule_based_plain", "nemo_uk_plain", "lilnorm_plain"):
                src = wav_dir / f"{cname}__{sid}.wav"
                dst = samples_dir / f"mms_{sid}__{cname}.wav"
                if src.exists():
                    dst.write_bytes(src.read_bytes())

        mms_peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)
        print(f"  MMS-TTS done. Peak RSS={mms_peak_rss:.1f} MiB")
        mms_cache_path.write_text(json.dumps({
            "mms_env": {"sample_rate": mms_sr, "load_s": round(mms_load_s, 3), "peak_rss_mib": round(mms_peak_rss, 2), "threads": 1, "vocab_size": len(mms_vocab)},
            "mms_results": mms_results,
            "mms_u0301_check": mms_u0301_check,
            "mms_apos_ablation": mms_apos_ablation,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        del mms_model, mms_tok
        if args.stage == "mms":
            return
    else:
        mc = json.loads(mms_cache_path.read_text(encoding="utf-8"))
        mms_sr = mc["mms_env"]["sample_rate"]
        mms_load_s = mc["mms_env"]["load_s"]
        mms_peak_rss = mc["mms_env"]["peak_rss_mib"]
        mms_vocab_size = mc["mms_env"]["vocab_size"]
        mms_results = mc["mms_results"]
        mms_u0301_check = mc["mms_u0301_check"]
        mms_apos_ablation = mc["mms_apos_ablation"]

    # ASR round-trip evaluation with openai/whisper-small
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"[Phase 2] Loading openai/whisper-small on {device}...")
    t_w = time.perf_counter()
    w_proc = AutoProcessor.from_pretrained(str(WHISPER_DIR), local_files_only=True)
    w_model = WhisperForConditionalGeneration.from_pretrained(str(WHISPER_DIR), local_files_only=True).to(device).eval()
    w_load_s = time.perf_counter() - t_w
    print(f"  Whisper-small loaded in {w_load_s:.2f}s on {device}")

    all_rows = piper_data["results"] + mms_results
    print(f"  Transcribing {len(all_rows)} waveforms with Whisper-small (uk, greedy)...")
    t_asr = time.perf_counter()
    for idx, row in enumerate(all_rows, 1):
        wav = load_wav_16k(REPO_ROOT / row["wav_path"])
        if len(wav) < 400 or row["degenerate"]:
            hyp = ""
        else:
            feats = w_proc(wav, sampling_rate=16000, return_tensors="pt").input_features.to(device)
            with torch.no_grad():
                gen_ids = w_model.generate(
                    feats,
                    language="uk",
                    task="transcribe",
                    num_beams=1,
                    do_sample=False,
                    max_new_tokens=160,
                )
            hyp = w_proc.batch_decode(gen_ids, skip_special_tokens=True)[0].strip()
        row["asr_text"] = hyp
        ref_n = norm_for_wer(row["gold_spoken"])
        hyp_n = norm_for_wer(hyp)
        row["cer_dist"] = edit_dist(ref_n, hyp_n)
        row["cer_ref_len"] = len(ref_n)
        ref_w = ref_n.split()
        hyp_w = hyp_n.split()
        row["wer_dist"] = edit_dist(ref_w, hyp_w)
        row["wer_ref_len"] = len(ref_w)
        if idx % 55 == 0 or idx == len(all_rows):
            print(f"    {idx}/{len(all_rows)} done ({time.perf_counter() - t_asr:.1f}s)")

    # Aggregate summaries by (backend, condition) and by subset
    summary: dict[str, Any] = {}
    by_subset: dict[str, Any] = {}
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in all_rows:
        grouped[(row["backend"], row["condition"])].append(row)

    for (bk, cn), rows in grouped.items():
        key = f"{bk}__{cn}"
        summary[key] = aggregate_metrics(rows)
        by_subset[key] = {
            sub: aggregate_metrics([r for r in rows if r["subset"] == sub])
            for sub in ("core_pos", "core_neg", "ext_pos")
        }

    # Build side-by-side showcase examples
    showcase = {}
    for sid in piper_data["showcase_ids"]:
        showcase[sid] = [
            {
                "backend": r["backend"],
                "condition": r["condition"],
                "input_text": r["input_text"],
                "gold_spoken": r["gold_spoken"],
                "asr_text": r["asr_text"],
                "duration_s": r["duration_s"],
                "cer": round(r["cer_dist"] / max(1, r["cer_ref_len"]), 4),
                "wer": round(r["wer_dist"] / max(1, r["wer_ref_len"]), 4),
                "dropped_total": r["dropped"]["total"],
            }
            for r in all_rows
            if r["id"] == sid
        ]

    report = {
        "meta": inputs_data["meta"],
        "stress_stats": inputs_data["stress_stats"],
        "piper_env": {
            "sample_rate": piper_data["sample_rate"],
            "load_s": piper_data["load_s"],
            "peak_rss_mib": piper_data["peak_rss_mib"],
            "threads": piper_data["threads"],
            "unicode_form": piper_data["unicode_form"],
            "nfc_vs_nfd_check": piper_data["nfc_vs_nfd_check"],
        },
        "mms_env": {
            "sample_rate": mms_sr,
            "load_s": round(mms_load_s, 3),
            "peak_rss_mib": round(mms_peak_rss, 2),
            "threads": 1,
            "vocab_size": len(mms_vocab) if args.stage in ("both", "mms") else mms_vocab_size,
        },
        "whisper_env": {
            "model": "openai/whisper-small",
            "device": device,
            "load_s": round(w_load_s, 3),
            "asr_elapsed_s": round(time.perf_counter() - t_asr, 2),
        },
        "summary": summary,
        "by_subset": by_subset,
        "apos_ablation": {
            "piper_items_with_u2019": len(piper_data["apos_ablation"]),
            "piper_total_dropped_off": sum(x["dropped_off"] for x in piper_data["apos_ablation"]),
            "piper_total_dropped_on": sum(x["dropped_on"] for x in piper_data["apos_ablation"]),
            "mms_items_with_u2019": len(mms_apos_ablation),
            "mms_total_dropped_off": sum(x["dropped_off"] for x in mms_apos_ablation),
            "mms_total_dropped_on": sum(x["dropped_on"] for x in mms_apos_ablation),
        },
        "stress_compatibility": {
            "piper_controls": piper_data["stress_controls"],
            "mms_u0301_check": mms_u0301_check,
        },
        "showcase_ids": piper_data["showcase_ids"],
        "showcase": showcase,
        "all_rows": all_rows,
    }
    (OUT_DIR / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[Phase 2] COMPLETE! Summary:")
    for k, v in summary.items():
        print(f"  {k}: n={v['n']} dur={v['mean_duration_s']}s rtf={v['mean_rtf']} drop={v['total_dropped_chars']} (dig={v['dropped_digits']}, lat={v['dropped_latin']}) CER={v['asr_cer']} WER={v['asr_wer']} degen={v['degenerate_count']}")


if __name__ == "__main__":
    main()
