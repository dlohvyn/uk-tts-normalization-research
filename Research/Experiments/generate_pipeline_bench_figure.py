"""Generate readable stacked per-stage latency breakdown chart for the end-to-end TTS Frontend Pipeline."""

from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "File/Chapter_4/assets"
FONT = "Arial, DejaVu Sans, sans-serif"

INK = "#202b35"
STROKE = "#405363"
GRID = "#d4dce1"
SLATE = "#7a8c99"
LIGHT_BLUE = "#a8c5d9"
BLUE = "#5f87a8"
GREEN = "#78a88e"
AMBER = "#d39b5e"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def text(x: float, y: float, content: str, *, size: int = 18, anchor: str = "start",
         weight: int = 400, fill: str = INK) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
        f'fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{esc(content)}</text>'
    )


def main() -> None:
    rep = json.loads(
        (REPO_ROOT / "Research/Experiments/runs/exp06_pipeline_benchmark/report.json").read_text(encoding="utf-8")
    )
    chains = sorted(rep["chains"], key=lambda c: c["warm_total_latency"]["mean_ms"])

    short_labels = {
        "rule_based_dict_ukr": ("Rule-Based + Словник", "UkrPhon · 92,4 зап./с"),
        "cascade_dict_ukr": ("CustomCascade* + Словник", "UkrPhon · 38,0 зап./с"),
        "nemo_h2e_lil_ukr": ("NeMo-UK (h2e) + LilStressor", "UkrPhon · 22,4 зап./с"),
        "lilnorm_lil_espeak": ("LilNorm v10 + LilStressor", "eSpeak-UK · 14,6 зап./с"),
    }
    stages = [
        ("preprocessing", "Препроцесинг", SLATE),
        ("analysis", "Stanza (сегм.)", LIGHT_BLUE),
        ("normalization", "Нормалізація (TN)", BLUE),
        ("stress_marking", "Наголошування", GREEN),
        ("phonemization", "Фонемізація (G2P)", AMBER),
    ]

    w, h = 1080, 575
    x0, x1 = 290, 935
    span = x1 - x0
    vmax = 75.0

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="white"/>',
    ]

    # Clean 2-row legend at top
    row1 = stages[:3]
    row2 = stages[3:]
    for idx, (_, lbl, col) in enumerate(row1):
        lx = 165 + idx * 270
        parts.append(f'<rect x="{lx}" y="18" width="24" height="18" rx="3" fill="{col}" stroke="{STROKE}" stroke-width="0.8"/>')
        parts.append(text(lx + 32, 33, lbl, size=18))
    for idx, (_, lbl, col) in enumerate(row2):
        lx = 290 + idx * 290
        parts.append(f'<rect x="{lx}" y="48" width="24" height="18" rx="3" fill="{col}" stroke="{STROKE}" stroke-width="0.8"/>')
        parts.append(text(lx + 32, 63, lbl, size=18))

    # Vertical gridlines
    for tick in (0, 10, 20, 30, 40, 50, 60, 70):
        tx = x0 + (tick / vmax) * span
        parts.append(f'<line x1="{tx:.1f}" y1="106" x2="{tx:.1f}" y2="460" stroke="{GRID}" stroke-width="1.3"/>')
        parts.append(text(tx, 96, f"{tick}", size=17, anchor="middle", fill=STROKE))
    parts.append(f'<line x1="{x0}" y1="106" x2="{x0}" y2="460" stroke="{STROKE}" stroke-width="1.4"/>')

    parts.append(text((x0 + x1) / 2, 500, "Середня затримка прогрітого конвеєра за етапами (мс/запис, Core TEST, N = 1 100)", size=18, anchor="middle"))

    for i, c in enumerate(chains):
        ry = 128 + i * 82
        l1, l2 = short_labels[c["chain_id"]]
        parts.append(text(x0 - 14, ry + 18, l1, size=17, anchor="end", weight=600))
        parts.append(text(x0 - 14, ry + 41, l2, size=15, anchor="end", fill=STROKE))
        cur = x0
        for key, _, col in stages:
            val = c["warm_stages"][key]["mean_ms"]
            bw = (val / vmax) * span
            if bw >= 1.2:
                parts.append(f'<rect x="{cur:.1f}" y="{ry + 4}" width="{bw:.1f}" height="40" fill="{col}" stroke="{STROKE}" stroke-width="0.8"/>')
            if bw >= 44:
                parts.append(text(cur + bw / 2, ry + 30, f"{val:.1f}".replace(".", ","), size=15, anchor="middle", weight=600, fill="white" if col in (BLUE, SLATE) else INK))
            cur += bw
        mean_ms = c["warm_total_latency"]["mean_ms"]
        p95_ms = c["warm_total_latency"]["p95_ms"]
        parts.append(text(cur + 10, ry + 21, f"{mean_ms:.2f} мс".replace(".", ","), size=17, weight=600))
        parts.append(text(cur + 10, ry + 42, f"P95: {p95_ms:.1f} мс".replace(".", ","), size=15, fill=STROKE))

    parts.append(text(w / 2, 548, "*Прототип CustomCascade: 189 із 1 100 записів завершилися NormalizationPipelineError (середнє включає перервані запуски).", size=15, anchor="middle", fill=STROKE))
    parts.append("</svg>")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sp = OUT_DIR / "figure_4_exp06_pipeline_breakdown.svg"
    pp = OUT_DIR / "figure_4_exp06_pipeline_breakdown.png"
    sp.write_text("\n".join(parts), encoding="utf-8")
    subprocess.run(["/opt/homebrew/bin/rsvg-convert", "-z", "2", "-o", str(pp), str(sp)], check=True)
    print(f"Generated {sp.name} + {pp.name}")


if __name__ == "__main__":
    main()
