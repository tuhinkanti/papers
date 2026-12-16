#!/usr/bin/env python3
"""Generate publication-grade vector SVG figures and LaTeX booktabs tables for TraceCR-Bench.

Reads directly from:
  - runs/first_study_20pr_defect/analysis/score_report_human_adjusted.json
  - runs/first_study_20pr_clean/analysis/clean_score_report_locked_3rep.json

Outputs (zero external dependencies):
  - paper/figures/fig1_defect_effort_curves.svg
  - paper/figures/fig2_clean_overthinking.svg
  - paper/figures/fig3_context_replaces_thinking.svg
  - paper/tables/table1_defect_2x2.tex
  - paper/tables/table2_clean_2x2.tex
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFECT_REPORT = ROOT / "runs" / "first_study_20pr_defect" / "analysis" / "score_report_human_adjusted.json"
CLEAN_REPORT = ROOT / "runs" / "first_study_20pr_clean" / "analysis" / "clean_score_report_locked_3rep.json"
FIG_DIR = ROOT / "paper" / "figures"
TAB_DIR = ROOT / "paper" / "tables"


def svg_header(w: int, h: int, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n'
        f'<title>{title}</title>\n'
        f'<style>\n'
        f'  text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: #1f2937; }}\n'
        f'  .title {{ font-size: 16px; font-weight: 700; }}\n'
        f'  .subtitle {{ font-size: 12px; fill: #4b5563; }}\n'
        f'  .axis {{ stroke: #9ca3af; stroke-width: 1; }}\n'
        f'  .grid {{ stroke: #e5e7eb; stroke-width: 1; stroke-dasharray: 3 3; }}\n'
        f'  .lbl {{ font-size: 11.5px; fill: #374151; }}\n'
        f'  .val {{ font-size: 11px; font-weight: 600; }}\n'
        f'</style>\n'
        f'<rect width="100%" height="100%" fill="#ffffff" />\n'
    )


def build_fig1_defect_curves(defect: dict[str, Any]) -> str:
    """Human-Adjusted F1 vs. Measured Reasoning Tokens (log10(1 + tok)) across 3 models."""
    cs = defect["condition_summary"]
    w, h = 760, 420
    pad_l, pad_r, pad_t, pad_b = 75, 40, 68, 65
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    def x_map(tok: float) -> float:
        # log10(1 + tok) in [0, 4.5] (0 to ~31,600 tokens)
        return pad_l + (math.log10(1.0 + max(0.0, tok)) / 4.5) * pw

    def y_map(f1: float) -> float:
        # F1 in [0.15, 0.42]
        return pad_t + ph - ((f1 - 0.15) / (0.42 - 0.15)) * ph

    parts = [svg_header(w, h, "Human-Adjusted F1 vs. Measured Reasoning Tokens")]
    parts.append(f'<text x="{pad_l}" y="28" class="title">Figure 1: Human-Adjusted F1 vs. Measured Reasoning Tokens (20 Defect PRs)</text>')
    parts.append(f'<text x="{pad_l}" y="47" class="subtitle">Solid = diff_only, Dashed = repo_context. Estimates use three unmatched ratings per condition.</text>')

    # Horizontal gridlines
    for yv in (0.15, 0.20, 0.25, 0.30, 0.35, 0.40):
        yy = y_map(yv)
        parts.append(f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{w-pad_r}" y2="{yy:.1f}" class="grid" />')
        parts.append(f'<text x="{pad_l-10}" y="{yy+4:.1f}" text-anchor="end" class="lbl">{yv:.2f}</text>')

    # Vertical gridlines (token ticks)
    for tv in (0, 100, 1000, 10000, 30000):
        xx = x_map(tv)
        parts.append(f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{h-pad_b}" class="grid" />')
        lbl = f"{tv:,}" if tv < 1000 else f"{tv//1000}k"
        parts.append(f'<text x="{xx:.1f}" y="{h-pad_b+18}" text-anchor="middle" class="lbl">{lbl}</text>')

    parts.append(f'<line x1="{pad_l}" y1="{h-pad_b}" x2="{w-pad_r}" y2="{h-pad_b}" class="axis" />')
    parts.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{h-pad_b}" class="axis" />')
    parts.append(f'<text x="{pad_l + pw/2:.1f}" y="{h-18}" text-anchor="middle" class="lbl">Mean Reasoning Tokens per PR (log scale)</text>')
    parts.append(f'<text x="20" y="{pad_t + ph/2:.1f}" text-anchor="middle" class="lbl" transform="rotate(-90 20 {pad_t + ph/2:.1f})">Human-Adjusted F1</text>')

    series = [
        ("deepseek-v4.1-flash", "none", "medium", "#dc2626", "DeepSeek V4.1 Flash"),
        ("claude-sonnet-5-5", "low", "high", "#2563eb", "Claude Sonnet 5.5"),
        ("gpt-6.2-sol", "low", "high", "#059669", "GPT-6.2 Sol"),
    ]

    for model, lo_e, hi_e, color, _ in series:
        for ctx, dash in (("diff_only", ""), ("repo_context", "stroke-dasharray=\"6 4\"")):
            a = cs[f"{model}|{ctx}|{lo_e}"]
            b = cs[f"{model}|{ctx}|{hi_e}"]
            x1, y1 = x_map(a["mean_reasoning_tokens"] or 0), y_map(a["human_adjusted_f1"])
            x2, y2 = x_map(b["mean_reasoning_tokens"] or 0), y_map(b["human_adjusted_f1"])
            parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="2.4" {dash} />')
            parts.append(f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="4.5" fill="{color}" />')
            parts.append(f'<circle cx="{x2:.1f}" cy="{y2:.1f}" r="4.5" fill="#ffffff" stroke="{color}" stroke-width="2.2" />')
            if ctx == "diff_only":
                parts.append(f'<text x="{x1+7:.1f}" y="{y1-6:.1f}" class="val" fill="{color}">{a["human_adjusted_f1"]:.3f}</text>')
                parts.append(f'<text x="{x2+7:.1f}" y="{y2-6:.1f}" class="val" fill="{color}">{b["human_adjusted_f1"]:.3f}</text>')

    # Legend
    lx = w - 215
    for idx, (_, _, _, color, name) in enumerate(series):
        ly = pad_t + 14 + idx * 20
        parts.append(f'<line x1="{lx}" y1="{ly}" x2="{lx+20}" y2="{ly}" stroke="{color}" stroke-width="2.5" />')
        parts.append(f'<text x="{lx+26}" y="{ly+4}" class="lbl">{name}</text>')

    parts.append("</svg>\n")
    return "\n".join(parts)


def build_fig2_clean_overthinking(clean: dict[str, Any]) -> str:
    """Forest plot of paired Delta Findings/PR (high - low) on 16 human-verified clean PRs."""
    pc = clean["paired_contrasts"]
    rows = [
        ("Claude Sonnet 5.5 | diff_only", pc["claude-sonnet-5-5"]["effort_diff_only_findings (high-low)"], "#2563eb"),
        ("Claude Sonnet 5.5 | repo_context", pc["claude-sonnet-5-5"]["effort_repo_ctx_findings (high-low)"], "#1d4ed8"),
        ("GPT-6.2 Sol | diff_only", pc["gpt-6.2-sol"]["effort_diff_only_findings (high-low)"], "#059669"),
        ("GPT-6.2 Sol | repo_context", pc["gpt-6.2-sol"]["effort_repo_ctx_findings (high-low)"], "#047857"),
    ]
    w, h = 750, 300
    pad_l, pad_r, pad_t, pad_b = 235, 95, 65, 55
    pw, ph = w - pad_l - pad_r, h - pad_t - pad_b

    def x_map(v: float) -> float:
        return pad_l + ((v - (-0.2)) / (1.8 - (-0.2))) * pw

    parts = [svg_header(w, h, "Review volume on 16 signed-off PRs")]
    parts.append(f'<text x="24" y="28" class="title">Figure 2: Additional findings at high effort on 16 signed-off PRs</text>')
    parts.append(f'<text x="24" y="47" class="subtitle">Paired mean Δ findings/PR (high − low effort) with 95% PR-cluster bootstrap CIs. Nominal intervals.</text>')

    for xv in (0.0, 0.5, 1.0, 1.5):
        xx = x_map(xv)
        cls = "axis" if xv == 0.0 else "grid"
        parts.append(f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{h-pad_b}" class="{cls}" />')
        parts.append(f'<text x="{xx:.1f}" y="{h-pad_b+18}" text-anchor="middle" class="lbl">{xv:+.1f}</text>')

    parts.append(f'<text x="{pad_l + pw/2:.1f}" y="{h-16}" text-anchor="middle" class="lbl">Δ Findings per Clean PR (High − Low Thinking)</text>')

    for i, (label, item, color) in enumerate(rows):
        yy = pad_t + 26 + i * 40
        mean = item["mean_delta"]
        lo, hi = item["ci95"]
        parts.append(f'<text x="{pad_l-12}" y="{yy+4}" text-anchor="end" class="lbl">{label}</text>')
        parts.append(f'<line x1="{x_map(lo):.1f}" y1="{yy}" x2="{x_map(hi):.1f}" y2="{yy}" stroke="{color}" stroke-width="2.6" />')
        parts.append(f'<line x1="{x_map(lo):.1f}" y1="{yy-5}" x2="{x_map(lo):.1f}" y2="{yy+5}" stroke="{color}" stroke-width="2" />')
        parts.append(f'<line x1="{x_map(hi):.1f}" y1="{yy-5}" x2="{x_map(hi):.1f}" y2="{yy+5}" stroke="{color}" stroke-width="2" />')
        parts.append(f'<circle cx="{x_map(mean):.1f}" cy="{yy}" r="5" fill="{color}" />')
        parts.append(f'<text x="{w-pad_r+10}" y="{yy+4}" class="val" fill="{color}">{mean:+.2f} [{lo:+.2f}, {hi:+.2f}]</text>')

    parts.append("</svg>\n")
    return "\n".join(parts)


def build_fig3_context_replaces_thinking(clean: dict[str, Any], pilot: dict[str, Any]) -> str:
    """Paired Delta Reasoning Tokens (repo_context - diff_only) at high effort across Defect & Clean splits."""
    pc_c = clean["paired_contrasts"]
    defect = pilot["paired_defect_reasoning_tokens"]
    rows = [
        ("Claude Sonnet 5.5 | Defect Split (n=20)", defect["claude-sonnet-5-5"]["delta"], defect["claude-sonnet-5-5"]["ci95"], "#2563eb"),
        ("Claude Sonnet 5.5 | Clean Split (n=16)", pc_c["claude-sonnet-5-5"]["context_on_high_reason_tok (repo-diff)"]["mean_delta"],
         pc_c["claude-sonnet-5-5"]["context_on_high_reason_tok (repo-diff)"]["ci95"], "#1d4ed8"),
        ("GPT-6.2 Sol | Defect Split (n=19)", defect["gpt-6.2-sol"]["delta"], defect["gpt-6.2-sol"]["ci95"], "#059669"),
        ("GPT-6.2 Sol | Clean Split (n=16)", pc_c["gpt-6.2-sol"]["context_on_high_reason_tok (repo-diff)"]["mean_delta"],
         pc_c["gpt-6.2-sol"]["context_on_high_reason_tok (repo-diff)"]["ci95"], "#047857"),
    ]
    w, h = 775, 300
    pad_l, pad_r, pad_t, pad_b = 260, 115, 65, 55
    pw = w - pad_l - pad_r

    def x_map(v: float) -> float:
        return pad_l + ((v - (-2000.0)) / (200.0 - (-2000.0))) * pw

    parts = [svg_header(w, h, "Reported high-effort reasoning tokens by context")]
    parts.append(f'<text x="24" y="28" class="title">Figure 3: Reported high-effort reasoning tokens by context</text>')
    parts.append(f'<text x="24" y="47" class="subtitle">Paired Δ high-effort reasoning tokens/PR (repo_context − diff_only) with 95% CIs. All 4 strictly &lt; 0.</text>')

    for xv in (-1800, -1200, -600, 0):
        xx = x_map(xv)
        cls = "axis" if xv == 0 else "grid"
        parts.append(f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{h-pad_b}" class="{cls}" />')
        parts.append(f'<text x="{xx:.1f}" y="{h-pad_b+18}" text-anchor="middle" class="lbl">{xv}</text>')

    parts.append(f'<text x="{pad_l + pw/2:.1f}" y="{h-16}" text-anchor="middle" class="lbl">Δ High-Effort Reasoning Tokens per PR (Repo Context − Diff Only)</text>')

    for i, (label, mean, ci, color) in enumerate(rows):
        yy = pad_t + 26 + i * 40
        lo, hi = ci
        parts.append(f'<text x="{pad_l-12}" y="{yy+4}" text-anchor="end" class="lbl">{label}</text>')
        parts.append(f'<line x1="{x_map(lo):.1f}" y1="{yy}" x2="{x_map(hi):.1f}" y2="{yy}" stroke="{color}" stroke-width="2.6" />')
        parts.append(f'<circle cx="{x_map(mean):.1f}" cy="{yy}" r="5" fill="{color}" />')
        parts.append(f'<text x="{w-pad_r+8}" y="{yy+4}" class="val" fill="{color}">{mean:+.0f} tok</text>')

    parts.append("</svg>\n")
    return "\n".join(parts)


def build_latex_tables(defect: dict[str, Any], clean: dict[str, Any]) -> tuple[str, str]:
    cs = defect["condition_summary"]
    t1_rows = []
    for ck in sorted(cs.keys()):
        m, ctx, eff = ck.split("|")
        s = cs[ck]
        tex_ctx = ctx.replace("_", r"\_")
        t1_rows.append(
            f"{m} & {tex_ctx} & {eff} & {s['n_cells']} & "
            f"{int(round(s['mean_reasoning_tokens'] or 0)):,} & {s['mean_elapsed_seconds']:.1f}s & "
            f"{100*s['pool_bounded_recall']:.1f}\\% & {100*s['raw_pool_matched_precision']:.1f}\\% & "
            f"{100*s['human_adjusted_precision']:.1f}\\% & {s['human_adjusted_f1']:.3f} \\\\"
        )
    table1 = (
        "\\begin{table*}[t]\n\\centering\\small\n"
        "\\caption{First-Study Defect Split ($n=20$ PRs, 241 AACR-Bench v1 \\texttt{label=1} defects, 2-judge cross-family consensus panel + 36-item blinded human adjustment).}\n"
        "\\label{tab:defect_2x2}\n"
        "\\begin{tabular}{lllcrrrrrr}\n\\toprule\n"
        "Model & Context & Effort & Cells & Reason Tok & Lat. & Pool Rec. & Raw Prec. & Adj. Prec. & Adj. F1 \\\\\n\\midrule\n"
        + "\n".join(t1_rows)
        + "\n\\bottomrule\n\\end{tabular}\n\\end{table*}\n"
    )

    ccs = clean["condition_summary"]
    t2_rows = []
    for ck in sorted(ccs.keys()):
        m, ctx, eff = ck.split("|")
        s = ccs[ck]
        tex_ctx = ctx.replace("_", r"\_")
        t2_rows.append(
            f"{m} & {tex_ctx} & {eff} & {s['n_cells']} & "
            f"{100*s['abstention_rate']:.1f}\\% & {s['mean_findings_per_clean_pr']:.2f} & "
            f"{s['code_defect_findings']} & {s['maintainability_findings']} & "
            f"{int(round(s['mean_reasoning_tokens'] or 0)):,} & {s['mean_elapsed_seconds']:.1f}s \\\\"
        )
    table2 = (
        "\\begin{table*}[t]\n\\centering\\small\n"
        "\\caption{Three-replicate clean split on 16 signed-off PRs. Cells count delivered, successfully parsed reviews out of 48 scheduled per row.}\n"
        "\\label{tab:clean_2x2}\n"
        "\\begin{tabular}{lllcrrrrrr}\n\\toprule\n"
        "Model & Context & Effort & Cells & Abstain & Findings/PR & Code Def. & Maint. & Reason Tok & Lat. \\\\\n\\midrule\n"
        + "\n".join(t2_rows)
        + "\n\\bottomrule\n\\end{tabular}\n\\end{table*}\n"
    )
    return table1, table2


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    TAB_DIR.mkdir(parents=True, exist_ok=True)
    defect = json.loads(DEFECT_REPORT.read_text(encoding="utf-8"))
    clean = json.loads(CLEAN_REPORT.read_text(encoding="utf-8"))

    (FIG_DIR / "fig1_defect_effort_curves.svg").write_text(build_fig1_defect_curves(defect), encoding="utf-8")
    (FIG_DIR / "fig2_clean_overthinking.svg").write_text(build_fig2_clean_overthinking(clean), encoding="utf-8")
    (FIG_DIR / "fig3_context_replaces_thinking.svg").write_text(build_fig3_context_replaces_thinking(clean, json.loads((ROOT / "paper/pilot_analysis.json").read_text())), encoding="utf-8")

    t1, t2 = build_latex_tables(defect, clean)
    (TAB_DIR / "table1_defect_2x2.tex").write_text(t1, encoding="utf-8")
    (TAB_DIR / "table2_clean_2x2.tex").write_text(t2, encoding="utf-8")
    print("Generated 3 SVG figures in", FIG_DIR, "and 2 LaTeX tables in", TAB_DIR)


if __name__ == "__main__":
    main()
