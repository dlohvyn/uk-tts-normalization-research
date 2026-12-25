"""Generate publication-grade signal analysis figure in a clean vertical 2-row A4 layout:
  Top half (full width): STFT spectrograms (Piper uk_UA NFD, 22,05 kHz):
           А1. raw_identity vs А2. LilNormalizer + LilStressor on a DATE sentence («6.2.2025»).
  Bottom half (side by side): Grouped bar charts across all 3 TTS backends & 4 frontends (N = 55):
           Б1. Objective ASR-WER_tn (%, Whisper-small, lower is better)
           Б2. Dropped OOV characters of TTS vocab (lower is better).
"""

from __future__ import annotations

import base64
import html
import json
import struct
import subprocess
import wave
import zlib
from pathlib import Path

import numpy as np
from scipy.signal import spectrogram

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = REPO_ROOT / "Research/Experiments/runs/exp07_tts_signals"
REPORT_PATH = RUN_DIR / "report.json"
OUT_DIR = REPO_ROOT / "File/Chapter_4/assets"

FONT = "Arial, DejaVu Sans, sans-serif"
INK = "#202b35"
STROKE = "#405363"
GRID = "#d4dce1"
BLUE = "#5f87a8"
GREEN = "#78a88e"
AMBER = "#d39b5e"
CORAL = "#c46d5e"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def uk(val: float, digits: int = 1) -> str:
    return f"{val:.{digits}f}".replace(".", ",")


def text_el(x: float, y: float, s: str, size: float = 16, anchor: str = "start",
            weight: int = 400, fill: str = INK) -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}" fill="{fill}">{esc(s)}</text>')


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0, sr


def rgb_png_b64(img_rgb: np.ndarray) -> str:
    h, w, _ = img_rgb.shape
    raw_rows = b"".join(b"\x00" + img_rgb[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw_rows, level=6))
           + chunk(b"IEND", b""))
    return base64.b64encode(png).decode("ascii")


def spec_to_b64(wav: np.ndarray, sr: int, max_t: float, max_hz: float = 8000.0,
                out_w: int = 920, out_h: int = 180) -> str:
    pad_n = max(len(wav), int(round(max_t * sr)))
    padded = np.zeros(pad_n, dtype=np.float32)
    padded[: len(wav)] = wav
    f, _t, sxx = spectrogram(padded, fs=sr, nperseg=512, noverlap=400)
    mask = f <= max_hz
    db = 10.0 * np.log10(np.maximum(sxx[mask], 1e-10))
    norm = np.clip((db - (-90.0)) / ((-22.0) - (-90.0)), 0.0, 1.0)[::-1, :]
    yi = np.linspace(0, norm.shape[0] - 1, out_h).astype(int)
    xi = np.linspace(0, norm.shape[1] - 1, out_w).astype(int)
    v = norm[yi[:, None], xi[None, :]]
    stops = np.array([
        [0.00, 26, 36, 48],
        [0.32, 54, 92, 126],
        [0.62, 108, 160, 146],
        [0.85, 220, 170, 96],
        [1.00, 250, 240, 215],
    ])
    rgb = np.empty((out_h, out_w, 3), dtype=np.uint8)
    for c in range(3):
        rgb[:, :, c] = np.interp(v, stops[:, 0], stops[:, c + 1]).astype(np.uint8)
    return rgb_png_b64(rgb)


