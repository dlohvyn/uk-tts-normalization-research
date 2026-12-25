"""EXP-07 Phase 3: Synthesize the exact same EXP-07 stratified inputs (N = 55
Core+Ext + 6 stress controls) with HolosTTS (`patriotyk/HolosTTS/onnx-int8`,
24 kHz, u8s8 INT8 quantized ONNX Runtime, CPU, 1 thread).

Tests:
  1. raw_identity -> ipa_uk -> HolosTTS
  2. rule_based + UkrWordStress -> ipa_uk -> HolosTTS
  3. nemo_uk (h2e) + LilStressor-UK v17 -> ipa_uk -> HolosTTS
  4. lilnormalizer_uk v10 + LilStressor-UK v17 -> ipa_uk -> HolosTTS
  5. G2P-adapter ablation (on lilnorm + LilStressor, N = 55):
     - ukrainian_phonemizer (raw, no symbol adapter)
     - ukrainian_phonemizer (with IPA symbol adapter -> HolosTTS vocab)
     vs ipa_uk (baseline training frontend)
  6. 6 Ukrainian heteronym stress controls (plain vs LilStressor U+0301 -> ipa_uk)

Saves:
  - Research/Experiments/runs/exp07_tts_signals/wav_holos/*.wav
  - Research/Experiments/runs/exp07_tts_signals/samples/holos_*.wav
  - Research/Experiments/runs/exp07_tts_signals/holos_results.json
"""

from __future__ import annotations

import json
import math
import resource
import sys
import time
import wave
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "Research/Experiments/runs/exp07_tts_signals"
HOLOS_DIR = Path.home() / ".cache/tts_signal_eval/holos_onnx_int8"
HOLOS_SRC = Path.home() / ".cache/tts_signal_eval/holos_src"

sys.path.insert(0, str(HOLOS_SRC))
sys.path.insert(0, str(REPO_ROOT / "Research/Methods/External/ukrainian-tts-preprocessing"))

from holos_onnx import HolosTTS  # noqa: E402
from ipa_uk import ipa as ipa_uk_fn  # noqa: E402
from src.phonemizer import UkrainianPhonemizer  # noqa: E402

APOSTROPHES = ("\u2019", "\u02bc", "\u2018", "`")


def safe_ipa_uk(text: str) -> str:
    s = text.replace("–", "—")
    for ch in APOSTROPHES:
        s = s.replace(ch, "'")
    try:
        return ipa_uk_fn(s, check_accent=False)
    except Exception:
        return ipa_uk_fn(s.replace("\u0301", ""), check_accent=False)


def adapt_ukr_phonemizer_to_holos(phon: str) -> str:
    """Minimal symbol adapter from lang-uk ukrainian_phonemizer to HolosTTS/ipa-uk vocab."""
    rep = (
        ("'", "ˈ"),
        ("ʣ", "d\u0361z"),
        ("ʦ", "t\u0361s"),
        ("ʤ", "d\u0361ʒ"),
        ("ʧ", "t\u0361ʃ"),
        ("v", "ʋ"),
        ("w", "u\u032f"),
        ("o", "ɔ"),
        ("ɑ", "a"),
        ("–", "—"),
    )
    out = phon
    for a, b in rep:
        out = out.replace(a, b)
    return out


def count_dropped(text: str, vocab_set: set[str]) -> dict[str, int]:
    dropped = {"digits": 0, "latin": 0, "stress_u0301": 0, "ipa_oov": 0, "other": 0}
    for ch in text:
        if ch in vocab_set:
            continue
        if ch.isdigit():
            dropped["digits"] += 1
        elif ("a" <= ch <= "z") or ("A" <= ch <= "Z"):
            dropped["latin"] += 1
        elif ch == "\u0301":
            dropped["stress_u0301"] += 1
        elif ch in "ʣʦʤʧ":
            dropped["ipa_oov"] += 1
        elif ch in " \t\n":
            continue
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


