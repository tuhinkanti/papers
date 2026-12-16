# Pre-Registration — Paper 1 Frontier High-Effort Benchmark on the 75-PR Cohort (`p1_frontier_75pr_high`)

**Status:** Frozen before any 75-PR high-effort review call · **Date:** December 14, 2026  
**Approval:** User approved (`"lets do the 75 PR run"`, `2026-12-14T16:05:25-08:00`).

## 1. Objective & Cohort

Directly test **high vs. low reasoning effort** for both frontier models (**GPT-6.2 Sol** and **Claude Sonnet 5.5**) on the exact same **75 unseen AACR-Bench PRs across 40 repositories (`493` valid positive references)** from `codemap_verification/study36/followup_h3/p1_haiku/cohort.json`, paired against their locked low-effort runs in `tracecr_bench/runs/p1_frontier_75pr/`.

Every PR uses the SHA-256-verified packet in `~/Library/Caches/p1h-packets/packets` and the exact locked `K = 2` system prompt (`TraceCR-top2/lock.json["prompt"]`). Zero files in `p1_haiku/`, `p1_extend/`, or `p1_frontier_75pr/` are modified.

## 2. Design & Execution Contract

- **Total cells:** `150` fresh reviews = `75` PRs × `2` models (`gpt-6.2-sol`, `claude-sonnet-5-5`) × `1` arm (`high`).
- **Transports (identical tool-free, fail-closed transports to `p1_frontier_75pr`):**
  - `gpt-6.2-sol`: signed-in SIWC Responses client (`tracecr_bench.transport.call_gpt_sol`, `effort="high"`, `max_output_tokens=8192`), serial lane (1 at a time).
  - `claude-sonnet-5-5`: isolated tool-free CLI (`claude -p --safe-mode --tools "" --model claude-sonnet-5-5 --effort high --output-format json`), 3 parallel workers, `timeout=600`.
- **Schedule:** PR order shuffled deterministically with seed `20261214`; both models run in parallel lanes.
- **Retry & invalid delivery rule:** At most 1 retry on transient transport/empty error. Quota/auth blocks pause the lane cleanly without consuming an attempt (resumable). Any review failing JSON parsing or emitting `>2` findings scores `0` matches while retaining its measured token cost.
- **Blind grading:** All `150` reviews graded blind by **`glm-5.3`** (`effort="low"`) using `scorer.JUDGE_SYSTEM` and `scorer.build_judge_prompt`, stored in opaque SHA-256 folders with no model identifier. Unresolved grades score `0` in primary analysis, with a drop-unresolved sensitivity check.
- **Independent agreement check:** **GPT-6.3 Astra** (private SIWC runner `astra_own.py`) independently re-grades `30` deterministically sampled non-empty reviews (`15` Sol high + `15` Sonnet high).
- **Blinding / single analysis:** Zero analysis runs until all `150` reviews and `150` GLM-5.3 grades have a final disposition.

## 3. Pre-Registered Endpoints & Statistics

All contrasts use equal-PR positive-reference recall, **10,000 repository-clustered bootstrap resamples** (`seed=20261214`), and two-sided repository sign-flip `p`-values, with practical threshold **5.0 percentage points (SESOI)** (matching `p1_haiku` and `p1_extend`).

1. **Primary paired frontier effort contrasts (Holm-Bonferroni across `FH1–FH2`):**
   - `FH1`: `GPT-6.2 Sol high − GPT-6.2 Sol low`
   - `FH2`: `Claude Sonnet 5.5 high − Claude Sonnet 5.5 low`
   *(Verdict rules match `p1_haiku`/`p1_extend`: 95% CI entirely below `+5 pp` rules out a meaningful gain; 95% CI entirely above `0` and Holm-significant confirms a gain; 95% CI crossing both `0` and `+5 pp` is inconclusive.)*
2. **Secondary paired contrasts (descriptive):**
   - `Sonnet 5.5 high − Haiku 5.5 low1` and `Sonnet 5.5 high − Haiku 5.5 high`
   - `Sol 6.2 high − Haiku 5.5 low1` and `Sol 6.2 high − Haiku 5.5 high`
   - `Sonnet 5.5 high − Sol 6.2 high`
   - `Sonnet 5.5 high − Haiku 5.5 two_low` and `Sol 6.2 high − Haiku 5.5 two_low`
   - Drop-unresolved sensitivity checks on `FH1` and `FH2`.
3. **Serious-bug recall (reusing locked severity labels):**
   - Locked `p1_extend` model-rated subsets: `12` both-P0/P1 refs (`9` PRs) and `28` either-P0/P1 refs (`18` PRs).
   - Locked `Packet5A` blinded author-rated subset: `28` author P0/P1 refs (`18` PRs).
4. **Uniform uncached unit economics:**
   - Standard list rates matching `p1_frontier_75pr` (`\$2.00` input / `\$10.00` output per MTok, with Sol `2×` input / `1.5×` output above `272k` input tokens), plus CLI-reported `cost_usd_reported` for Sonnet alongside uncached USD, USD/PR, USD/match, high/low unit-cost ratio, and USD/serious-match.

## 4. Deviations Log

*(None prior to launch. Any operational change before analysis is appended here.)*
