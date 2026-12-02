"""Generate publication-ready SVG charts from actual Milestone 3 evaluation results."""

import csv
import json
import sys
from pathlib import Path
from typing import Dict, List

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

FIG_DIR = BACKEND_ROOT / "evaluation" / "milestone3" / "figures"


def _svg_header(width: int = 900, height: int = 540) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" style="background:#0f172a;font-family:Segoe UI,Arial,sans-serif;">'
    )


def _generate_bar_chart(
    title: str,
    subtitle: str,
    labels: List[str],
    values: List[float],
    max_val: float,
    y_label: str,
    colors: List[str],
    out_path: Path,
    unit: str = "",
) -> None:
    w, h = 900, 540
    left, right, top, bottom = 100, 60, 100, 90
    plot_w = w - left - right
    plot_h = h - top - bottom

    lines = [_svg_header(w, h)]
    lines.append(f'<text x="{w//2}" y="42" fill="#f8fafc" font-size="22" font-weight="bold" text-anchor="middle">{title}</text>')
    lines.append(f'<text x="{w//2}" y="68" fill="#94a3b8" font-size="14" text-anchor="middle">{subtitle}</text>')

    # Grid lines
    steps = 5
    for i in range(steps + 1):
        val = (max_val / steps) * i
        y = top + plot_h - (val / max_val) * plot_h
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{w - right}" y2="{y:.1f}" stroke="#1e293b" stroke-width="1"/>')
        lines.append(f'<text x="{left - 12}" y="{y + 5:.1f}" fill="#94a3b8" font-size="12" text-anchor="end">{val:.1f}{unit}</text>')

    # Axes
    lines.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#475569" stroke-width="2"/>')
    lines.append(f'<line x1="{left}" y1="{top + plot_h}" x2="{w - right}" y2="{top + plot_h}" stroke="#475569" stroke-width="2"/>')
    lines.append(
        f'<text x="28" y="{top + plot_h // 2}" fill="#cbd5e1" font-size="14" text-anchor="middle" '
        f'transform="rotate(-90 28 {top + plot_h // 2})">{y_label}</text>'
    )

    n = len(labels)
    slot_w = plot_w / n
    bar_w = min(90, slot_w * 0.55)
    for i, (lbl, val, col) in enumerate(zip(labels, values, colors)):
        bx = left + i * slot_w + (slot_w - bar_w) / 2
        bh = (val / max_val) * plot_h
        by = top + plot_h - bh
        lines.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="6" fill="{col}"/>')
        lines.append(
            f'<text x="{bx + bar_w / 2:.1f}" y="{by - 10:.1f}" fill="#f8fafc" font-size="15" font-weight="bold" text-anchor="middle">{val:.2f}{unit}</text>'
        )
        lines.append(
            f'<text x="{bx + bar_w / 2:.1f}" y="{top + plot_h + 28}" fill="#e2e8f0" font-size="14" font-weight="bold" text-anchor="middle">{lbl}</text>'
        )

    lines.append("</svg>")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def _generate_grouped_criteria_chart(summary: Dict, out_path: Path) -> None:
    w, h = 920, 560
    left, right, top, bottom = 100, 60, 110, 100
    plot_w = w - left - right
    plot_h = h - top - bottom

    versions = ["v1", "v2", "v3", "v4"]
    metrics = [
        ("avg_verdict_accuracy", "Verdict Accuracy (/4)", "#38bdf8", 4.0),
        ("avg_grounding_score", "Evidence Grounding (/4)", "#34d399", 4.0),
        ("avg_format_score", "Output Format (/2)", "#a78bfa", 2.0),
    ]

    lines = [_svg_header(w, h)]
    lines.append(f'<text x="{w//2}" y="40" fill="#f8fafc" font-size="22" font-weight="bold" text-anchor="middle">Evaluation Criteria Comparison (V1–V4)</text>')
    lines.append(f'<text x="{w//2}" y="64" fill="#94a3b8" font-size="14" text-anchor="middle">Controlled Gemini 2.5 Flash Evaluation on Frozen Sentence-Transformer Evidence (n=10)</text>')

    # Legend
    lx = 210
    for _, name, col, _ in metrics:
        lines.append(f'<rect x="{lx}" y="78" width="14" height="14" rx="3" fill="{col}"/>')
        lines.append(f'<text x="{lx + 20}" y="90" fill="#e2e8f0" font-size="13">{name}</text>')
        lx += 195

    max_val = 4.0
    for i in range(5):
        val = float(i)
        y = top + plot_h - (val / max_val) * plot_h
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{w - right}" y2="{y:.1f}" stroke="#1e293b" stroke-width="1"/>')
        lines.append(f'<text x="{left - 12}" y="{y + 5:.1f}" fill="#94a3b8" font-size="12" text-anchor="end">{val:.1f}</text>')

    lines.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#475569" stroke-width="2"/>')
    lines.append(f'<line x1="{left}" y1="{top + plot_h}" x2="{w - right}" y2="{top + plot_h}" stroke="#475569" stroke-width="2"/>')

    slot_w = plot_w / len(versions)
    bar_w = 34
    gap = 8
    group_w = len(metrics) * bar_w + (len(metrics) - 1) * gap

    for i, v in enumerate(versions):
        gx = left + i * slot_w + (slot_w - group_w) / 2
        for j, (key, _, col, _) in enumerate(metrics):
            val = float(summary["versions"][v][key])
            bx = gx + j * (bar_w + gap)
            bh = (val / max_val) * plot_h
            by = top + plot_h - bh
            lines.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh:.1f}" rx="4" fill="{col}"/>')
            lines.append(f'<text x="{bx + bar_w/2:.1f}" y="{by - 6:.1f}" fill="#f8fafc" font-size="11" font-weight="bold" text-anchor="middle">{val:.1f}</text>')
        lines.append(f'<text x="{gx + group_w/2:.1f}" y="{top + plot_h + 28}" fill="#e2e8f0" font-size="15" font-weight="bold" text-anchor="middle">{v.upper()}</text>')

    lines.append("</svg>")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = BACKEND_ROOT / "evaluation" / "milestone3" / "transformer" / "evaluation_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    versions = ["V1", "V2", "V3", "V4"]
    v_keys = ["v1", "v2", "v3", "v4"]

    # Figure 1: Average prompt score comparison
    avg_scores = [summary["versions"][k]["avg_total_score_out_of_10"] for k in v_keys]
    _generate_bar_chart(
        title="Average Prompt Evaluation Score Comparison (V1–V4)",
        subtitle="Controlled Gemini 2.5 Flash Comparison (Frozen Sentence-Transformer Evidence, n=10)",
        labels=versions,
        values=avg_scores,
        max_val=10.0,
        y_label="Average Score (/10)",
        colors=["#64748b", "#38bdf8", "#10b981", "#818cf8"],
        out_path=FIG_DIR / "prompt_comparison.svg",
    )

    # Figure 2: Evaluation criteria comparison
    _generate_grouped_criteria_chart(summary, FIG_DIR / "criterion_comparison.svg")

    # Figure 3: Expected verdict agreement
    agreements = [int(summary["versions"][k]["expected_verdict_agreement"].split("/")[0]) for k in v_keys]
    _generate_bar_chart(
        title="Expected Reference Verdict Agreement (V1–V4)",
        subtitle="Raw Gemini Preliminary Verdicts Matching Historical Expectations (Out of 10)",
        labels=versions,
        values=[float(x) for x in agreements],
        max_val=10.0,
        y_label="Matching Claims (/10)",
        colors=["#64748b", "#38bdf8", "#10b981", "#818cf8"],
        out_path=FIG_DIR / "verdict_accuracy.svg",
    )

    # Figure 4: Embedding and deployment evaluation (E4 vs E5; Production marked pending)
    e2e_dir = BACKEND_ROOT / "evaluation" / "milestone3" / "end_to_end"
    with open(e2e_dir / "local_transformer_results.csv", encoding="utf-8") as f:
        lt_pass = sum(1 for r in csv.DictReader(f) if r["pass_fail"] == "Pass")
    with open(e2e_dir / "local_lightweight_results.csv", encoding="utf-8") as f:
        lw_pass = sum(1 for r in csv.DictReader(f) if r["pass_fail"] == "Pass")

    _generate_bar_chart(
        title="End-to-End Application Pass Rate by Embedding Mode (Prompt V3)",
        subtitle="10 Original Milestone 2 Cases (T01-T09 Verdict + T10 HTTP 422 Validation) | Production Pending Deploy",
        labels=["Local Transformer (E4)", "Local Lightweight (E5)"],
        values=[float(lt_pass), float(lw_pass)],
        max_val=10.0,
        y_label="Passed Cases (/10)",
        colors=["#38bdf8", "#10b981"],
        out_path=FIG_DIR / "deployment_comparison.svg",
    )

    print("Generated 4 SVG figures in:", FIG_DIR)


if __name__ == "__main__":
    main()
