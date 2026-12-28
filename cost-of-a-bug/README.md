# What does it cost an AI reviewer to find a bug?

Tuhin Kanti Sharma · [arXiv:2612.25690](https://arxiv.org/abs/2612.25690) · [Download the paper](paper/cost-of-a-bug.pdf)

This directory contains the code, prompts, manifests, and analysis outputs for the study.

**Run window:** November 29 – December 15, 2026  
**Cost basis:** Uncached API list rates (December 2026), except where explicitly labeled as observed CLI/prompt-cached billing (Section 6 and Appendix H).

## Follow-up analyses

- [CodeReviewBench · Cost per High or Critical match](./followups/codereviewbench)
- [Validation Bench v0.1 · How credit for additional bugs changes reviewer rankings](./followups/validation-bench-v0.1)
- [Validation Bench · What did six more Haiku reviews add?](./followups/haiku-ten-pass/validation-bench/)
- [Martian Code Review Bench · What did six more Haiku reviews add?](./followups/haiku-ten-pass/martian/)

[Compare both ten-pass experiments and verify the results](./followups/haiku-ten-pass/)

---

## Model IDs

| Paper label | Model ID |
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
| DeepSeek V4.1 Flash | `deepseek-v4.1-flash` |
| GLM-5.3 (Judge) | `glm-5.3` |

---

## Map from paper sections, tables, figures, and appendices

The appendices of the paper are A to O. Appendix A gives the protocol and the model IDs (Table 10).

| Paper Part | Content | Folder & Key Files |
|---|---|---|
| **Section 3, Table 2, Figure 1, Appendix D** | Held-out 16-PR uncapped volume-control (`diff`, `relevant`, `control`) & reasoning-token study | `experiments/heldout_16pr/`, `scripts/analyze_heldout_volume.py`, `summaries/stream1_volume_controlled.json` |
| **Sections 4.1 and 5, Tables 3 and 6, Figure 2 (Panel A), Figure 3, Appendices J, L, M** | Pre-specified 75-PR $K=2$ benchmark across 5 models (`low1`, `high`, `low2`, `two low`), model severity ratings (493 bugs), 56-PR silent live audit | `experiments/p1_haiku/` (Luna & Haiku), `experiments/p1_extend/` (Hydrogen, severity, silent audit), `experiments/p1_frontier_75pr/` (Sol & Sonnet `low1`), `experiments/p1_frontier_75pr_high/` (`high`), `experiments/p1_frontier_75pr_low2/` (`low2`) |
| **Section 4.2, Table 4, Appendices E, I** | Earlier 23-PR $K=2$ benchmark and $K=2$ vs. $K=5$ cap comparison | `experiments/top2_23pr/`, `experiments/tier2_caps/`, `scripts/summarize_tier2.py`, `summaries/tier2_generalization.md` |
| **Study B, Table 5, Figure 2 (Panel B), Appendix K** | 98-PR Luna repeatability (392 reviews across 43 repos) | `experiments/study_b_98pr/` (`RESULTS.json`, `per_pr.json`, `analysis.py`, `SHA256SUMS`) |
| **Section 5.2, Table 7, Appendices I, M** | Clean-PR $K=2$ runs & cross-model clean-PR audit (91 comments) | `experiments/clean_top2_16pr/`, `experiments/p1_haiku_clean_16pr/`, `experiments/p1_clean_k2_audit/`, `summaries/clean_top2_prevalence.csv` |
| **Section 6, Tables 8 and 9, Figure 4, Appendices H, I, O** | OpenFeature (80 historical + 12 new PRs), Metabase (80 historical PRs), and Haiku+Luna 160-PR pooled replay | [OpenFeature field study](experiments/openfeature_closeout/), `experiments/tier2_metabase/`, `experiments/p3_haiku_field_160/`, `scripts/summarize_tier2.py` |
| **Section 7, Figure 5, Appendices B, C, D, F, G** | 20-PR uncapped buggy & 16-PR clean split, DeepSeek 32k/64k output-budget test, second-pass filtering pilot | `experiments/first_study_20pr_defect/`, `experiments/first_study_20pr_clean/`, `experiments/p0_deepseek_64k_probe/`, `experiments/p0_deepseek_64k_rerun/`, `experiments/stream3_pilot/`, `summaries/pilot_analysis.json`, `scripts/clean_scorer.py` |
| **Author audit, Table 12, Appendix N** | 138 blinded author-rated items (Packets 1, 2, 5A, 5B, 6) | `experiments/human_packets/` |
| **Cohorts, Prompts & Core Runners** | PR manifests, prompts, packet builder, scorer, transport | `manifests/`, `scripts/runner.py`, `scripts/scorer.py`, `scripts/packer.py`, `scripts/transport.py`, `paper/PROTOCOL.md` (the study protocol from before the runs, with an earlier working title. The paper is the final reference.) |
| **Paper & Figures** | LaTeX source, compiled PDF, vector figures, figure script | `paper/main.tex`, [compiled PDF](paper/cost-of-a-bug.pdf), `paper/figures/`, `paper/make_figures.py` |

This release excludes exploratory runs that did not contribute to the published results, including `p2_*`, `pilot_3pr_*`, `preflight_*`, `TraceCR-effort-value`, and `TraceCR-private-runner`.

The original preregistrations, protocols, and sealed results retain their working titles so their recorded checksums remain verifiable.

---

## Reproduction Commands

### 1. Section 3, Table 2, and Figure 1 (including the asymmetric "Matched, random choice" column)
```bash
python3 scripts/analyze_heldout_volume.py
```
Reads `experiments/heldout_16pr/` and writes `summaries/stream1_volume_controlled.json` (10,000 repo-clustered bootstrap resamples, `seed=40731`).

### 2. Study B (98-PR Luna repeatability)
```bash
python3 experiments/study_b_98pr/analysis.py
```

### 3. Rebuild Paper Figures (requires `matplotlib`)
```bash
python3 paper/make_figures.py paper/figures
```

---

## Licensing & Upstream Attribution

- **Code & analysis scripts (`scripts/`, `paper/make_figures.py`):** MIT License (see `LICENSE`).
- **Original experiment outputs, grades, and human audit labels (`summaries/`, `experiments/human_packets/`, `RESULTS.json`):** CC BY 4.0 (see `LICENSE`).
- **Benchmark cohorts:** Derived from **AACR-Bench** (`https://github.com/alibaba/aacr-bench`), which is licensed under **Apache License 2.0**, alongside public PR snapshots from OpenFeature and Metabase.
- **Third-party code:** The prompts, packets, and raw requests under `experiments/` contain diffs and code excerpts from the open-source repositories in the cohorts. That code keeps the license of its upstream repository. The MIT and CC BY 4.0 licenses do not apply to it.
