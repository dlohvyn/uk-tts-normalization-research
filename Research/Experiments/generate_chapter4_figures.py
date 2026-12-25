"""Generate Chapter 4 SVG and high-DPI PNG figures directly from saved reports.

Publication-grade A4-friendly proportions (viewBox width 1060-1120 px rendered at 2x
via rsvg-convert -> >=2120 px crisp PNG, ensuring 9.5-11.5 pt effective label sizes).
Matches the neutral academic palette (#202b35 / #405363 / #d4dce1) and Ukrainian decimal
comma convention.
"""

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
BLUE = "#5f87a8"
LIGHT_BLUE = "#a8c5d9"
GREEN = "#78a88e"
AMBER = "#d39b5e"
CORAL = "#c46d63"


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def apos(s: str | None) -> str | None:
    return s.replace("'", "\u2019") if s is not None else None


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def fmt_uk(val: float, digits: int = 3, signed: bool = False) -> str:
    if not signed:
        if abs(val) < 1e-9:
            return "0"
        if abs(val - 1.0) < 1e-9:
            return "1"
    s = f"{val:+.{digits}f}" if signed else f"{val:.{digits}f}"
    return s.replace("-", "\u2212").replace(".", ",")


def save_fig(name: str, svg: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg_path = OUT_DIR / f"{name}.svg"
    png_path = OUT_DIR / f"{name}.png"
    svg_path.write_text(svg, encoding="utf-8")
    subprocess.run(
        ["/opt/homebrew/bin/rsvg-convert", "-z", "2", "-o", str(png_path), str(svg_path)],
        check=True,
    )
    print(f"Generated {svg_path.name} + {png_path.name}")


def text(x: float, y: float, content: str, *, size: int = 19, anchor: str = "start",
         weight: int = 400, fill: str = INK) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" '
        f'fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{esc(content)}</text>'
    )


def fig_4_16_core_vs_extension(rep_core: dict, rep_ext: dict, exp2_core: Path) -> None:
    """Grouped horizontal bars: Core EM, Core EM_apos, Extension EM."""
    core_refs = {
        r["id"]: r["reference_text"]
        for r in load_jsonl(REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/text-only/references.jsonl")
    }
    configs = [
        ("rule_based", "UK-Rule-Based-TN"),
        ("nemo_uk_deterministic_routed", "NeMo-UK det_routed"),
        ("nemo_uk_hybrid_spacy_pll", "NeMo-UK hybrid_spacy (h1)"),
        ("nemo_uk_hybrid_pll", "NeMo-UK hybrid_pll (h1)"),
        ("nemo_uk_rules", "NeMo-UK rules (h1)"),
        ("lilnormalizer_uk_v10", "LilNormalizer-UK (v10)"),
        ("gemma_3_270m_uk_verbalizer", "Gemma-3-270M-UK"),
        ("identity", "Identity (контроль)"),
    ]
    w, h = 1120, 790
    x0, x1 = 300, 1030
    span = x1 - x0
    max_v = 0.85

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="white"/>',
        # Clean top legend
        f'<rect x="115" y="22" width="26" height="19" rx="3" fill="{BLUE}" stroke="{STROKE}" stroke-width="0.9"/>',
        text(150, 38, "Core TEST EM (строгий)", size=19),
        f'<rect x="435" y="22" width="26" height="19" rx="3" fill="{GREEN}" stroke="{STROKE}" stroke-width="0.9"/>',
        text(470, 38, "Core TEST EM_apos", size=19),
        f'<rect x="740" y="22" width="26" height="19" rx="3" fill="{AMBER}" stroke="{STROKE}" stroke-width="0.9"/>',
        text(775, 38, "Extension TEST EM", size=19),
    ]
    for tick in (0.0, 0.2, 0.4, 0.6, 0.8):
        tx = x0 + (tick / max_v) * span
        parts.append(f'<line x1="{tx:.1f}" y1="86" x2="{tx:.1f}" y2="725" stroke="{GRID}" stroke-width="1.3"/>')
        lbl = "0" if tick == 0.0 else f"{tick:.1f}".replace(".", ",")
        parts.append(text(tx, 74, lbl, size=18, anchor="middle", fill=STROKE))
    parts.append(f'<line x1="{x0}" y1="86" x2="{x0}" y2="725" stroke="{STROKE}" stroke-width="1.4"/>')
    parts.append(text((x0 + x1) / 2, 766, "Exact Match (частка точних збігів повного тексту)", size=19, anchor="middle"))

    row_h = 78
    top = 100
    for idx, (cid, label) in enumerate(configs):
        ry = top + idx * row_h
        em_core = rep_core["configs"][cid]["quality"]["em"]
        preds = load_jsonl(exp2_core / cid / "predictions.jsonl")
        em_ap = sum(1 for p in preds if p["text"] is not None and apos(p["text"]) == apos(core_refs[p["id"]])) / len(core_refs)
        em_ext = rep_ext["configs"][cid]["quality"]["em"]
        parts.append(text(x0 - 14, ry + 35, label, size=19, anchor="end", weight=500))
        for off, val, col in ((0, em_core, BLUE), (20, em_ap, GREEN), (40, em_ext, AMBER)):
            bw = (val / max_v) * span
            parts.append(f'<rect x="{x0}" y="{ry + off}" width="{bw:.1f}" height="17" fill="{col}" stroke="{STROKE}" stroke-width="0.7"/>')
            parts.append(text(x0 + bw + 8, ry + off + 14, fmt_uk(val, 3), size=16, weight=500))

    parts.append("</svg>")
    save_fig("figure_4_16_exp02_core_vs_extension", "\n".join(parts))


