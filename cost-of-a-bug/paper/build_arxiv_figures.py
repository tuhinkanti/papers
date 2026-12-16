#!/usr/bin/env python3
"""Generate clean Distill-styled vector PDF figures for arXiv Paper 1 and Paper 2 using standalone TikZ + pdflatex."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
P1_FIG = ROOT / "figures"
P2_FIG = ROOT / "figures_p2"
SRC_DIR = ROOT / "_fig_build"

HEADER = r"""\documentclass[tikz,border=4pt]{standalone}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage[scaled=0.92]{helvet}
\renewcommand{\familydefault}{\sfdefault}
\usepackage{amsmath}
\usepackage{xcolor}
\usetikzlibrary{arrows.meta,positioning,calc,shapes.geometric}

\definecolor{dNavy}{HTML}{0C2D48}
\definecolor{dAccent}{HTML}{0F5EC8}
\definecolor{dAccentSoft}{HTML}{E8F1FC}
\definecolor{dTeal}{HTML}{0B7A69}
\definecolor{dTealSoft}{HTML}{E7F6F3}
\definecolor{dVerm}{HTML}{C94A1A}
\definecolor{dVermSoft}{HTML}{FDF0EB}
\definecolor{dAmber}{HTML}{B06E00}
\definecolor{dAmberSoft}{HTML}{FEF7E6}
\definecolor{dInk}{HTML}{1A2026}
\definecolor{dSoft}{HTML}{4A5562}
\definecolor{dMute}{HTML}{6B7685}
\definecolor{dBorder}{HTML}{D5DCE4}
\definecolor{dSurface}{HTML}{F7F8FA}

\begin{document}
"""

FOOTER = r"""
\end{document}
"""

# ---------------- PAPER 1 FIGURES ----------------

P1_FIG1 = r"""
\begin{tikzpicture}[font=\sffamily]
  % 3-panel volume illusion chart (total width ~17.8 cm)
  \def\panelw{4.4}
  \def\gap{0.75}
  \def\ybase{0}

  % Model labels on left
  \foreach \lbl/\i in {Gemini 4 Neon/0, Gemini 4 Hydrogen/1, GPT-6.2 Sol/2, GPT-6 Luna/3} {
    \node[anchor=east, font=\footnotesize\bfseries, text=dInk] at (-0.25, -\i*0.85) {\lbl};
  }

  % Panel A: Unlimited comments (-2 to +13 => scale 0.27 cm per pp)
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.72) {A. Unlimited comments};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.42) {High $-$ low recall (pp)};
    \def\sx{0.27}
    \def\xz{0.55}
    \foreach \t in {0, 4, 8, 12} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.25) -- ({\xz+\t*\sx}, -2.95);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -2.98) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.7pt] (\xz, 0.25) -- (\xz, -2.95);
    \foreach \v/\i/\txt in {11.53/0/+11.53, 5.55/1/+5.55, 3.69/2/+3.69, 1.62/3/+1.62} {
      \fill[dAccent, opacity=0.88, rounded corners=1pt] (\xz, -\i*0.85-0.22) rectangle ({\xz+\v*\sx}, -\i*0.85+0.22);
      \node[anchor=west, font=\scriptsize\bfseries, text=dAccent] at ({\xz+\v*\sx+0.08}, -\i*0.85) {\txt};
    }
  \end{scope}

  % Panel B: Length-matched, top severity (-2 to +2)
  \begin{scope}[xshift=5.65cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.72) {B. Length-matched (top severity)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.42) {All 4 95\% CIs include 0};
    \def\sx{0.70}
    \def\xz{1.75}
    \foreach \t in {-2, -1, 0, 1, 2} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.25) -- ({\xz+\t*\sx}, -2.95);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -2.98) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.7pt] (\xz, 0.25) -- (\xz, -2.95);
    \foreach \v/\i/\txt in {-0.33/0/$-$0.33, -0.11/1/$-$0.11, -0.25/2/$-$0.25, -0.93/3/$-$0.93} {
      \fill[dVerm, opacity=0.88, rounded corners=1pt] ({\xz+\v*\sx}, -\i*0.85-0.22) rectangle (\xz, -\i*0.85+0.22);
      \node[anchor=east, font=\scriptsize\bfseries, text=dVerm] at ({\xz+\v*\sx-0.08}, -\i*0.85) {\txt};
    }
  \end{scope}

  % Panel C: Length-matched, random selection (-2 to +2)
  \begin{scope}[xshift=10.65cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.72) {C. Length-matched (random)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.42) {Exact expectation (pp)};
    \def\sx{0.70}
    \def\xz{1.75}
    \foreach \t in {-2, -1, 0, 1, 2} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.25) -- ({\xz+\t*\sx}, -2.95);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -2.98) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.7pt] (\xz, 0.25) -- (\xz, -2.95);
    \foreach \v/\i/\txt in {-1.06/0/$-$1.06, -1.14/1/$-$1.14, -0.44/2/$-$0.44, -0.93/3/$-$0.93} {
      \fill[dVerm, opacity=0.88, rounded corners=1pt] ({\xz+\v*\sx}, -\i*0.85-0.22) rectangle (\xz, -\i*0.85+0.22);
      \node[anchor=east, font=\scriptsize\bfseries, text=dVerm] at ({\xz+\v*\sx-0.08}, -\i*0.85) {\txt};
    }
  \end{scope}
