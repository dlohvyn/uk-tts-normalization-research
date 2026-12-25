"""Evaluate all HolosTTS ONNX-INT8 waveforms (330 WAVs) via Whisper-small
(CPU multi-thread for fast evaluation) and compute symmetric TN-normalized
ASR-CER/WER matching EXP-07 Phase 2.
"""

from __future__ import annotations

import json
import re
import time
import wave
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import AutoProcessor, WhisperForConditionalGeneration

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "Research/Experiments/runs/exp07_tts_signals"
WHISPER_DIR = Path.home() / ".cache/tts_signal_eval/whisper_small"
APOSTROPHES = ("\u2019", "\u02bc", "\u2018", "`")


def load_wav_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    wav = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if sr != 16000 and len(wav) > 0:
        n_out = int(round(len(wav) * 16000.0 / sr))
        wav = np.interp(np.linspace(0.0, 1.0, n_out, endpoint=False), np.linspace(0.0, 1.0, len(wav), endpoint=False), wav).astype(np.float32)
    return wav


def norm_text(s: str) -> str:
    s = s.lower().replace("\u0301", "")
    for ch in APOSTROPHES:
        s = s.replace(ch, "'")
    s = re.sub(r"[^\w\s'а-яіїєґ]", " ", s, flags=re.U)
    return re.sub(r"\s+", " ", s).strip()


def edit_dist(a: Any, b: Any) -> int:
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
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + (0 if ai == b[j - 1] else 1))
        prev = curr
    return prev[m]


def main() -> None:
    torch.set_num_threads(6)
    holos = json.loads((OUT_DIR / "holos_results.json").read_text(encoding="utf-8"))
    rows = holos["results"]
    proc = AutoProcessor.from_pretrained(str(WHISPER_DIR), local_files_only=True)
    model = WhisperForConditionalGeneration.from_pretrained(str(WHISPER_DIR), local_files_only=True).eval()
    print(f"[HolosTTS Whisper] Transcribing {len(rows)} WAVs (CPU, 6 threads)...")
    t0 = time.perf_counter()
    for idx, r in enumerate(rows, 1):
        wav = load_wav_16k(REPO_ROOT / r["wav_path"])
        if len(wav) < 400 or r["degenerate"]:
            hyp = ""
        else:
            feats = proc(wav, sampling_rate=16000, return_tensors="pt").input_features
            with torch.no_grad():
                ids = model.generate(feats, language="uk", task="transcribe", num_beams=1, do_sample=False, max_new_tokens=160)
            hyp = proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        r["asr_text"] = hyp
        ref_n = norm_text(r["gold_spoken"])
        hyp_n = norm_text(hyp)
        r["cer_dist"] = edit_dist(ref_n, hyp_n)
        r["cer_ref_len"] = len(ref_n)
        r["wer_dist"] = edit_dist(ref_n.split(), hyp_n.split())
        r["wer_ref_len"] = len(ref_n.split())
        if idx % 55 == 0 or idx == len(rows):
            print(f"  {idx}/{len(rows)} done ({time.perf_counter() - t0:.1f}s)")
    holos["whisper_elapsed_s"] = round(time.perf_counter() - t0, 2)
    holos["whisper_threads"] = 6
    (OUT_DIR / "holos_results.json").write_text(json.dumps(holos, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[HolosTTS Whisper] DONE.")


if __name__ == "__main__":
    main()