def main() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    summary = report["summary_tn"]
    h_sum = report["holos_summary_tn"]

    sc = next((x for x in report["top_showcases"] if x["primary_class"] == "DATE"), report["top_showcases"][0])
    sid = sc["id"]

    raw_wav, sr = read_wav(RUN_DIR / f"wav_piper/raw_identity__{sid}.wav")
    norm_wav, _ = read_wav(RUN_DIR / f"wav_piper/lilnorm_stress__{sid}.wav")
    raw_dur = len(raw_wav) / sr
    norm_dur = len(norm_wav) / sr
    max_t = max(raw_dur, norm_dur) * 1.04

    img_raw = spec_to_b64(raw_wav, sr, max_t)
    img_norm = spec_to_b64(norm_wav, sr, max_t)

    W, H = 1100, 920
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<rect width="{W}" height="{H}" fill="white"/>',
    ]

    # Top half: full-width spectrograms А1 and А2
    sx, sw, sh = 95, 965, 160
    y_a1 = 44
    parts.append(text_el(sx, y_a1 - 12, f"А1. Без нормалізації (raw_identity): {uk(raw_dur, 2)} с — «{sc['raw_text']}»", size=17, weight=600))
    parts.append(f'<image x="{sx}" y="{y_a1}" width="{sw}" height="{sh}" preserveAspectRatio="none" href="data:image/png;base64,{img_raw}"/>')
    parts.append(f'<rect x="{sx}" y="{y_a1}" width="{sw}" height="{sh}" fill="none" stroke="{STROKE}" stroke-width="1.2"/>')

    end_x = sx + (raw_dur / max_t) * sw
    parts.append(f'<line x1="{end_x:.1f}" y1="{y_a1}" x2="{end_x:.1f}" y2="{y_a1 + sh}" stroke="{AMBER}" stroke-width="2" stroke-dasharray="6,4"/>')
    box_w = sx + sw - end_x - 24
    parts.append(f'<rect x="{end_x + 12:.1f}" y="{y_a1 + 22}" width="{box_w:.1f}" height="64" rx="5" fill="#1a2430" fill-opacity="0.86"/>')
    parts.append(text_el(end_x + 26, y_a1 + 48, "Пропущена дата (усі цифри втрачено)", size=16, fill="#f7dca4", weight=600))
    parts.append(text_el(end_x + 26, y_a1 + 72, f"Whisper: «{sc['raw_asr']}»", size=15, fill="white"))
    for hz in (0, 4000, 8000):
        yy = y_a1 + sh - (hz / 8000.0) * sh
        parts.append(text_el(sx - 10, yy + 5, f"{hz // 1000} кГц" if hz else "0", size=15, anchor="end", fill=STROKE))

    y_a2 = 248
    parts.append(text_el(sx, y_a2 - 12, f"А2. TTS Frontend (LilNormalizer + LilStressor, NFD): {uk(norm_dur, 2)} с (Δ = +{uk(norm_dur - raw_dur, 2)} с)", size=17, weight=600))
    parts.append(f'<image x="{sx}" y="{y_a2}" width="{sw}" height="{sh}" preserveAspectRatio="none" href="data:image/png;base64,{img_norm}"/>')
    parts.append(f'<rect x="{sx}" y="{y_a2}" width="{sw}" height="{sh}" fill="none" stroke="{STROKE}" stroke-width="1.2"/>')
    parts.append(f'<rect x="{sx + 14}" y="{y_a2 + 12}" width="640" height="32" rx="5" fill="#1a2430" fill-opacity="0.86"/>')
    parts.append(text_el(sx + 26, y_a2 + 34, f"Whisper: «{sc['lilnorm_asr']}»", size=15.5, fill="white", weight=600))
    for hz in (0, 4000, 8000):
        yy = y_a2 + sh - (hz / 8000.0) * sh
        parts.append(text_el(sx - 10, yy + 5, f"{hz // 1000} кГц" if hz else "0", size=15, anchor="end", fill=STROKE))
    for sec in range(0, int(max_t) + 1):
        xx = sx + (sec / max_t) * sw
        if xx <= sx + sw + 2:
            parts.append(f'<line x1="{xx:.1f}" y1="{y_a2 + sh}" x2="{xx:.1f}" y2="{y_a2 + sh + 6}" stroke="{STROKE}" stroke-width="1.2"/>')
            parts.append(text_el(xx, y_a2 + sh + 24, f"{sec},0 с", size=15, anchor="middle", fill=STROKE))
    parts.append(text_el(sx + sw / 2, y_a2 + sh + 48, "Час сигналу, с (Piper uk_UA, 22 050 Гц)", size=16, anchor="middle", fill=STROKE))

    # Divider
    parts.append(f'<line x1="40" y1="478" x2="{W - 40}" y2="478" stroke="{GRID}" stroke-width="1.4"/>')

    # Shared legend for bottom half (Б1 & Б2)
    leg_items = [
        ("HolosTTS INT8 (24 кГц, ipa-uk)", GREEN),
        ("Piper uk_UA (22,05 кГц, NFD)", BLUE),
        ("MMS-TTS-UKR (16 кГц)", AMBER),
    ]
    lx_start = 88
    for idx, (lbl, col) in enumerate(leg_items):
        lx = lx_start + idx * 335
        parts.append(f'<rect x="{lx}" y="494" width="22" height="16" rx="3" fill="{col}" stroke="{STROKE}" stroke-width="0.8"/>')
        parts.append(text_el(lx + 30, 508, lbl, size=16, weight=500))

    # Bottom half: Б1 (left) and Б2 (right)
    cats = ["raw_identity", "Rule-Based", "NeMo (h2e)", "LilNorm"]
    p_keys = ["piper_uk_medium__raw_identity", "piper_uk_medium__rule_based_stress",
              "piper_uk_medium__nemo_uk_stress", "piper_uk_medium__lilnorm_stress"]
    m_keys = ["mms_tts_ukr__raw_identity", "mms_tts_ukr__rule_based_plain",
              "mms_tts_ukr__nemo_uk_plain", "mms_tts_ukr__lilnorm_plain"]
    h_keys = ["raw_identity_ipa", "rule_based_ipa", "nemo_uk_ipa", "lilnorm_ipa"]

    def draw_bars3(bx: float, bw: float, top_y: float, plot_h: float, title: str,
                   va: list[float], vb: list[float], vc: list[float],
                   ymax: float, yticks: list[float], fmt_fn,
                   ca: str, cb: str, cc: str) -> None:
        parts.append(text_el(bx + bw / 2, top_y - 16, title, size=17, anchor="middle", weight=600))
        for yv in yticks:
            yy = top_y + plot_h - (yv / ymax) * plot_h
            parts.append(f'<line x1="{bx}" y1="{yy:.1f}" x2="{bx + bw}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1.1"/>')
            parts.append(text_el(bx - 10, yy + 5, fmt_fn(yv), size=14.5, anchor="end", fill=STROKE))
        parts.append(f'<line x1="{bx}" y1="{top_y + plot_h}" x2="{bx + bw}" y2="{top_y + plot_h}" stroke="{STROKE}" stroke-width="1.4"/>')
        grp_w = bw / len(cats)
        bar_w = 29
        gap = 3
        for i, cat in enumerate(cats):
            cx = bx + grp_w * (i + 0.5)
            offs = (-1.5 * bar_w - gap, -0.5 * bar_w, 0.5 * bar_w + gap)
            for off, val, col in zip(offs, (va[i], vb[i], vc[i]), (ca, cb, cc)):
                bh = (val / ymax) * plot_h
                by = top_y + plot_h - bh
                parts.append(f'<rect x="{cx + off:.1f}" y="{by:.1f}" width="{bar_w}" height="{max(1.5, bh):.1f}" fill="{col}" stroke="{STROKE}" stroke-width="0.7"/>')
                parts.append(text_el(cx + off + bar_w / 2, by - 6, fmt_fn(val), size=13, anchor="middle", weight=600))
            parts.append(text_el(cx, top_y + plot_h + 24, cat, size=15.5, anchor="middle", fill=INK))

    draw_bars3(
        bx=80, bw=445, top_y=564, plot_h=270,
        title="Б1. Зворотний ASR-WER_tn (Whisper-small, ↓ краще)",
        va=[h_sum[k]["asr_wer_tn"] * 100.0 for k in h_keys],
        vb=[summary[k]["asr_wer_tn"] * 100.0 for k in p_keys],
        vc=[summary[k]["asr_wer_tn"] * 100.0 for k in m_keys],
        ymax=92.0, yticks=[0, 20, 40, 60, 80],
        fmt_fn=lambda v: f"{uk(v, 0)}%",
        ca=GREEN, cb=BLUE, cc=AMBER,
    )
    draw_bars3(
        bx=615, bw=445, top_y=564, plot_h=270,
        title="Б2. Втрачені OOV-символи словника (N = 55, ↓ краще)",
        va=[h_sum[k]["total_dropped"] for k in h_keys],
        vb=[summary[k]["total_dropped"] for k in p_keys],
        vc=[summary[k]["total_dropped"] for k in m_keys],
        ymax=285.0, yticks=[0, 50, 100, 150, 200, 250],
        fmt_fn=lambda v: f"{int(round(v))}",
        ca=GREEN, cb=BLUE, cc=AMBER,
    )

    parts.append(text_el(
        W / 2, 896,
        "Примітка: ASR-WER_tn є об’єктивним проксі-показником розбірливості вербалізації (цифри ITN Whisper симетрично перевербалізовано); не замінює MOS.",
        size=14, anchor="middle", fill=STROKE,
    ))
    parts.append("</svg>")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sp = OUT_DIR / "figure_4_exp07_signal_analysis.svg"
    pp = OUT_DIR / "figure_4_exp07_signal_analysis.png"
    sp.write_text("\n".join(parts), encoding="utf-8")
    subprocess.run(["/opt/homebrew/bin/rsvg-convert", "-z", "2", "-o", str(pp), str(sp)], check=True)
    print(f"Generated {sp.name} + {pp.name} | showcase={sid} ({sc['primary_class']})")


if __name__ == "__main__":
    main()