\end{tikzpicture}
"""

P1_FIG2 = r"""
\begin{tikzpicture}[font=\sffamily]
  % Panel A: High - low recall under K=2 across all 5 models (75 new PRs + 23 frontier PRs)
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (-2.75, 0.92) {A. High $-$ low recall under upfront $K=2$ cap (pp)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (-2.75, 0.60) {95\% repo-clustered CI \quad Dashed amber line: $+5$~pp practical bar};
    \def\sx{0.31}
    \def\xz{1.75}
    \foreach \t in {-5, 0, 5, 10} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.02) -- ({\xz+\t*\sx}, -3.62);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -3.67) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.75pt] (\xz, 0.02) -- (\xz, -3.62);
    \draw[dAmber, densely dashed, line width=0.95pt] ({\xz+5*\sx}, 0.02) -- ({\xz+5*\sx}, -3.62);

    % Subheader: 75 pre-registered PRs
    \node[anchor=west, font=\tiny\bfseries, text=dAccent] at (-2.75, 0.22) {75 NEW PRs (PRE-REGISTERED, LOW-COST)};
    \foreach \lbl/\est/\lo/\hi/\col/\note/\y in {
      {Claude Haiku 5.5}/2.76/-0.81/7.00/dAccent/{+2.76 (+59\% cost)}/-0.30,
      {GPT-6 Luna}/1.97/-1.55/5.45/dAccent/{+1.97 (+48\% cost)}/-0.92,
      {Gemini 4 Hydrogen}/0.02/-3.69/3.01/dVerm/{+0.02 (+157\% cost)}/-1.54
    } {
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.05, \y) {\lbl};
      \draw[\col, line width=1.6pt] ({\xz+\lo*\sx}, \y) -- ({\xz+\hi*\sx}, \y);
      \fill[\col] ({\xz+\est*\sx}, \y) circle (2.3pt);
      \node[anchor=west, font=\tiny\bfseries, text=\col, fill=white, inner sep=1pt] at ({\xz+\hi*\sx+0.10}, \y) {\note};
    }

    % Divider + 75 pre-registered higher-cost PRs
    \draw[dBorder, line width=0.6pt] (-2.75, -1.96) -- (6.35, -1.96);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal, fill=white, inner sep=1pt] at (-2.75, -2.20) {75 NEW PRs (PRE-REGISTERED, HIGHER-COST)};
    \foreach \lbl/\est/\lo/\hi/\col/\note/\y in {
      {GPT-6.2 Sol}/4.63/1.63/8.08/dTeal/{+4.63* (+19\% cost)}/-2.66,
      {Claude Sonnet 5.5}/0.92/-3.80/5.90/dSoft/{+0.92 (+40\% cost)}/-3.28
    } {
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.05, \y) {\lbl};
      \draw[\col, line width=1.6pt] ({\xz+\lo*\sx}, \y) -- ({\xz+\hi*\sx}, \y);
      \fill[\col] ({\xz+\est*\sx}, \y) circle (2.3pt);
      \node[anchor=west, font=\tiny\bfseries, text=\col, fill=white, inner sep=1pt] at ({\xz+\hi*\sx+0.10}, \y) {\note};
    }
  \end{scope}

  % Panel B: Study B repeatability check on GPT-6 Luna (23 vs 75 PRs)
  \begin{scope}[xshift=9.65cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (-2.15, 0.92) {B. Study B: Luna repeatability on 98 PRs};
    \node[anchor=west, font=\scriptsize, text=dMute] at (-2.15, 0.60) {High $-$ low gain (pp). Gap fell from +6.76 to +0.49 pp};
    \def\sx{0.34}
    \def\xz{0.95}
    \foreach \t in {0, 2, 4, 6, 8, 10} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.02) -- ({\xz+\t*\sx}, -3.62);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -3.67) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.75pt] (\xz, 0.02) -- (\xz, -3.62);
    \draw[dAmber, densely dashed, line width=0.95pt] ({\xz+5*\sx}, 0.02) -- ({\xz+5*\sx}, -3.62);

    % Group 1: Earlier single run
    \node[anchor=west, font=\tiny\bfseries, text=dVerm] at (-2.15, 0.22) {EARLIER SINGLE RUN (GAP = +6.76 pp)};
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.35, -0.34) {Original 23 PRs};
    \fill[dVerm, opacity=0.85, rounded corners=1pt] (\xz, -0.52) rectangle ({\xz+8.73*\sx}, -0.16);
    \node[anchor=west, font=\tiny\bfseries, text=dVerm, fill=white, inner sep=1pt] at ({\xz+8.73*\sx+0.08}, -0.34) {+8.73 (low1: 1.6\%)};

    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.35, -0.96) {Follow-up 75 PRs};
    \fill[dSoft, opacity=0.75, rounded corners=1pt] (\xz, -1.14) rectangle ({\xz+1.97*\sx}, -0.78);
    \node[anchor=west, font=\tiny\bfseries, text=dSoft, fill=white, inner sep=1pt] at ({\xz+1.97*\sx+0.08}, -0.96) {+1.97 (low1: 8.4\%)};

    % Divider + Group 2: Fresh 2-run means (Study B)
    \draw[dBorder, line width=0.6pt] (-2.15, -1.52) -- (5.55, -1.52);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal, fill=white, inner sep=1pt] at (-2.15, -1.78) {FRESH STUDY B, 2-RUN MEANS (GAP = +0.49 pp)};

    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.35, -2.30) {Original 23 PRs};
    \draw[dTeal, line width=1.6pt] ({\xz-1.11*\sx}, -2.30) -- ({\xz+5.09*\sx}, -2.30);
    \fill[dTeal] ({\xz+1.92*\sx}, -2.30) circle (2.3pt);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal, fill=white, inner sep=1pt] at ({\xz+5.09*\sx+0.08}, -2.30) {+1.92 (low: 7.9\%)};

    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.35, -2.96) {Follow-up 75 PRs};
    \draw[dAccent, line width=1.6pt] ({\xz-1.09*\sx}, -2.96) -- ({\xz+4.15*\sx}, -2.96);
    \fill[dAccent] ({\xz+1.43*\sx}, -2.96) circle (2.3pt);
    \node[anchor=west, font=\tiny\bfseries, text=dAccent, fill=white, inner sep=1pt] at ({\xz+4.15*\sx+0.08}, -2.96) {+1.43 (low: 8.1\%)};
  \end{scope}