def fig_4_17_core_class_heatmap(exp2_core: Path) -> None:
    """Heatmap of pure single-class Core TEST record EM (with EM_apos for neural)."""
    core_refs = {
        r["id"]: r
        for r in load_jsonl(REPO_ROOT / "Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/text-only/references.jsonl")
    }
    full_core = {}
    for fn in ("natural.jsonl", "targeted.jsonl", "supplement.jsonl", "controls.jsonl"):
        for rec in load_jsonl(REPO_ROOT / f"Research/Data/Datasets/uk-tn-spelling-dataset/standard-core/test/records/{fn}"):
            full_core[rec["id"]] = rec
    cls_recs: dict[str, list[str]] = {}
    for k, r in core_refs.items():
        sps = full_core[r["original_id"]].get("spans") or []
        classes = {s["class"] for s in sps}
        if len(classes) == 1:
            cls_recs.setdefault(next(iter(classes)), []).append(k)

    engines = [
        ("rule_based", "UK-Rule-Based", "Core", False),
        ("nemo_uk_deterministic_routed", "NeMo-UK", "det_routed", False),
        ("nemo_uk_hybrid_spacy_pll", "NeMo-UK", "hybrid_spacy", False),
        ("lilnormalizer_uk_v10", "LilNorm (v10)", "EM / EM_apos", True),
        ("gemma_3_270m_uk_verbalizer", "Gemma 3", "EM / EM_apos", True),
    ]
    pred_map = {cid: {p["id"]: p for p in load_jsonl(exp2_core / cid / "predictions.jsonl")} for cid, _, _, _ in engines}
    classes = sorted(cls_recs)

    w, h = 1120, 800
    x0, y0 = 235, 86
    cw, ch = 172, 50

    def cell_color(val: float) -> str:
        t = max(0.0, min(1.0, val))
        if t < 0.5:
            u = t / 0.5
            r = int(230 + u * (246 - 230))
            g = int(162 + u * (232 - 162))
            b = int(156 + u * (178 - 156))
        else:
            u = (t - 0.5) / 0.5
            r = int(246 + u * (120 - 246))
            g = int(232 + u * (178 - 232))
            b = int(178 + u * (142 - 178))
        return f"rgb({r},{g},{b})"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="white"/>',
    ]
    for j, (_, l1, l2, _) in enumerate(engines):
        cx = x0 + j * cw + cw / 2
        parts.append(text(cx, 38, l1, size=18, anchor="middle", weight=600))
        parts.append(text(cx, 62, l2, size=16, anchor="middle", fill=STROKE))

    for i, c in enumerate(classes):
        ks = cls_recs[c]
        ry = y0 + i * ch
        parts.append(text(x0 - 14, ry + 31, f"{c} (n={len(ks)})", size=17, anchor="end", weight=500))
        for j, (cid, _, _, is_neural) in enumerate(engines):
            cx = x0 + j * cw
            raw_ok = sum(1 for k in ks if pred_map[cid][k]["text"] == core_refs[k]["reference_text"]) / len(ks)
            ap_ok = sum(1 for k in ks if pred_map[cid][k]["text"] is not None and apos(pred_map[cid][k]["text"]) == apos(core_refs[k]["reference_text"])) / len(ks)
            col = cell_color(raw_ok)
            parts.append(f'<rect x="{cx}" y="{ry}" width="{cw - 4}" height="{ch - 4}" rx="3" fill="{col}" stroke="white" stroke-width="2"/>')
            lbl = f"{fmt_uk(raw_ok, 3)} / {fmt_uk(ap_ok, 3)}" if is_neural else fmt_uk(raw_ok, 3)
            parts.append(text(cx + (cw - 4) / 2, ry + 30, lbl, size=16, anchor="middle", weight=600))

    parts.append(text(w / 2, y0 + len(classes) * ch + 38, "Колір відображає строгий EM; для нейронних моделей наведено пару «строгий EM / діагностичний EM_apos».", size=16, anchor="middle", fill=STROKE))
    parts.append("</svg>")
    save_fig("figure_4_17_exp02_core_class_em", "\n".join(parts))


