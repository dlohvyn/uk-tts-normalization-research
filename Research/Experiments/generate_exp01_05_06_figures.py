"""Generate per-class reachability SVG+PNG figure for Chapter 4.3 at readable A4 scale."""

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
LIGHT_BLUE = "#a8c5d9"
GREEN = "#78a88e"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def fmt_uk(val: float, digits: int = 3) -> str:
    if abs(val) < 1e-9:
        return "0"
    if abs(val - 1.0) < 1e-9:
        return "1"
    return f"{val:.{digits}f}".replace(".", ",")


def text(x: float, y: float, content: str, *, size: int = 19, anchor: str = "start",
         weight: int = 400, fill: str = INK) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
        f'fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{esc(content)}</text>'
    )


def save_fig(name: str, svg: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sp = OUT_DIR / f"{name}.svg"
    pp = OUT_DIR / f"{name}.png"
    sp.write_text(svg, encoding="utf-8")
    subprocess.run(["/opt/homebrew/bin/rsvg-convert", "-z", "2", "-o", str(pp), str(sp)], check=True)
    print(f"Generated {sp.name} + {pp.name}")


def fig_exp01_class_reachability(r1: dict) -> None:
    """Core TEST per-class recall: ALL (root+nested) vs ROOT (maximal only)."""
    pc = r1["core_text_only"]["per_class"]
    classes = sorted(pc, key=lambda c: pc[c]["all_recall"], reverse=True)
    w, h = 1100, 760
    x0, x1 = 260, 1015
    span = x1 - x0

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="white"/>',
        f'<rect x="195" y="22" width="26" height="19" rx="3" fill="{GREEN}" stroke="{STROKE}" stroke-width="0.9"/>',
        text(230, 38, "ALL кандидати (кореневі + вкладені)", size=19),
        f'<rect x="645" y="22" width="26" height="19" rx="3" fill="{LIGHT_BLUE}" stroke="{STROKE}" stroke-width="0.9"/>',
        text(680, 38, "ROOT (лише максимальні інтервали)", size=19),
    ]
    for tick in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        tx = x0 + tick * span
        parts.append(f'<line x1="{tx:.1f}" y1="84" x2="{tx:.1f}" y2="700" stroke="{GRID}" stroke-width="1.3"/>')
        lbl = "0" if tick == 0.0 else ("1" if tick == 1.0 else f"{tick:.1f}".replace(".", ","))
        parts.append(text(tx, 72, lbl, size=18, anchor="middle", fill=STROKE))
    parts.append(f'<line x1="{x0}" y1="84" x2="{x0}" y2="700" stroke="{STROKE}" stroke-width="1.4"/>')
    parts.append(text((x0 + x1) / 2, 740, "Повнота точного збігу меж (Recall) на Core TEST text-only", size=19, anchor="middle"))

    for i, c in enumerate(classes):
        ry = 95 + i * 46
        st = pc[c]
        parts.append(text(x0 - 14, ry + 24, f"{c} (n={st['gold']})", size=17, anchor="end", weight=500))
        for off, key, col in ((2, "all_recall", GREEN), (20, "root_recall", LIGHT_BLUE)):
            v = st[key]
            bw = v * span
            parts.append(f'<rect x="{x0}" y="{ry + off}" width="{bw:.1f}" height="15" fill="{col}" stroke="{STROKE}" stroke-width="0.7"/>')
            parts.append(text(x0 + bw + 7, ry + off + 13, fmt_uk(v, 3), size=15, weight=500))
    parts.append("</svg>")
    save_fig("figure_4_exp01_class_reachability", "\n".join(parts))


def main() -> None:
    r1 = json.loads((REPO_ROOT / "Research/Experiments/runs/exp01_compositional_detector/report.json").read_text(encoding="utf-8"))
    fig_exp01_class_reachability(r1)


if __name__ == "__main__":
    main()