\end{tikzpicture}
"""

P1_FIG3_COST = r"""
\begin{tikzpicture}[font=\sffamily]
  % Panel A: 75-PR Benchmark (K=2, low effort) Cost vs Recall (log x)
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.86) {A. 75-PR benchmark ($K=2$, low): cost vs. recall};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.54) {Uncached USD / match (log scale) vs. mean PR recall (\%)};

    % Axes box: x in [0, 6.4], y in [-3.4, 0.2] (0% at -3.4, 30% at 0.2 => sy = 0.12)
    \def\yzero{-3.40}
    \def\sy{0.12}
    % Horizontal gridlines
    \foreach \r in {0, 10, 20, 30} {
      \pgfmathsetmacro\yy{\yzero + \r*\sy}
      \draw[dBorder, dashed, line width=0.4pt] (0, \yy) -- (6.45, \yy);
      \node[anchor=east, font=\tiny, text=dMute] at (-0.08, \yy) {\r\%};
    }
    % Vertical log gridlines: x = (log10(c) + 2.75) * 4.1
    \foreach \lbl/\xp in {{\$.002}/0.21, {\$.005}/1.84, {\$.01}/3.08, {\$.02}/4.31, {\$.05}/5.94} {
      \draw[dBorder, dashed, line width=0.4pt] (\xp, \yzero) -- (\xp, 0.20);
      \node[anchor=north, font=\tiny, text=dMute] at (\xp, {\yzero-0.06}) {\lbl};
    }
    \draw[dSoft, line width=0.7pt] (0, \yzero) -- (6.45, \yzero);
    \draw[dSoft, line width=0.7pt] (0, \yzero) -- (0, 0.20);

    % Pareto curve connecting Luna -> Haiku -> Haiku 2x low
    \draw[dTeal, dashed, line width=0.8pt, opacity=0.7] (0.64, {\yzero+8.44*\sy}) -- (1.18, {\yzero+20.77*\sy}) -- (1.82, {\yzero+26.45*\sy});

    % 12x cost arrow between Haiku and Sonnet
    \draw[{Stealth[length=4pt]}-{Stealth[length=4pt]}, dVerm, line width=0.8pt] (1.36, {\yzero+21.6*\sy}) -- (5.44, {\yzero+22.3*\sy});
    \node[anchor=south, font=\tiny\bfseries, text=dVerm, fill=white, inner sep=1pt] at (3.40, {\yzero+22.4*\sy}) {12$\times$ cost ($+1.65$~pp, inconclusive)};

    % Points: x = (log10(c)+2.75)*4.1
    % Luna: 0.00254 -> 0.64, 8.44%
    \fill[dTeal] (0.64, {\yzero+8.44*\sy}) circle (2.8pt);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at (0.78, {\yzero+8.2*\sy}) {Luna (8.4\%)};

    % Haiku: 0.00344 -> 1.18, 20.77%
    \fill[dAccent] (1.18, {\yzero+20.77*\sy}) circle (3.2pt);
    \node[anchor=north west, font=\scriptsize\bfseries, text=dAccent] at (1.28, {\yzero+20.4*\sy}) {Haiku 5.5 (20.8\%)};

    % Haiku two-low: 0.00496 -> 1.82, 26.45%
    \node[draw=dAccent, fill=white, diamond, inner sep=1.7pt, line width=1pt] at (1.82, {\yzero+26.45*\sy}) {};
    \node[anchor=west, font=\tiny\bfseries, text=dAccent] at (1.98, {\yzero+26.5*\sy}) {Haiku two-low (26.5\%)};

    % Hydrogen: 0.00650 -> 2.31, 12.85%
    \fill[dTeal] (2.31, {\yzero+12.85*\sy}) circle (2.8pt);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at (2.45, {\yzero+12.8*\sy}) {Hydrogen (12.9\%)};

    % Sol: 0.04004 -> 5.55, 12.37%
    \fill[dVerm] (5.55, {\yzero+12.37*\sy}) circle (2.8pt);
    \node[anchor=east, font=\tiny\bfseries, text=dVerm] at (5.40, {\yzero+12.4*\sy}) {Sol (12.4\%)};

    % Sonnet: 0.04168 -> 5.62, 22.42%
    \fill[dVerm] (5.62, {\yzero+22.42*\sy}) circle (2.8pt);
    \node[anchor=north east, font=\tiny\bfseries, text=dVerm] at (5.58, {\yzero+20.8*\sy}) {Sonnet 5.5 (22.4\%)};

    \node[anchor=north, font=\tiny, text=dMute] at (3.22, {\yzero-0.42}) {Low-cost (blue/teal) vs. Higher-cost (red)};
  \end{scope}

  % Panel B: 10%-prevalence whole-stream cost (log horizontal bars) + clean PR comments
  \begin{scope}[xshift=9.55cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (-1.85, 0.86) {B. 10\%-prevalence USD / match (log scale)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (-1.85, 0.54) {10\% buggy + 90\% clean PRs ($K=2$, low effort)};

    % Log scale: x = (log10(c) + 2.0) * 2.75 => $0.01=0, $0.03=1.31, $0.10=2.75, $0.50=4.67, $1.00=5.50
    \foreach \lbl/\xp in {{\$.01}/0, {\$.03}/1.31, {\$.10}/2.75, {\$.50}/4.67, {\$1}/5.50} {
      \draw[dBorder, dashed, line width=0.4pt] (\xp, 0.20) -- (\xp, -3.40);
      \node[anchor=north, font=\tiny, text=dMute] at (\xp, -3.46) {\lbl};
    }
    \draw[dSoft, line width=0.7pt] (0, 0.20) -- (0, -3.40);

    % Luna: $0.0285 -> x=1.25
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.12, -0.35) {GPT-6 Luna};
    \fill[dTeal, opacity=0.88, rounded corners=1.2pt] (0, -0.58) rectangle (1.25, -0.12);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at (1.35, -0.25) {\$0.0285};
    \node[anchor=west, font=\tiny, text=dMute] at (1.35, -0.48) {0.93 clean/PR · 4.4 hits/100};

    % Haiku: $0.0316 -> x=1.37
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.12, -1.25) {Claude Haiku 5.5};
    \fill[dAccent, opacity=0.88, rounded corners=1.2pt] (0, -1.48) rectangle (1.37, -1.02);
    \node[anchor=west, font=\tiny\bfseries, text=dAccent] at (1.47, -1.15) {\$0.0316};
    \node[anchor=west, font=\tiny, text=dMute] at (1.47, -1.38) {1.56 clean/PR · 9.1 hits/100};

    % Sol: $0.4349 -> x=4.51
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.12, -2.15) {GPT-6.2 Sol};
    \fill[dVerm, opacity=0.85, rounded corners=1.2pt] (0, -2.38) rectangle (4.51, -1.92);
    \node[anchor=east, font=\tiny\bfseries, text=white] at (4.42, -2.15) {\$0.435 (14$\times$)};
    \node[anchor=west, font=\tiny, text=dMute] at (4.59, -2.15) {1.40/PR};

    % Sonnet: $0.417 - $0.781 -> x=4.46 to 5.21
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.12, -3.00) {Claude Sonnet 5.5};
    \fill[dVerm, opacity=0.85, rounded corners=1.2pt] (0, -3.23) rectangle (4.46, -2.77);
    \fill[dVerm, opacity=0.40, rounded corners=1.2pt] (4.46, -3.23) rectangle (5.21, -2.77);
    \node[anchor=east, font=\tiny\bfseries, text=white] at (4.38, -3.00) {\$0.42--0.78 (13--25$\times$)};
    \node[anchor=west, font=\tiny, text=dMute] at (5.28, -3.00) {1.94/PR};
  \end{scope}