def main() -> None:
    inputs_data = json.loads((OUT_DIR / "inputs.json").read_text(encoding="utf-8"))
    piper_data = json.loads((OUT_DIR / "piper_results.json").read_text(encoding="utf-8"))
    items = inputs_data["items"]
    core_ext = [it for it in items if it["subset"] != "stress_control"]
    stress_items = [it for it in items if it["subset"] == "stress_control"]

    wav_dir = OUT_DIR / "wav_holos"
    samples_dir = OUT_DIR / "samples"
    wav_dir.mkdir(exist_ok=True)
    samples_dir.mkdir(exist_ok=True)

    cfg = json.loads((HOLOS_DIR / "holos_onnx.json").read_text(encoding="utf-8"))
    vocab_set = set(cfg["vocab"])
    sr = int(cfg["sample_rate"])

    so = ort.SessionOptions()
    so.intra_op_num_threads = 1
    so.inter_op_num_threads = 1
    print("[HolosTTS] Loading onnx-int8 bundle (CPU, 1 thread)...")
    t_load = time.perf_counter()
    model = HolosTTS(HOLOS_DIR, streaming=False, providers=["CPUExecutionProvider"], session_options=so)
    load_s = time.perf_counter() - t_load
    voices = model.list_voices()
    voice = voices[0]
    print(f"  Loaded in {load_s:.2f}s, sr={sr}, voices={voices}, chosen={voice}")

    def synth_phon(phonemes: str) -> tuple[np.ndarray, dict[str, Any]]:
        dropped = count_dropped(phonemes, vocab_set)
        filtered = "".join(ch for ch in phonemes if ch in vocab_set).strip()
        if not filtered:
            wav = np.zeros(0, dtype=np.float32)
            sm = signal_metrics(wav, sr)
            sm["synth_ms"] = 0.0
            sm["rtf"] = None
            sm["dropped"] = dropped
            sm["phoneme_len"] = 0
            sm["error"] = "EMPTY_INPUT"
            return wav, sm
        t0 = time.perf_counter()
        try:
            audio = model.generate(filtered, voice=voice, speed=1.0)
        except Exception as exc:
            wav = np.zeros(0, dtype=np.float32)
            sm = signal_metrics(wav, sr)
            sm["synth_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
            sm["rtf"] = None
            sm["dropped"] = dropped
            sm["phoneme_len"] = len(filtered)
            sm["error"] = str(exc)[:220]
            return wav, sm
        synth_ms = (time.perf_counter() - t0) * 1000.0
        wav = np.asarray(audio, dtype=np.float32).squeeze()
        sm = signal_metrics(wav, sr)
        sm["synth_ms"] = round(synth_ms, 2)
        sm["rtf"] = round((synth_ms / 1000.0) / sm["duration_s"], 4) if sm["duration_s"] > 0 else None
        sm["dropped"] = dropped
        sm["phoneme_len"] = len(filtered)
        sm["error"] = None
        return wav, sm

    # Warmup
    _ = synth_phon(safe_ipa_uk("Приві\u0301т, це те\u0301стове ре\u0301чення."))

    # 4 main conditions via ipa_uk + 2 G2P-adapter ablations on lilnorm_stress
    conds = [
        ("raw_identity_ipa", lambda it: safe_ipa_uk(it["raw_text"])),
        ("rule_based_ipa", lambda it: safe_ipa_uk(it["stressed"]["rule_based_dict"])),
        ("nemo_uk_ipa", lambda it: safe_ipa_uk(it["stressed"]["nemo_uk_lil"])),
        ("lilnorm_ipa", lambda it: safe_ipa_uk(it["stressed"]["lilnorm_lil"])),
        ("lilnorm_ukrphon_raw", lambda it: UkrainianPhonemizer.phonemize(it["stressed"]["lilnorm_lil"].replace("\u2019", "'"))),
        ("lilnorm_ukrphon_adapted", lambda it: adapt_ukr_phonemizer_to_holos(UkrainianPhonemizer.phonemize(it["stressed"]["lilnorm_lil"].replace("\u2019", "'")))),
    ]

    results: list[dict[str, Any]] = []
    for cname, g2p_fn in conds:
        print(f"  Synthesizing HolosTTS condition: {cname} ({len(core_ext)} items)...")
        for it in core_ext:
            t_g2p = time.perf_counter()
            phon = g2p_fn(it)
            g2p_ms = (time.perf_counter() - t_g2p) * 1000.0
            wav, sm = synth_phon(phon)
            sm["g2p_ms"] = round(g2p_ms, 2)
            wpath = wav_dir / f"{cname}__{it['id']}.wav"
            save_wav_i16(wpath, wav, sr)
            results.append({
                "backend": "holos_tts_int8",
                "condition": cname,
                "id": it["id"],
                "subset": it["subset"],
                "primary_class": it["primary_class"],
                "input_text": phon,
                "gold_spoken": it["gold_spoken"],
                "wav_path": str(wpath.relative_to(REPO_ROOT)),
                **sm,
            })

    # Stress controls (plain vs LilStressor U+0301 -> ipa_uk)
    stress_results: list[dict[str, Any]] = []
    for it in stress_items:
        for mode, txt in [("plain", it["raw_text"]), ("lilstressor_u0301", it["stressed"]["raw_lil"])]:
            phon = safe_ipa_uk(txt)
            wav, sm = synth_phon(phon)
            wpath = wav_dir / f"stress_{mode}__{it['id']}.wav"
            save_wav_i16(wpath, wav, sr)
            stress_results.append({
                "backend": "holos_tts_int8",
                "id": it["id"],
                "word": it["word"],
                "mode": mode,
                "text": txt,
                "phonemes": phon,
                "wav_path": str(wpath.relative_to(REPO_ROOT)),
                **sm,
            })

    # Save showcase samples
    for sid in piper_data["showcase_ids"] + ["tn-ee72f4b1aedd488ebeee5b6cce727eee"]:
        for cname in ("raw_identity_ipa", "rule_based_ipa", "nemo_uk_ipa", "lilnorm_ipa", "lilnorm_ukrphon_raw", "lilnorm_ukrphon_adapted"):
            src = wav_dir / f"{cname}__{sid}.wav"
            dst = samples_dir / f"holos_{sid}__{cname}.wav"
            if src.exists():
                dst.write_bytes(src.read_bytes())

    peak_rss_mib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)
    payload = {
        "backend": "holos_tts_int8",
        "model_dir": str(HOLOS_DIR),
        "sample_rate": sr,
        "voice": voice,
        "voices_available": voices,
        "load_s": round(load_s, 3),
        "peak_rss_mib": round(peak_rss_mib, 2),
        "threads": 1,
        "quantization": cfg.get("quantization"),
        "results": results,
        "stress_controls": stress_results,
    }
    (OUT_DIR / "holos_results.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    g = defaultdict(list)
    for r in results:
        g[r["condition"]].append(r)
    print(f"[HolosTTS] DONE. Peak RSS={peak_rss_mib:.1f} MiB")
    for c, rows in g.items():
        rtfs = [r["rtf"] for r in rows if r["rtf"] is not None]
        print(f"  {c}: n={len(rows)} err={sum(1 for r in rows if r.get('error'))} dur={np.mean([r['duration_s'] for r in rows]):.2f}s rtf={np.mean(rtfs) if rtfs else 0.0:.3f} drop={sum(r['dropped']['total'] for r in rows)} (dig={sum(r['dropped']['digits'] for r in rows)}, ipa_oov={sum(r['dropped']['ipa_oov'] for r in rows)}) degen={sum(r['degenerate'] for r in rows)}")


if __name__ == "__main__":
    main()