def fig_4_19_exp03_ablation(rep_e3: dict) -> None:
    """Spacious forest plot of paired ΔEM (95% bootstrap CI) with win/loss & speedup."""
    labels = {
        ("nemo_uk_deterministic_routed", "nemo_uk_rules"): (
            "det_routed → rules",
            "перехід до контекстних правил",
            "+19 / −59",
            "0,20× (повільніше)",
        ),
        ("nemo_uk_rules", "nemo_uk_hybrid_pll"): (
            "rules → hybrid_pll",
            "додавання ML-класиф. + PLL",
            "+32 / −0",
            "0,08× (повільніше)",
        ),
        ("nemo_uk_hybrid_spacy_pll_none", "nemo_uk_hybrid_spacy_pll"): (
            "hybrid_spacy_pll: none → hard",
            "жорстка морфофільтрація spaCy",
            "+9 / −1",
            "8,34× (швидше)",
        ),
    }
    w, h = 1080, 520
    x0, x1 = 325, 815
    lo, hi = -0.065, 0.055
    sx = lambda v: x0 + ((v - lo) / (hi - lo)) * (x1 - x0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" fill="white"/>',
        text(x0 - 18, 42, "Контрольована пара", size=17, anchor="end", weight=600, fill=STROKE),
        text((x0 + x1) / 2, 42, "ΔEM (95 % bootstrap ДІ, N = 1 100)", size=17, anchor="middle", weight=600, fill=STROKE),
        text(845, 42, "Виграші / швидкість", size=17, anchor="start", weight=600, fill=STROKE),
        f'<line x1="25" y1="56" x2="{w - 25}" y2="56" stroke="{GRID}" stroke-width="1.4"/>',
    ]
    for tick in (-0.06, -0.04, -0.02, 0.0, 0.02, 0.04):
        tx = sx(tick)
        col = STROKE if tick == 0.0 else GRID
        sw = "2.2" if tick == 0.0 else "1.3"
        dash = ' stroke-dasharray="6,5"' if tick == 0.0 else ""
        parts.append(f'<line x1="{tx:.1f}" y1="74" x2="{tx:.1f}" y2="418" stroke="{col}" stroke-width="{sw}"{dash}/>')
        tlbl = "0" if tick == 0.0 else fmt_uk(tick, 2, signed=True)
        parts.append(text(tx, 446, tlbl, size=18, anchor="middle", fill=STROKE))
    parts.append(text((x0 + x1) / 2, 488, "ΔEM (кандидат − базова конфігурація)", size=19, anchor="middle"))

    rows = [p for p in rep_e3["paired_comparisons"] if (p["base"], p["candidate"]) in labels]
    for idx, p in enumerate(rows):
        ry = 140 + idx * 112
        name, sub, wl, spd = labels[(p["base"], p["candidate"])]
        b = p["em_bootstrap"]
        col = GREEN if b["point_diff"] > 0 else CORAL
        parts.append(text(x0 - 18, ry - 4, name, size=18, anchor="end", weight=600))
        parts.append(text(x0 - 18, ry + 20, sub, size=15, anchor="end", fill=STROKE))
        parts.append(f'<line x1="{sx(b["ci_low"]):.1f}" y1="{ry}" x2="{sx(b["ci_high"]):.1f}" y2="{ry}" stroke="{col}" stroke-width="6" stroke-linecap="round"/>')
        parts.append(f'<circle cx="{sx(b["point_diff"]):.1f}" cy="{ry}" r="10" fill="{col}" stroke="{INK}" stroke-width="1.6"/>')
        ci_lbl = f"{fmt_uk(b['point_diff'], 3, signed=True)} [{fmt_uk(b['ci_low'], 3, signed=True)}; {fmt_uk(b['ci_high'], 3, signed=True)}]"
        lbl_x = sx(b["point_diff"]) if idx != 2 else sx(0.0) + 12
        lbl_anch = "middle" if idx != 2 else "start"
        if idx == 2:
            parts.append(f'<rect x="{lbl_x - 4:.1f}" y="{ry - 37}" width="218" height="23" rx="3" fill="white" fill-opacity="0.95"/>')
        parts.append(text(lbl_x, ry - 20, ci_lbl, size=16, anchor=lbl_anch, weight=600))
        parts.append(text(845, ry - 4, wl, size=18, weight=600, fill=INK))
        parts.append(text(845, ry + 20, spd, size=16, fill=STROKE))

    parts.append("</svg>")
    save_fig("figure_4_19_exp03_ablation_effects", "\n".join(parts))


def main() -> None:
    exp2_core = REPO_ROOT / "Research/Experiments/runs/exp02_core_text_only_full_20261223_233911"
    exp2_ext = REPO_ROOT / "Research/Experiments/runs/exp02_extension_test_merged"
    rep_core = json.loads((exp2_core / "report.json").read_text(encoding="utf-8"))
    rep_ext = json.loads((exp2_ext / "report.json").read_text(encoding="utf-8"))
    rep_e3 = json.loads((REPO_ROOT / "Research/Experiments/runs/exp03_core_text_only_merged/report.json").read_text(encoding="utf-8"))

    fig_4_16_core_vs_extension(rep_core, rep_ext, exp2_core)
    fig_4_17_core_class_heatmap(exp2_core)
    fig_4_19_exp03_ablation(rep_e3)


if __name__ == "__main__":
    main()