\end{tikzpicture}
"""

P1_FIG4_LIVE = r"""
\begin{tikzpicture}[font=\sffamily]
  % Panel A: Live OpenFeature (80 PRs) + Metabase (68 PRs) Luna USD / confirmed bug
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (-1.85, 0.85) {A. Live PR streams: Luna USD / confirmed bug ($K=2$)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (-1.85, 0.54) {One low-effort pass was cheapest per bug in both repos};
    \def\sx{175} % 0.025 => 4.38 cm

    \node[anchor=west, font=\tiny\bfseries, text=dAccent] at (-1.85, 0.16) {OPENFEATURE (80 PRs, 71 SILENT, 54 BOT)};
    \foreach \lbl/\v/\meta/\col/\y in {
      {One low}/0.00207/{5 bugs}/dTeal/-0.22,
      {Two low}/0.00262/{8 bugs}/dAccent/-0.72,
      {One high}/0.02383/{1 bug (11.5$\times$)}/dVerm/-1.22
    } {
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.10, \y) {\lbl};
      \fill[\col, opacity=0.88, rounded corners=1pt] (0, {\y-0.17}) rectangle ({\v*\sx}, {\y+0.17});
      \node[anchor=west, font=\tiny\bfseries, text=\col] at ({\v*\sx+0.08}, \y) {\$\v\ \textcolor{dMute}{(\meta)}};
    }

    \draw[dBorder, line width=0.6pt] (-1.85, -1.62) -- (6.80, -1.62);
    \node[anchor=west, font=\tiny\bfseries, text=dAccent] at (-1.85, -1.88) {METABASE (68 COMPLETE PRs, 40 SILENT, 5 BOT)};
    \foreach \lbl/\v/\meta/\col/\y in {
      {One low}/0.00766/{3 bugs}/dTeal/-2.28,
      {One high}/0.01343/{4 bugs, 1 P0/P1}/dVerm/-2.78,
      {Two low}/0.01488/{3 bugs (deduped)}/dAccent/-3.28
    } {
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.10, \y) {\lbl};
      \fill[\col, opacity=0.88, rounded corners=1pt] (0, {\y-0.17}) rectangle ({\v*\sx}, {\y+0.17});
      \node[anchor=west, font=\tiny\bfseries, text=\col] at ({\v*\sx+0.08}, \y) {\$\v\ \textcolor{dMute}{(\meta)}};
    }
    \draw[dSoft, line width=0.6pt] (0, 0.02) -- (0, -3.55);
  \end{scope}

  % Panel B: 12-PR Sonnet Cache vs Uncached Flip
  \begin{scope}[xshift=9.65cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (-1.65, 0.85) {B. Effect of prompt caching on Sonnet cost (USD)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (-1.65, 0.54) {Observed cache bills vs. uncached list rates};
    \def\sx{42} % 0.11 => 4.62 cm
    \foreach \lbl/\v/\col/\y in {
      {Cached · Low}/0.09526/dAccent/-0.22,
      {Cached · High}/0.08317/dTeal/-0.82,
      {Uncached · Low}/0.07466/dAccent/-1.98,
      {Uncached · High}/0.10402/dVerm/-2.58
    } {
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.10, \y) {\lbl};
      \fill[\col, opacity=0.88, rounded corners=1.2pt] (0, {\y-0.20}) rectangle ({\v*\sx}, {\y+0.20});
      \node[anchor=west, font=\scriptsize\bfseries, text=\col] at ({\v*\sx+0.10}, \y) {\$\v};
    }
    \draw[dSoft, line width=0.6pt] (0, 0.12) -- (0, -3.05);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at (0.05, -1.28) {Cached: high looks \$0.012 cheaper (warm cache)};
    \draw[dBorder, line width=0.5pt] (-1.65, -1.58) -- (5.55, -1.58);
    \node[anchor=west, font=\tiny\bfseries, text=dVerm] at (0.05, -3.08) {Uncached: high is \$0.029 costlier};
  \end{scope}
\end{tikzpicture}
"""

P1_FIG4 = r"""
\begin{tikzpicture}[font=\sffamily]
  % Panel A: Pilot large packs (repo - diff)
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.80) {A. Pilot large packs (repo $-$ diff)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.48) {All 4 nominal 95\% CIs strictly $< 0$};
    \def\sx{0.0033}
    \def\xz{4.45}
    \foreach \t in {-1200, -800, -400, 0} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.25) -- ({\xz+\t*\sx}, -3.05);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -3.10) {\t};
    }
    \draw[dSoft, line width=0.75pt] (\xz, 0.25) -- (\xz, -3.05);
    \foreach \lbl/\est/\lo/\hi/\col/\i in {
      {Claude · Defect (20)}/-595/-1041/-231/dAccent/0,
      {Claude · Clean (16)}/-602/-1099/-148/dAccent/1,
      {GPT Sol · Defect (19)}/-596/-877/-321/dTeal/2,
      {GPT Sol · Clean (16)}/-719/-1180/-290/dTeal/3
    } {
      \pgfmathsetmacro\yy{-0.25 - \i*0.80}
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.2, \yy) {\lbl};
      \draw[\col, line width=1.6pt] ({\xz+\lo*\sx}, \yy) -- ({\xz+\hi*\sx}, \yy);
      \fill[\col] ({\xz+\est*\sx}, \yy) circle (2.3pt);
      \node[anchor=south, font=\tiny\bfseries, text=\col] at ({\xz+\est*\sx}, {\yy+0.07}) {\est};
    }
  \end{scope}

  % Panel B: Held-out relevant - control + Neon vs diff decomposition
  \begin{scope}[xshift=8.4cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.80) {B. Held-out (rel $-$ ctl) \& Neon vs. diff};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.48) {High-effort reasoning tokens/PR (95\% repo-bootstrap CI)};
    \def\sx{0.00105}
    \def\xz{2.65}
    \foreach \t in {-2000, -1000, 0, 1000, 2000, 3000, 4000} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.25) -- ({\xz+\t*\sx}, -3.55);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -3.60) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.75pt] (\xz, 0.25) -- (\xz, -3.55);
    \foreach \lbl/\est/\lo/\hi/\col/\y/\txt in {
      {Neon (rel$-$ctl, 15)}/2392/1280/3586/dVerm/-0.22/+2392,
      {Hydrogen (rel$-$ctl, 16)}/656/-179/1468/dSoft/-0.82/+656,
      {Neon (rel$-$diff, 16)}/1137/-383/2562/dMute/-2.66/+1137,
      {Neon (ctl$-$diff, 15)}/-1219/-2260/-287/dAccent/-3.26/$-$1219
    } {
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.05, \y) {\lbl};
      \draw[\col, line width=1.5pt] ({\xz+\lo*\sx}, \y) -- ({\xz+\hi*\sx}, \y);
      \fill[\col] ({\xz+\est*\sx}, \y) circle (2.2pt);
      \node[anchor=south, font=\tiny\bfseries, text=\col] at ({\xz+\est*\sx}, {\y+0.06}) {\txt};
    }
    % Near-zero rows: place value cleanly right of upper CI whisker
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.05, -1.38) {Luna (rel$-$ctl, 16)};
    \draw[dSoft, line width=1.5pt] ({\xz-143*\sx}, -1.38) -- ({\xz+146*\sx}, -1.38);
    \fill[dSoft] ({\xz-4*\sx}, -1.38) circle (2.2pt);
    \node[anchor=west, font=\tiny\bfseries, text=dSoft] at ({\xz+146*\sx+0.10}, -1.38) {$-$4};

    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.05, -1.94) {Sol (rel$-$ctl, 16)};
    \draw[dSoft, line width=1.5pt] ({\xz-320*\sx}, -1.94) -- ({\xz+108*\sx}, -1.94);
    \fill[dSoft] ({\xz-117*\sx}, -1.94) circle (2.2pt);
    \node[anchor=west, font=\tiny\bfseries, text=dSoft] at ({\xz+108*\sx+0.10}, -1.94) {$-$117};
    \draw[dBorder, line width=0.6pt] (-2.6, -2.28) -- (6.9, -2.28);
  \end{scope}
