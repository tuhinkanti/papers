"""Make Figures 1 to 5 for main.tex from the verified archive values.

Usage: python make_figures.py OUTPUT_DIR
The values come from the tables in main.tex and the summaries in this repository.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

# Okabe-Ito palette (colorblind-safe).
BLUE = "#0072B2"
ORANGE = "#E69F00"
GREEN = "#009E73"
VERMILION = "#D55E00"
PURPLE = "#CC79A7"
SKY = "#56B4E9"
GREY = "#777777"

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.titlesize": 9,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
    "savefig.bbox": "tight",
})

WIDTH = 6.5  # inches, the text width of main.tex


def forest(ax, rows, title, xlabel, color=BLUE, ref=None, xlim=None):
    # rows: list of (label, estimate, low, high). The first row is at the top.
    n = len(rows)
    for i, (label, est, lo, hi) in enumerate(rows):
        y = n - 1 - i
        ax.plot([lo, hi], [y, y], color=color, lw=1.4)
        ax.plot(est, y, "o", color=color, ms=5)
    ax.set_yticks(range(n))
    ax.set_yticklabels([r[0] for r in reversed(rows)])
    ax.axvline(0, color=GREY, lw=0.8)
    if ref is not None:
        ax.axvline(ref, color=VERMILION, lw=0.8, ls="--")
    if xlim:
        ax.set_xlim(*xlim)
    ax.set_ylim(-0.6, n - 0.4)
    ax.set_title(title, loc="left")
    ax.set_xlabel(xlabel)


def fig1(out):
    models = ["Neon", "Hydrogen", "Sol", "Luna"]
    nocap = [(11.53, 4.86, 19.37), (5.55, 1.72, 10.77), (3.69, 0.80, 6.94), (1.62, -2.68, 6.02)]
    severe = [(-0.33, -3.33, 2.50), (-0.11, -2.26, 1.47), (-0.25, -2.43, 2.30), (-0.93, -4.17, 2.31)]
    random_ = [(-1.06, -3.68, 1.17), (-1.14, -3.17, 0.63), (-0.44, -1.82, 1.02), (-0.93, -4.17, 2.31)]
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 2.2), sharey=True)
    forest(axes[0], [(m, *v) for m, v in zip(models, nocap)], "A. No comment cap", "", xlim=(-5, 20))
    forest(axes[1], [(m, *v) for m, v in zip(models, severe)], "B. Matched, most severe first", "",
           color=GREEN, xlim=(-5, 5))
    forest(axes[2], [(m, *v) for m, v in zip(models, random_)], "C. Matched, random choice", "",
           color=ORANGE, xlim=(-5, 5))
    fig.supxlabel("High $-$ low mean PR recall (pp)", fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "fig1_volume_illusion.pdf")
    plt.close(fig)


def fig2(out):
    # Panel A: high - low1 on the 75 PRs. Asterisk = significant after Holm correction.
    rows_a = [
        ("Luna", 1.97, -1.55, 5.45, "1.48"),
        ("Haiku", 2.76, -0.81, 7.00, "1.59"),
        ("Hydrogen", 0.02, -3.69, 3.01, "2.57"),
        ("Sol*", 4.63, 1.63, 8.08, "1.19"),
        ("Sonnet", 0.92, -3.80, 5.90, "1.40"),
    ]
    rows_b = [
        ("Earlier, 23 PRs", 8.73, 3.19, 16.06),
        ("Earlier, 75 PRs", 1.97, -1.55, 5.45),
        ("Study B, 23 PRs", 1.92, -1.11, 5.09),
        ("Study B, 75 PRs", 1.43, -1.09, 4.15),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.4))
    xlabel = "High $-$ low mean PR recall (pp)"
    forest(axes[0], [r[:4] for r in rows_a], "A. Five models, 75 PRs", xlabel, ref=5, xlim=(-5, 12))
    n = len(rows_a)
    tr = axes[0].get_yaxis_transform()
    axes[0].text(1.03, n - 0.45, "Cost\nfactor", transform=tr, va="bottom", ha="left", fontsize=8, color=GREY)
    for i, r in enumerate(rows_a):
        axes[0].text(1.03, n - 1 - i, f"×{r[4]}", transform=tr, va="center", ha="left", fontsize=8, color=GREY)
    axes[0].text(5.2, n - 0.55, "+5 pp", color=VERMILION, fontsize=8, va="bottom")
    forest(axes[1], rows_b, "B. Luna, earlier tests and Study B", xlabel, color=PURPLE, ref=5, xlim=(-5, 17))
    axes[1].text(5.2, len(rows_b) - 0.55, "+5 pp", color=VERMILION, fontsize=8, va="bottom")
    fig.tight_layout()
    fig.savefig(out / "fig2_k2_forest.pdf")
    plt.close(fig)


def fig3(out):
    # Panel A: uncached cost per matched bug (USD) and mean PR recall (%) at low effort, 75 PRs.
    pts = [
        ("Luna", 0.00254, 8.44, BLUE),
        ("Haiku", 0.00344, 20.77, ORANGE),
        ("Hydrogen", 0.00650, 12.85, GREEN),
        ("Sol", 0.04004, 12.37, SKY),
        ("Sonnet", 0.04168, 22.42, VERMILION),
    ]
    # Panel B: cost per matched bug at a 10% bug rate, and matched bugs per 100 PRs.
    pb = [
        ("Luna", 0.0285, 4.40, BLUE),
        ("Haiku", 0.0316, 9.07, ORANGE),
        ("Sol", 0.4349, 6.00, SKY),
        ("Sonnet", 0.781, 9.73, VERMILION),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.6))
    ax = axes[0]
    for name, x, y, c in pts:
        ax.plot(x, y, "o", color=c, ms=6)
        ax.annotate(name, (x, y), xytext=(5, 3), textcoords="offset points", fontsize=8)
    ax.plot(0.00496, 26.45, "o", mfc="none", mec=ORANGE, ms=6)
    ax.annotate("Haiku, two low", (0.00496, 26.45), xytext=(5, 3), textcoords="offset points", fontsize=8)
    ax.set_xscale("log")
    ax.set_xlim(0.0015, 0.1)
    ax.set_ylim(0, 30)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlabel("Cost per matched bug (USD, log scale)")
    ax.set_ylabel("Mean PR recall (%)")
    ax.set_title("A. Cost and recall on 75 PRs", loc="left")

    ax = axes[1]
    n = len(pb)
    for i, (name, cost, per100, c) in enumerate(pb):
        y = n - 1 - i
        ax.plot(cost, y, "o", color=c, ms=6)
        ax.annotate(f"${cost:g}", (cost, y), xytext=(0, 6), textcoords="offset points", fontsize=8, ha="center")
        ax.text(1.04, y, f"{per100:.2f}", transform=ax.get_yaxis_transform(), va="center", ha="left", fontsize=8)
    ax.text(1.04, n - 0.45, "Matched bugs\nper 100 PRs", transform=ax.get_yaxis_transform(),
            va="bottom", ha="left", fontsize=8)
    ax.set_yticks(range(n))
    ax.set_yticklabels([p[0] for p in reversed(pb)])
    ax.set_ylim(-0.6, n - 0.3)
    ax.set_xscale("log")
    ax.set_xlim(0.01, 2)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlabel("Cost per matched bug (USD, log scale)")
    ax.set_title("B. 10% bug rate", loc="left")
    fig.tight_layout()
    fig.savefig(out / "fig3_model_cost_recall.pdf")
    plt.close(fig)


def fig4(out):
    # Panel A: Luna cost per confirmed bug (USD), with the confirmed-bug count for each bar.
    policies = ["One low", "One high", "Two low"]
    data = {
        "OpenFeature (80 PRs)": [(0.00207, "5 bugs"), (0.02383, "1 bug"), (0.00262, "8 bugs")],
        "Metabase (68 PRs)": [(0.00766, "3 bugs"), (0.01343, "4 bugs, 1 P0/P1"), (0.01521, "3 bugs")],
    }
    colors = [BLUE, VERMILION, GREEN]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.6), gridspec_kw={"width_ratios": [1.4, 1]})
    ax = axes[0]
    w = 0.26
    for j, (project, vals) in enumerate(data.items()):
        for k, (v, lab) in enumerate(vals):
            x = j + (k - 1) * w
            ax.bar(x, v, w * 0.95, color=colors[k], label=policies[k] if j == 0 else None)
            ax.text(x, v + 0.0004, lab, ha="center", va="bottom", fontsize=8, rotation=90)
    ax.set_xticks(range(len(data)))
    ax.set_xticklabels(list(data))
    ax.set_ylim(0, 0.036)
    ax.set_ylabel("Cost per confirmed bug (USD)")
    ax.set_title("A. Luna, historical PRs", loc="left")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)

    # Panel B: Sonnet review cost in total for the 20 new OpenFeature PRs (USD).
    ax = axes[1]
    bases = ["Prompt caching", "Uncached list rates"]
    low1 = [0.1485, 0.1298]
    high = [0.1494, 0.1684]
    for j in range(2):
        ax.bar(j - 0.18, low1[j], 0.34, color=BLUE, label="low1" if j == 0 else None)
        ax.bar(j + 0.18, high[j], 0.34, color=VERMILION, label="high" if j == 0 else None)
        ax.text(j - 0.18, low1[j] + 0.003, f"{low1[j]:.4f}", ha="center", va="bottom", fontsize=8, rotation=90)
        ax.text(j + 0.18, high[j] + 0.003, f"{high[j]:.4f}", ha="center", va="bottom", fontsize=8, rotation=90)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(bases)
    ax.set_ylim(0, 0.23)
    ax.set_ylabel("Total review cost, 20 PRs (USD)")
    ax.set_title("B. Sonnet, 20 new PRs", loc="left")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    fig.tight_layout()
    fig.savefig(out / "fig4_live_streams.pdf")
    plt.close(fig)


def fig5(out):
    # Panel A: pilot, repository files minus diff only, PR-level bootstrap CIs.
    rows_a = [
        ("Sonnet, buggy (n = 20)", -595.1, -1041.3, -231.15),
        ("Sonnet, clean (n = 16)", -601.8, -1099.5, -148.1),
        ("Sol, buggy (n = 19)", -596.2, -876.8, -321.5),
        ("Sol, clean (n = 16)", -719.0, -1180.4, -290.3),
    ]
    # Panel B: held-out PRs, relevant minus unrelated code, repository-clustered CIs.
    rows_b = [
        ("Neon (n = 15)", 2392.1, 1280.1, 3586.25),
        ("Hydrogen (n = 16)", 655.7, -179.1, 1467.9),
        ("Luna (n = 16)", -3.9, -142.7, 146.2),
        ("Sol (n = 16)", -117.2, -320.1, 107.7),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.3))
    xlabel = "Change in reasoning tokens per PR"
    forest(axes[0], rows_a, "A. Pilot: repository files $-$ diff only", xlabel, xlim=(-1300, 200))
    forest(axes[1], rows_b, "B. Held-out: relevant $-$ unrelated code", xlabel, color=GREEN, xlim=(-600, 3800))
    fig.tight_layout()
    fig.savefig(out / "fig5_reasoning_tokens.pdf")
    plt.close(fig)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: make_figures.py OUTPUT_DIR")
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for make in (fig1, fig2, fig3, fig4, fig5):
        make(out)
    print("wrote 5 figures to", out)


if __name__ == "__main__":
    main()
