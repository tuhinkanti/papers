"""Rebuild paper 1 figures in Latin Modern so they match the body text. Content comes from build_arxiv_figures.py."""
import re, subprocess, tempfile
from pathlib import Path
R = Path(__file__).resolve().parent
src = (R / "build_arxiv_figures.py").read_text()
head = re.search(r'HEADER = r"""(.*?)"""', src, re.S)[1]
head = head.replace(r"\usepackage[scaled=0.92]{helvet}" + "\n" + r"\renewcommand{\familydefault}{\sfdefault}",
                    r"\usepackage{lmodern}" + "\n" + r"\makeatletter\renewcommand\tiny{\@setfontsize\tiny{6.5}{7.5}}\makeatother")
assert "lmodern" in head
for var, name in (("P1_FIG1", "fig1_volume_illusion"), ("P1_FIG2", "fig2_k2_forest"), ("P1_FIG3_COST", "fig3_model_cost_recall"),
                  ("P1_FIG4_LIVE", "fig4_live_streams"), ("P1_FIG4", "fig5_reasoning_tokens")):
    b = re.search(rf'^{var} = r"""(.*?)"""', src, re.S | re.M)[1].replace(r"[font=\sffamily]", r"[font=\rmfamily]")
    b = b.replace(r"\tiny\bfseries", r"\tiny").replace(r"$K=2$", r"$K = 2$")
    if var == "P1_FIG1":
        for x, y in (("B. Length-matched (top severity)", "B. Matched (top severity)"), ("C. Length-matched (random)", "C. Matched (random)")):
            assert b.count(x) == 1, x
            b = b.replace(x, y)
    if var == "P1_FIG4_LIVE":
        x = r"(0, 0.02) -- (0, -3.55);"
        assert b.count(x) == 1
        b = b.replace(x, r"(0, 0.02) -- (0, -1.50) (0, -2.05) -- (0, -3.55);")
    if var == "P1_FIG3_COST":
        for x, y in ((r"A. 75-PR benchmark ($K = 2$, low): cost vs. recall", r"A. 75-PR benchmark: cost vs. recall"),
                     (r"at (3.40, {\yzero+22.4*\sy}) {12$\times$ cost ($+1.65$~pp, inconclusive)}", r"at (2.95, {\yzero+22.3*\sy}) {12$\times$ cost}"),
                     (r"\node[anchor=north east, font=\tiny, text=dVerm] at (5.58, {\yzero+20.8*\sy}) {Sonnet", r"\node[anchor=north east, font=\tiny, text=dVerm] at (5.62, {\yzero+17.4*\sy}) {Sonnet"),
                     (r"\node[anchor=east, font=\tiny, text=dVerm] at (5.40, {\yzero+12.4*\sy}) {Sol", r"\node[anchor=north east, font=\tiny, text=dVerm] at (5.62, {\yzero+11.4*\sy}) {Sol"),
                     ("at (1.35, -0.25)", "at (1.35, -0.21)"), ("at (1.35, -0.48)", "at (1.35, -0.50)"),
                     ("at (1.47, -1.15)", "at (1.47, -1.11)"), ("at (1.47, -1.38)", "at (1.47, -1.40)")):
            assert b.count(x) == 1, x
            b = b.replace(x, y)
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "f.tex").write_text(head + b + "\n\\end{document}\n")
        p = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "f.tex"], cwd=t, capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-1500:]
        (R / "arxiv_paper1/figures" / f"{name}.pdf").write_bytes((Path(t) / "f.pdf").read_bytes())