\end{tikzpicture}
"""

# ---------------- PAPER 2 FIGURES ----------------

P2_FIG1 = r"""
\begin{tikzpicture}[font=\sffamily, node distance=0.5cm]
  % 3-gate sequential diagram (width ~17.5 cm)
  \tikzstyle{gatebox}=[draw=dNavy, fill=dNavy, text=white, rounded corners=4pt, minimum width=5.2cm, minimum height=1.25cm, align=center]
  \tikzstyle{synbox}=[draw=dBorder, fill=dTealSoft, rounded corners=3pt, text width=4.85cm, inner sep=6pt, align=left, font=\scriptsize]
  \tikzstyle{realbox}=[draw=dBorder, fill=dVermSoft, rounded corners=3pt, text width=4.85cm, inner sep=6pt, align=left, font=\scriptsize]

  \node[gatebox] (g1) at (0,0) {{\tiny\bfseries GATE 1 · PREREQUISITE}\\[2pt]{\normalsize\bfseries Fetch}\\{\scriptsize Show the deciding outside code}};
  \node[gatebox] (g2) at (6.0,0) {{\tiny\bfseries GATE 2 · FORMULATION}\\[2pt]{\normalsize\bfseries Find}\\{\scriptsize Name the exact breaking check}};
  \node[gatebox] (g3) at (12.0,0) {{\tiny\bfseries GATE 3 · VERIFICATION}\\[2pt]{\normalsize\bfseries Judge}\\{\scriptsize Decide whether code breaks it}};

  \draw[-{Stealth[length=7pt]}, dNavy, line width=1.4pt] (g1.east) -- (g2.west);
  \draw[-{Stealth[length=7pt]}, dNavy, line width=1.4pt] (g2.east) -- (g3.west);

  \node[synbox, anchor=north] (s1) at (0, -0.95) {
    \textbf{\color{dTeal}Act 1 (Synthetic C7–C8):}\\
    Hard zero cliff: 0.0–0.4\% catch when uncovered. Expanding 2.5k$\to$8k lifted newly covered PRs \textbf{0.0\% $\to$ 68.1\%} (+23.2 pp overall).
  };
  \node[synbox, anchor=north] (s2) at (6.0, -0.95) {
    \textbf{\color{dTeal}Act 1 (Synthetic C4–C6):}\\
    Extra prompt structure hurt ($-$6.7 pp). Exact oracle hint jumped catch +19–21 pp; model lists kept only 5\% (CI $-$24\% to +29\%).
  };
  \node[synbox, anchor=north] (s3) at (12.0, -0.95) {
    \textbf{\color{dTeal}Act 1 (Synthetic C5):}\\
    Self-contained in one file $\Rightarrow$ static judging reached 76–80\% (95.8\% on C7 covered PRs) — masking real-world brittleness.
  };

  \node[realbox, anchor=north] (r1) at (0, -2.95) {
    \textbf{\color{dVerm}Act 3 (Parent-repo audit, n=6):}\\
    Even where GPT and human scored 0/6 exact, \textbf{2/6 parent trees} had a direct contract test omitted by retrieval.
  };
  \node[realbox, anchor=north] (r2) at (6.0, -2.95) {
    \textbf{\color{dVerm}Act 2b (34 paired) \& Act 3:}\\
    Exact questions: \textbf{13/15} (GPT), \textbf{11/15} (Claude) vs. \textbf{0/19} aligned (\textbf{0/19} free, \textbf{4/19} GPT \& \textbf{3/19} Claude exec-only contrast). 3/6 Act 3 stalled on synthesis.
  };
  \node[realbox, anchor=north] (r3) at (12.0, -2.95) {
    \textbf{\color{dVerm}Act 2a (HISTORICAL\_129):}\\
    Static judging broke: even handed the exact trigger, GPT missed \textbf{46.7\%} and Claude \textbf{37.9\%}; \textbf{23/79} shared misses predicted ``unchanged'' by both.
  };
