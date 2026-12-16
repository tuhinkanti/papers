# What Does It Actually Cost an AI Reviewer to Find a Bug?

Code, prompts, manifests, and analysis outputs for Paper 1 (`https://github.com/tuhinkanti/papers/tree/main/cost-of-a-bug`).

**Run window:** November 29 – December 15, 2026  
**Cost basis:** Uncached API list rates (December 2026), except where explicitly labeled as observed CLI/prompt-cached billing (Section 6 / Note T8).

---

## Model IDs

| Paper Label | Model ID |
|---|---|
| GPT-6 Luna | `gpt-6-luna` |
| GPT-6.2 Sol | `gpt-6.2-sol` |
| GPT-6.2 Astra | `gpt-6.2-astra` |
| GPT-6.3 Astra | `gpt-6.3-astra` |
| Gemini 4 Neon | `gemini-4-neon` |
| Gemini 4 Hydrogen | `gemini-4-hydrogen` |
| Claude Haiku 5.5 | `claude-haiku-5-5` |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` |
| Claude Opus 5.5 | `claude-opus-5-5` |
| DeepSeek V4.1 Flash | `deepseek-v4_1-flash` |
| GLM-5.3 (Judge) | `glm-5.3` |

---

## Map from Paper Sections, Tables, Figures, and Notes

| Paper Part | Content | Folder & Key Files |
|---|---|---|
| **Section 3, Table 3, Figure 1, Note T4** | Held-out 16-PR uncapped volume-control (`diff`, `relevant`, `control`) & reasoning-token study | `experiments/heldout_16pr/`, `scripts/analyze_heldout_volume.py`, `summaries/stream1_volume_controlled.json` |
| **Section 4.1 & 5, Table 4, Figures 2–3, Notes T10, T12, T13** | Pre-registered 75-PR $K=2$ benchmark across 5 models (`low1`, `high`, `low2`, `two low`), model severity ratings (493 bugs), 56-PR silent live audit | `experiments/p1_haiku/` (Luna & Haiku), `experiments/p1_extend/` (Hydrogen, severity, silent audit), `experiments/p1_frontier_75pr/` (Sol & Sonnet `low1`), `experiments/p1_frontier_75pr_high/` (`high`), `experiments/p1_frontier_75pr_low2/` (`low2`) |
| **Section 4.2, Notes T5, T9** | Earlier 23-PR $K=2$ benchmark and $K=2$ vs. $K=5$ cap comparison | `experiments/top2_23pr/`, `experiments/tier2_caps/`, `scripts/summarize_tier2.py`, `summaries/tier2_generalization.md` |
| **Study B, Note T11** | 98-PR Luna repeatability (392 reviews across 43 repos) | `experiments/study_b_98pr/` (`RESULTS.json`, `per_pr.json`, `analysis.py`, `SHA256SUMS`) |
| **Section 5.2, Note T13** | Clean-PR $K=2$ runs & cross-model clean-PR audit (91 comments) | `experiments/clean_top2_16pr/`, `experiments/p1_haiku_clean_16pr/`, `experiments/p1_clean_k2_audit/`, `summaries/clean_top2_prevalence.csv` |
| **Section 6, Tables 5–6, Figure 4, Notes T8, T9, T15** | OpenFeature (80 historical + 12 new PRs), Metabase (80 historical PRs), and Haiku+Luna 160-PR pooled replay | `experiments/openfeature_paper1_closeout/`, `experiments/tier2_metabase/`, `experiments/p3_haiku_field_160/`, `scripts/summarize_tier2.py` |
| **Section 7, Figure 5, Notes T2, T3, T6, T7** | 20-PR uncapped buggy & 16-PR clean split, DeepSeek 32k/64k output-budget test, second-pass filtering pilot | `experiments/first_study_20pr_defect/`, `experiments/first_study_20pr_clean/`, `experiments/p0_deepseek_64k_probe/`, `experiments/p0_deepseek_64k_rerun/`, `experiments/stream3_pilot/`, `summaries/pilot_analysis.json`, `scripts/clean_scorer.py` |
| **Human Audits, Note T14** | 138 blinded author-rated items (Packets 1, 2, 5A, 5B, 6) | `experiments/human_packets/` |
| **Cohorts, Prompts & Core Runners** | PR manifests, prompts, packet builder, scorer, transport | `manifests/`, `scripts/runner.py`, `scripts/scorer.py`, `scripts/packer.py`, `scripts/transport.py`, `paper/PROTOCOL.md` |
| **Paper & Figures** | LaTeX source, compiled PDF, vector figures, TikZ build scripts | `paper/main.tex`, `paper/paper1_tracecr_bench_arxiv.pdf`, `paper/figures/`, `paper/build_arxiv_figures.py`, `paper/build_paper1_figures_academic.py` |

*(Unrelated exploratory runs such as `p2_*`, `pilot_3pr_*`, `preflight_*`, `TraceCR-effort-value`, and `TraceCR-private-runner` are excluded from this release because they are not used in Paper 1.)*

---

## Reproduction Commands

### 1. Section 3 / Table 3 / Figure 1 (including asymmetric "Random match")
```bash
python3 scripts/analyze_heldout_volume.py
```
Reads `experiments/heldout_16pr/` and writes `summaries/stream1_volume_controlled.json` (10,000 repo-clustered bootstrap resamples, `seed=40731`).

### 2. Study B (98-PR Luna repeatability)
```bash
python3 experiments/study_b_98pr/analysis.py
```

### 3. Rebuild Paper Figures (requires `pdflatex` with TikZ and `lmodern`)
```bash
cd paper && python3 build_paper1_figures_academic.py
```

---

## Licensing & Upstream Attribution

- **Code & analysis scripts (`scripts/`, `paper/build_*.py`):** MIT License (see `LICENSE`).
- **Original experiment outputs, grades, and human audit labels (`summaries/`, `experiments/human_packets/`, `RESULTS.json`):** CC BY 4.0 (see `LICENSE`).
- **Benchmark cohorts:** Derived from **AACR-Bench** (`Alibaba-Aone/aacr-bench`), which is licensed under **Apache License 2.0**, alongside public PR snapshots from OpenFeature and Metabase.
