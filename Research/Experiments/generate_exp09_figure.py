"""Generate vertically stacked two-panel Pareto synthesis chart for Chapter 4.9.

Stacked full-width panels (Core TEST on top, Extension TEST below) ensure crisp
readability and zero label overlap on A4 portrait pages.
"""

from __future__ import annotations

import html
import json
import math
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "File/Chapter_4/assets"
FONT = "Arial, DejaVu Sans, sans-serif"

INK = "#202b35"
STROKE = "#405363"
GRID = "#d4dce1"
BLUE = "#5f87a8"
LIGHT_BLUE = "#8fb3cc"
GREEN = "#6fa388"
AMBER = "#d39b5e"
CORAL = "#c46d63"
SLATE = "#7d8c96"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def text(x: float, y: float, content: str, *, size: int = 17, anchor: str = "start",
         weight: int = 400, fill: str = INK) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
        f'fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{esc(content)}</text>'
    )


def main() -> None:
    c4 = json.loads(
        (REPO_ROOT / "Research/Experiments/runs/exp04_core_text_only_merged/report.json").read_text(encoding="utf-8")
    )["configs"]

    # Verified EM_apos values from Tables 4.14–4.15 (deterministic methods unchanged).
    # Tuple: id, label, core_em_apos, ext_em_apos, c4_key, color, (dx,dy,anchor)_core, (dx,dy,anchor)_ext
    points = [
        ("rule_based", "UK-Rule-Based-TN", 0.7427, 0.1510, "rule_based", BLUE, (16, 6, "start"), (-6, 30, "start")),
        ("det_routed", "NeMo det_routed", 0.5636, 0.1497, "nemo_uk_deterministic_routed", LIGHT_BLUE, (0, -24, "middle"), (0, -26, "middle")),
        ("rules", "NeMo rules", 0.5273, 0.1224, "nemo_uk_rules", SLATE, (-26, 34, "end"), (-26, 32, "end")),
        ("h2e", "NeMo hybrid (h2e*)", 0.5636, 0.1347, "nemo_uk_hybrid_spacy_pll_h2e", GREEN, (0, -34, "middle"), (24, -30, "start")),
        ("hybrid_pll", "NeMo hybrid_pll", 0.5564, 0.1333, "nemo_uk_hybrid_pll", "#98c1ad", (0, 42, "middle"), (0, 42, "middle")),
        ("lilnorm", "LilNormalizer-UK (v10)", 0.7000, 0.4272, "lilnormalizer_uk_v10", AMBER, (20, 6, "start"), (20, 6, "start")),
        ("gemma", "Gemma-3-270M-UK", 0.5991, 0.3782, "gemma_3_270m_uk_verbalizer", CORAL, (0, -26, "middle"), (-22, 6, "end")),
    ]

    w, h = 1080, 930
    px0, px1 = 115, 1025
    x_min_log, x_max_log = math.log10(0.75), math.log10(1050.0)
    ticks_x = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]

    def map_x(ms: float) -> float:
        return px0 + (math.log10(max(ms, 0.75)) - x_min_log) / (x_max_log - x_min_log) * (px1 - px0)

    def radius(rss_mib: float) -> float:
        return max(8.0, min(28.0, math.sqrt(rss_mib) * 0.65))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="white"/>',
    ]

    # Top RSS size legend
    parts.append(text(155, 44, "Розмір маркера ∝ √Peak RSS (Core TEST):", size=17, fill=STROKE, weight=500))
    for lx, rss, lbl in ((545, 37, "~37 МіБ"), (695, 228, "~228 МіБ"), (865, 1689, "~1,7 ГіБ")):
        r = radius(rss)
        parts.append(f'<circle cx="{lx}" cy="39" r="{r:.1f}" fill="#cbd6de" fill-opacity="0.72" stroke="{STROKE}" stroke-width="1.1"/>')
        parts.append(text(lx + r + 8, 45, lbl, size=16, fill=STROKE))

    panel_specs = [
        ("А. Core TEST text-only (N = 1 100): EM_apos", 112, 422, 0.0, 0.85, [0.0, 0.2, 0.4, 0.6, 0.8], 2),
        ("Б. Extension TEST (N = 735): EM_apos", 514, 812, 0.0, 0.55, [0.0, 0.1, 0.2, 0.3, 0.4, 0.5], 3),
    ]

    for title, y_top, y_bot, y_min, y_max, ticks_y, val_idx in panel_specs:
        parts.append(text((px0 + px1) / 2, y_top - 16, title, size=19, anchor="middle", weight=600))

        def map_y(val: float) -> float:
            return y_bot - ((val - y_min) / (y_max - y_min)) * (y_bot - y_top)

        for ty_v in ticks_y:
            ty = map_y(ty_v)
            parts.append(f'<line x1="{px0}" y1="{ty:.1f}" x2="{px1}" y2="{ty:.1f}" stroke="{GRID}" stroke-width="1.2"/>')
            ylbl = "0" if ty_v == 0.0 else f"{ty_v:.1f}".replace(".", ",")
            parts.append(text(px0 - 12, ty + 6, ylbl, size=16, anchor="end", fill=STROKE))

        for tx_v in ticks_x:
            tx = map_x(float(tx_v))
            parts.append(f'<line x1="{tx:.1f}" y1="{y_top}" x2="{tx:.1f}" y2="{y_bot}" stroke="{GRID}" stroke-width="1.1" stroke-dasharray="3,4"/>')
            parts.append(text(tx, y_bot + 24, str(tx_v), size=15.5, anchor="middle", fill=STROKE))

        parts.append(f'<line x1="{px0}" y1="{y_bot}" x2="{px1}" y2="{y_bot}" stroke="{STROKE}" stroke-width="1.5"/>')
        parts.append(f'<line x1="{px0}" y1="{y_top}" x2="{px0}" y2="{y_bot}" stroke="{STROKE}" stroke-width="1.5"/>')
        ymid = (y_top + y_bot) / 2
        parts.append(f'<text x="38" y="{ymid:.1f}" font-family="{FONT}" font-size="18" fill="{INK}" text-anchor="middle" transform="rotate(-90 38 {ymid:.1f})">EM_apos</text>')

        ordered = sorted(points, key=lambda p: c4[p[4]]["performance"]["effective_peak_rss_mib"], reverse=True)
        for p in ordered:
            _, lbl, core_v, ext_v, ckey, col, off_c, off_e = p
            val = core_v if val_idx == 2 else ext_v
            lat = c4[ckey]["performance"]["latency"]["mean_ms"]
            rss = c4[ckey]["performance"]["effective_peak_rss_mib"]
            cx = map_x(lat)
            cy = map_y(val)
            r = radius(rss)
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{col}" fill-opacity="0.82" stroke="{STROKE}" stroke-width="1.3"/>')
            dx, dy, anch = off_c if val_idx == 2 else off_e
            parts.append(text(cx + dx, cy + dy, lbl, size=16.5, anchor=anch, weight=600, fill=INK))

    parts.append(text((px0 + px1) / 2, 865, "Середня затримка нормалізатора, мс/запис (логарифмічна шкала, CPU, 1 потік)", size=18, anchor="middle"))
    parts.append(text(w / 2, 906, "*На Extension TEST використано виміряний EM профілю h1 (0,135); на Core TEST профілі h1 і h2e еквівалентні (0/1 100 розбіжностей).", size=14.5, anchor="middle", fill=STROKE))
    parts.append("</svg>")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sp = OUT_DIR / "figure_4_exp09_synthesis_matrix.svg"
    pp = OUT_DIR / "figure_4_exp09_synthesis_matrix.png"
    sp.write_text("\n".join(parts), encoding="utf-8")
    subprocess.run(["/opt/homebrew/bin/rsvg-convert", "-z", "2", "-o", str(pp), str(sp)], check=True)
    print(f"Generated {sp.name} + {pp.name}")


if __name__ == "__main__":
    main()