\end{tikzpicture}
"""

P2_FIG2 = r"""
\begin{tikzpicture}[font=\sffamily]
  % Panel A: C8 Coverage Strata (M6-H vs M6-R1)
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.85) {A. C8 Causal Catch Lift by Coverage Stratum (27 PRs)};
    \fill[dMute, opacity=0.5] (0, 0.42) rectangle (0.35, 0.58);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (0.42, 0.50) {M6-H (2.5k map)};
    \fill[dTeal] (2.9, 0.42) rectangle (3.25, 0.58);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (3.32, 0.50) {M6-R1 (8k map)};

    \def\sx{0.048} % 100% => 4.8 cm
    \foreach \t in {0, 25, 50, 75, 100} {
      \draw[dBorder, dashed, line width=0.4pt] ({\t*\sx}, 0.25) -- ({\t*\sx}, -3.35);
      \node[anchor=north, font=\tiny, text=dMute] at ({\t*\sx}, -3.40) {\t\%};
    }
    \draw[dSoft, line width=0.7pt] (0, 0.25) -- (0, -3.35);

    \foreach \lbl/\h/\r/\delta/\bcol/\tcol/\i in {
      {Already covered (11)}/84.8/86.1/{+1.2 pp}/dAccent/dMute/0,
      {Newly covered (9)}/0.0/68.1/{+68.1 pp}/dTeal/dTeal/1,
      {Still uncovered (7)}/0.0/0.0/{0.0 pp}/dAccent/dMute/2,
      {All 27 reachable}/34.6/57.8/{+23.2 pp}/dTeal/dTeal/3
    } {
      \pgfmathsetmacro\yy{-0.25 - \i*0.85}
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.12, {\yy-0.12}) {\lbl};
      \fill[dMute, opacity=0.55, rounded corners=1pt] (0, {\yy-0.08}) rectangle ({max(0.06,\h*\sx)}, {\yy+0.14});
      \fill[\bcol, opacity=0.9, rounded corners=1pt] (0, {\yy-0.34}) rectangle ({max(0.06,\r*\sx)}, {\yy-0.10});
      \node[anchor=west, font=\scriptsize\bfseries, text=\tcol] at (4.95, {\yy-0.14}) {\delta};
    }
  \end{scope}

  % Panel B: C8 Per-Model Catch vs Clean Trade-off
  \begin{scope}[xshift=9.6cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.85) {B. C8 Per-Model Trade-Off (M6-R1 $-$ M6-H)};
    \fill[dTeal] (0, 0.42) rectangle (0.35, 0.58);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (0.42, 0.50) {$\Delta$ Catch};
    \fill[dVerm] (1.9, 0.42) rectangle (2.25, 0.58);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (2.32, 0.50) {$\Delta$ Clean (Sol drives H8c fail)};

    \def\sx{0.088}
    \def\xz{2.25}
    \foreach \t in {-15, -10, -5, 0, 10, 20, 30} {
      \draw[dBorder, dashed, line width=0.4pt] ({\xz+\t*\sx}, 0.25) -- ({\xz+\t*\sx}, -3.35);
      \node[anchor=north, font=\tiny, text=dMute] at ({\xz+\t*\sx}, -3.40) {\ifnum\t>0 +\fi\t};
    }
    \draw[dSoft, line width=0.75pt] (\xz, 0.25) -- (\xz, -3.35);

    % Sonnet
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.05, -0.45) {Sonnet 5.5};
    \fill[dTeal, rounded corners=1pt] (\xz, -0.35) rectangle ({\xz+26.7*\sx}, -0.10);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at ({\xz+26.7*\sx+0.08}, -0.22) {+26.7};
    \fill[dAccent, rounded corners=1pt] (\xz, -0.66) rectangle ({\xz+0.06}, -0.42);
    \node[anchor=west, font=\tiny, text=dMute] at ({\xz+0.12}, -0.54) {0.0 (100\% clean)};

    % Luna
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.05, -1.55) {GPT-6 Luna};
    \fill[dTeal, rounded corners=1pt] (\xz, -1.45) rectangle ({\xz+17.0*\sx}, -1.20);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at ({\xz+17.0*\sx+0.08}, -1.32) {+17.0};
    \fill[dAccent, rounded corners=1pt] (\xz, -1.76) rectangle ({\xz+3.7*\sx}, -1.52);
    \node[anchor=west, font=\tiny\bfseries, text=dAccent] at ({\xz+3.7*\sx+0.08}, -1.64) {+3.7 clean};

    % Sol
    \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (0.05, -2.65) {GPT-6.2 Sol};
    \fill[dTeal, rounded corners=1pt] (\xz, -2.55) rectangle ({\xz+25.9*\sx}, -2.30);
    \node[anchor=west, font=\tiny\bfseries, text=dTeal] at ({\xz+25.9*\sx+0.08}, -2.42) {+25.9};
    \fill[dVerm, rounded corners=1pt] ({\xz-13.3*\sx}, -2.86) rectangle (\xz, -2.62);
    \node[anchor=east, font=\tiny\bfseries, text=dVerm] at ({\xz-13.3*\sx-0.08}, -2.74) {$-$13.3};
  \end{scope}
\end{tikzpicture}
"""

P2_FIG3 = r"""
\begin{tikzpicture}[font=\sffamily]
  % Panel A: 129 Real Regressions & 70 Non-Django stacked bars
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.90) {A. 129 Real Python Regressions (20 Repos): Unaided vs. Exact Trigger};
    \fill[dTeal] (0, 0.45) rectangle (0.35, 0.61);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (0.42, 0.53) {Caught unaided};
    \fill[dAccent] (2.65, 0.45) rectangle (3.00, 0.61);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (3.07, 0.53) {Recovered w/ exact trigger};
    \fill[dVerm] (6.45, 0.45) rectangle (6.80, 0.61);
    \node[anchor=west, font=\scriptsize, text=dSoft] at (6.87, 0.53) {Still misjudged w/ exact trigger};

    \def\bw{9.4}
    \foreach \lbl/\u/\rec/\f/\tot/\y in {
      {GPT · All 129}/37/49/43/129/-0.15,
      {Claude · All 129}/42/54/33/129/-0.80,
      {GPT · Non-Django (70)}/20/24/26/70/-1.65,
      {Claude · Non-Django (70)}/21/31/18/70/-2.30
    } {
      \pgfmathsetmacro\wone{\u/\tot*\bw}
      \pgfmathsetmacro\wtwo{\rec/\tot*\bw}
      \pgfmathsetmacro\wthr{\f/\tot*\bw}
      \pgfmathsetmacro\pone{round(100*\u/\tot)}
      \pgfmathsetmacro\ptwo{round(100*\rec/\tot)}
      \pgfmathsetmacro\pthr{round(100*\f/\tot)}
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at (-0.15, \y) {\lbl};
      \fill[dTeal] (0, {\y-0.23}) rectangle (\wone, {\y+0.23});
      \fill[dAccent] (\wone, {\y-0.23}) rectangle ({\wone+\wtwo}, {\y+0.23});
      \fill[dVerm] ({\wone+\wtwo}, {\y-0.23}) rectangle ({\bw}, {\y+0.23});
      \node[font=\tiny\bfseries, text=white] at ({\wone/2}, \y) {\u\ (\pgfmathprintnumber{\pone}\%)};
      \node[font=\tiny\bfseries, text=white] at ({\wone+\wtwo/2}, \y) {\rec\ (\pgfmathprintnumber{\ptwo}\%)};
      \node[font=\tiny\bfseries, text=white] at ({\wone+\wtwo+\wthr/2}, \y) {\f\ (\pgfmathprintnumber{\pthr}\%)};
    }
  \end{scope}

  % Panel B: 79 Shared Misses (bottom full-width strip)
  \begin{scope}[yshift=-3.35cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.50) {B. Breakdown of the 79 Regressions Missed Unaided by Both Models (Given Exact Trigger)};
    \def\bw{9.4}
    \pgfmathsetmacro\sone{29/79*\bw}
    \pgfmathsetmacro\stwo{23/79*\bw}
    \pgfmathsetmacro\sthr{4/79*\bw}
    \pgfmathsetmacro\sfour{23/79*\bw}
    \fill[dTeal] (0, -0.35) rectangle (\sone, 0.20);
    \fill[dAccent] (\sone, -0.35) rectangle ({\sone+\stwo}, 0.20);
    \fill[dAmber] ({\sone+\stwo}, -0.35) rectangle ({\sone+\stwo+\sthr}, 0.20);
    \fill[dVerm] ({\sone+\stwo+\sthr}, -0.35) rectangle (\bw, 0.20);
    \node[font=\scriptsize\bfseries, text=white] at ({\sone/2}, -0.08) {Both right: 29};
    \node[font=\scriptsize\bfseries, text=white] at ({\sone+\stwo/2}, -0.08) {One right: 23};
    \node[font=\tiny\bfseries, text=white] at ({\sone+\stwo+\sthr/2}, -0.08) {4};
    \node[font=\scriptsize\bfseries, text=white] at ({\sone+\stwo+\sthr+\sfour/2}, -0.08) {Both ``unchanged'': 23};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, -0.62) {23/79 (29.1\%) explicitly predicted unchanged by both GPT and Claude even with the exact trigger and pre-change pass.};
  \end{scope}
\end{tikzpicture}
"""

P2_FIG4 = r"""
\begin{tikzpicture}[font=\sffamily]
  % 3-column Act 3 parent-repo clue anatomy (width ~17.5 cm)
  \tikzstyle{colhdr}=[rounded corners=3pt, minimum width=5.4cm, minimum height=0.72cm, align=center, font=\footnotesize\bfseries, text=white]
  \tikzstyle{ccard}=[draw=dBorder, fill=dSurface, rounded corners=3pt, text width=5.05cm, inner sep=6pt, align=left, font=\scriptsize]

  \node[colhdr, fill=dAccent] at (0, 0) {Retrieval Gap · 2 / 6 Cases};
  \node[colhdr, fill=dAmber] at (5.9, 0) {Synthesis Gap · 3 / 6 Cases};
  \node[colhdr, fill=dVerm] at (11.8, 0) {Absent Contract · 1 / 6 Cases};

  \node[ccard, anchor=north] at (0, -0.55) {
    \textbf{\color{dAccent}1. TOMLKit Table Deletion}\\
    Direct pre-change test deletes a child after an unrelated table splits parent declarations and checks serialization — omitted from retrieved excerpts.
  };
  \node[ccard, anchor=north] at (0, -2.55) {
    \textbf{\color{dAccent}2. SQLGlot Databricks Cast}\\
    Identity test casts the 1st argument of \texttt{FROM\_UTC\_TIMESTAMP} and asserts cast retention — missed by literal search inside a larger query.
  };

  \node[ccard, anchor=north] at (5.9, -0.55) {
    \textbf{\color{dAmber}3. Packaging Post-Release}\\
    Specifier tests reject post-releases under exclusive bounds while lock selector calls the same check — requires cross-file composition.
  };
  \node[ccard, anchor=north] at (5.9, -2.25) {
    \textbf{\color{dAmber}4. SQLGlot Snowflake SHOW}\\
    Adjacent tests round-trip \texttt{TERSE} trailing clauses on other objects without naming \texttt{DATABASE + WITH PRIVILEGES}.
  };
  \node[ccard, anchor=north] at (5.9, -3.95) {
    \textbf{\color{dAmber}5. TOMLKit Dotted Key}\\
    Conformance fixture reopens a deep table with a simple key; code separately merges dotted super-tables.
  };

  \node[ccard, anchor=north] at (11.8, -0.55) {
    \textbf{\color{dVerm}6. PostgreSQL ST\_DISTANCE}\\
    Zero mentions of \texttt{ST\_DISTANCE}, PostGIS, or the optional 3rd spheroid flag anywhere in the parent tree — only generic unknown-function handling.\\[4pt]
    \textit{\color{dMute}Motivates execution-driven or property-based exploration rather than static contract lookup alone.}
  };
\end{tikzpicture}
"""

P2_FIG5 = r"""
\begin{tikzpicture}[font=\sffamily]
  % 2-panel vector figure (total width ~17.8 cm):
  % Panel A (left): Study B Java 28-repo static judging
  % Panel B (right): Study C Execution-assisted vs static BA + mechanical baseline

  % --- PANEL A: JAVA 28-REPO STATIC JUDGING ---
  \begin{scope}[xshift=0cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.72) {A. Study B: Java Static Judging (30 Regs, 28 Repos)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.42) {Exact anonymized JUnit test + diff + caller (180 calls)};

    \def\bw{5.35}
    % Legend
    \fill[dTeal] (0, 0.02) rectangle (0.24, 0.20);
    \node[anchor=west, font=\tiny, text=dSoft] at (0.28, 0.11) {Caught (FAIL)};
    \fill[dVerm] (2.05, 0.02) rectangle (2.29, 0.20);
    \node[anchor=west, font=\tiny, text=dSoft] at (2.33, 0.11) {Missed (PASS)};

    \foreach \lbl/\rec/\miss/\far/\i in {
      {GPT-6.2 Sol}/83.3/16.7/3.3/0,
      {Claude Sonnet 5.5}/80.0/20.0/0.0/1,
      {Gemini 4 Hydrogen}/76.7/23.3/3.3/2
    } {
      \pgfmathsetmacro\y{-0.45 - \i*0.92}
      \pgfmathsetmacro\wone{\rec/100*\bw}
      \node[anchor=west, font=\scriptsize\bfseries, text=dInk] at (0, {\y+0.30}) {\lbl};
      \node[anchor=east, font=\tiny, text=dMute] at (\bw, {\y+0.30}) {Ctrl FAR: \far\%};
      \fill[dTeal] (0, {\y-0.18}) rectangle (\wone, {\y+0.16});
      \fill[dVerm] (\wone, {\y-0.18}) rectangle (\bw, {\y+0.16});
      \node[font=\tiny\bfseries, text=white] at ({\wone/2}, {\y-0.01}) {\rec\%};
      \node[font=\tiny\bfseries, text=white] at ({\wone+(\bw-\wone)/2}, {\y-0.01}) {\miss\%};
    }

    \node[anchor=north west, font=\tiny, text=dSoft, text width=5.9cm, align=left] at (0, -3.12) {
      \textbf{\color{dVerm}4/30 (13.3\%)} missed unanimously by all 3 families;\\
      \textbf{\color{dVerm}40\%} missed on runtime-stack cross-file bugs ($n=5$).
    };
  \end{scope}

  % Vertical separator
  \draw[dBorder, line width=0.5pt] (6.55, 0.78) -- (6.55, -3.72);

  % --- PANEL B: STUDY C EXECUTION VS STATIC BALANCED ACCURACY ---
  \begin{scope}[xshift=6.95cm]
    \node[anchor=west, font=\footnotesize\bfseries, text=dNavy] at (0, 0.72) {B. Study C: Execution vs.\ Static Judgment (135 Probes, 18 Projects)};
    \node[anchor=west, font=\scriptsize, text=dMute] at (0, 0.42) {Balanced Accuracy (\%; 50--100 scale; 810 calls across 3 families)};

    \def\ox{2.60}
    \def\pw{5.70} % 50..100 => 0.114 cm per pp
    \def\sx{0.114}

    % Grid lines (50, 60, 70, 80, 90, 100)
    \foreach \t in {50, 60, 70, 80, 90, 100} {
      \pgfmathsetmacro\xx{\ox + (\t-50)*\sx}
      \draw[dBorder, dashed, line width=0.4pt] (\xx, -0.05) -- (\xx, -2.72);
      \node[anchor=north, font=\tiny, text=dMute] at (\xx, -2.76) {\t\%};
    }

    % Legend
    \fill[dMute, opacity=0.55] (\ox, 0.05) rectangle ({\ox+0.24}, 0.22);
    \node[anchor=west, font=\tiny, text=dSoft] at ({\ox+0.28}, 0.13) {Static};
    \fill[dTeal] ({\ox+1.25}, 0.05) rectangle ({\ox+1.49}, 0.22);
    \node[anchor=west, font=\tiny, text=dSoft] at ({\ox+1.53}, 0.13) {With execution};
    \draw[dAmber, dashed, line width=0.9pt] ({\ox+3.20}, 0.13) -- ({\ox+3.50}, 0.13);
    \node[anchor=west, font=\tiny\bfseries, text=dAmber] at ({\ox+3.55}, 0.13) {Mechanical 80.1\%};

    % Mechanical baseline vertical line at 80.1%
    \pgfmathsetmacro\xmech{\ox + (80.1-50)*\sx}
    \draw[dAmber, dashed, line width=0.9pt] (\xmech, -0.05) -- (\xmech, -2.72);

    \foreach \lbl/\st/\ex/\delta/\col/\i in {
      {GPT-6.2 Sol}/79.8/90.2/{+10.4 pp$^\star$}/dAccent/0,
      {Claude Sonnet 5.5}/81.5/88.5/{+7.0 pp}/dAccent/1,
      {Gemini 4 Hydrogen}/75.4/90.8/{+15.3 pp$^\star$}/dTeal/2
    } {
      \pgfmathsetmacro\y{-0.48 - \i*0.86}
      \pgfmathsetmacro\xst{\ox + (\st-50)*\sx}
      \pgfmathsetmacro\xex{\ox + (\ex-50)*\sx}
      \node[anchor=east, font=\scriptsize\bfseries, text=dInk] at ({\ox-0.12}, {\y-0.02}) {\lbl};
      % Static bar (label neatly inside right edge so it never collides with 80.1% dashed line)
      \fill[dMute, opacity=0.55, rounded corners=1pt] (\ox, {\y+0.02}) rectangle (\xst, {\y+0.26});
      \node[anchor=east, font=\tiny\bfseries, text=white] at ({\xst-0.06}, {\y+0.14}) {\st\%};
      % Exec bar
      \fill[\col, rounded corners=1pt] (\ox, {\y-0.28}) rectangle (\xex, {\y-0.02});
      \node[anchor=east, font=\tiny\bfseries, text=white] at ({\xex-0.08}, {\y-0.15}) {\ex\%};
      % Delta label on right
      \node[anchor=west, font=\tiny\bfseries, text=\col] at ({\ox+\pw+0.10}, {\y-0.05}) {\delta};
    }

    \node[anchor=north west, font=\tiny, text=dSoft, text width=9.8cm, align=left] at (0, -3.12) {
      $^\star$Holm $p=0.024$ (10k project-clustered). Naive mechanical \texttt{parent!=head} gets 80.1\% BA (39.8\% FAR); LLM+exec beats it by +8.4 to +10.7 pp BA with 0/47 \texttt{NO\_CHANGE} misses.
    };
  \end{scope}
\end{tikzpicture}
"""

SPECS = [
    (P1_FIG / "fig1_volume_illusion.pdf", P1_FIG1),
    (P1_FIG / "fig2_k2_forest.pdf", P1_FIG2),
    (P1_FIG / "fig3_model_cost_recall.pdf", P1_FIG3_COST),
    (P1_FIG / "fig4_live_streams.pdf", P1_FIG4_LIVE),
    (P1_FIG / "fig5_reasoning_tokens.pdf", P1_FIG4),
    (P2_FIG / "fig1_three_gates.pdf", P2_FIG1),
    (P2_FIG / "fig2_c8_retrieval_cliff.pdf", P2_FIG2),
    (P2_FIG / "fig3_historical_129.pdf", P2_FIG3),
    (P2_FIG / "fig4_act3_clues.pdf", P2_FIG4),
    (P2_FIG / "fig5_java_and_execution.pdf", P2_FIG5),
]

SRC_DIR.mkdir(parents=True, exist_ok=True)
P1_FIG.mkdir(parents=True, exist_ok=True)
P2_FIG.mkdir(parents=True, exist_ok=True)

for out_pdf, body in SPECS:
    stem = out_pdf.parent.parent.name + "__" + out_pdf.stem
    tex_path = SRC_DIR / f"{stem}.tex"
    tex_path.write_text(HEADER + body + FOOTER)
    r = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"-output-directory={SRC_DIR}", str(tex_path)],
        capture_output=True, text=True
    )
    if r.returncode != 0:
        print(f"FAILED {stem}:\n{r.stdout[-1500:]}\n{r.stderr}")
        sys.exit(1)
    built_pdf = SRC_DIR / f"{stem}.pdf"
    out_pdf.write_bytes(built_pdf.read_bytes())
    print(f"BUILT {out_pdf.relative_to(ROOT)} ({out_pdf.stat().st_size:,} bytes)")
print("ALL 8 VECTOR FIGURES BUILT CLEANLY!")
