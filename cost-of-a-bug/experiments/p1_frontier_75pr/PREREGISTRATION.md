# Pre-Registration — Paper 1 Frontier Low-Effort Benchmark on the 75-PR Cohort (`p1_frontier_75pr`)

**Status:** Frozen before any 75-PR review call · **Date:** December 12, 2026  
**Approval:** User approved Option 1 (`"lets do 1"`, `2026-12-12T14:15:31-08:00`).

## 1. Objective & Cohort

Compare frontier models at **low reasoning effort** (`gpt-6.2-sol`, `claude-sonnet-5-5`) directly against the three cheap/fast models already locked on the exact same **75 unseen AACR-Bench PRs across 40 repositories (`493` valid positive references)** from `codemap_verification/study36/followup_h3/p1_haiku/cohort.json`:
- `gpt-6-luna` (`p1_haiku`)
- `claude-haiku-5-5` (`p1_haiku`)
- `gemini-4-hydrogen` (`p1_extend`)

Every PR uses the SHA-256-verified packet in `~/Library/Caches/p1h-packets/packets` and the exact locked `K = 2` system prompt (`TraceCR-top2/lock.json["prompt"]`). Zero files in `p1_haiku/` or `p1_extend/` are modified.

## 2. Design & Execution Contract

- **Total cells:** `150` reviews = `75` PRs × `2` models (`gpt-6.2-sol`, `claude-sonnet-5-5`) × `1` arm (`low`).
- **Transports (tool-free, fail-closed):**
  - `gpt-6.2-sol`: signed-in SIWC Responses client (`tracecr_bench.transport.call_gpt_sol`, `effort="low"`, `max_output_tokens=8192`), serial lane (1 at a time).
  - `claude-sonnet-5-5`: isolated tool-free CLI (`claude -p --safe-mode --tools "" --model claude-sonnet-5-5 --effort low --output-format json`), 3 parallel workers. Fixed `--safe-mode` overhead matches `p1_haiku` (~1.2k tokens vs. 16–19k without).
- **Schedule:** PR order shuffled deterministically with seed `20261212`; both models run in parallel lanes.
- **Retry & invalid delivery rule:** At most 1 retry on transient transport/empty error. Quota/auth blocks pause the lane cleanly without consuming an attempt (resumable). Any review failing JSON parsing or emitting `>2` findings scores `0` matches while retaining its measured token cost.
- **Blind grading:** All `150` reviews graded blind by **`glm-5.3`** (`effort="low"`) using `scorer.JUDGE_SYSTEM` and `scorer.build_judge_prompt`, stored in opaque SHA-256 folders with no model identifier. Unresolved grades score `0` in primary analysis, with a drop-unresolved sensitivity check.
- **Independent agreement check:** **GPT-6.2/6.3 Astra** (private SIWC runner `astra_own.py`) independently re-grades `30` deterministically sampled non-empty reviews (`15` Sol + `15` Sonnet).
- **Blinding / single analysis:** Zero analysis runs until all `150` reviews and `150` GLM-5.3 grades have a final disposition.

## 3. Pre-Registered Endpoints & Statistics

All contrasts use equal-PR positive-reference recall, **10,000 repository-clustered bootstrap resamples** (`seed=20261212`), and two-sided repository sign-flip `p`-values, with practical threshold **5.0 percentage points (SESOI)**.

1. **Primary paired frontier-vs.-cheap contrasts (overall 75-PR recall):**
   - `F1`: `Sonnet 5.5 low − Haiku 5.5 low1`
   - `F2`: `Sol 6.2 low − Haiku 5.5 low1`
   - `F3`: `Sonnet 5.5 low − Sol 6.2 low`
   *(Holm-Bonferroni across `F1–F3`; secondary descriptive contrasts vs. `Luna low1`, `Hydrogen low1`, and `Haiku two_low`.)*
2. **Model-rated serious-bug recall (reusing locked `p1_extend` severity labels; model-rated, NOT human):**
   - Primary serious subset: `12` both-P0/P1 references across `9` PRs (`8` repos).
   - Sensitivity subset: `28` either-P0/P1 references across `18` PRs (`15` repos).
   - Report matches, equal-PR serious recall, and paired differences vs. `Haiku low1`, `Luna low1/high`, and `Hydrogen low1`.
3. **Uniform uncached unit economics:**
   - Standard list rates matching `tracecr_bench/scripts/reprice_review_receipts.py` (`standard_review_costs.csv`): `gpt-6.2-sol` and `claude-sonnet-5-5` at `\$2.00` input / `\$10.00` output per MTok (with Sol `2×` input / `1.5×` output above `272k` input tokens), plus CLI-reported `cost_usd_reported` (cache-mix) for Sonnet alongside uncached USD, USD/PR, USD/match, and USD/serious-match.

## 4. Deviations Log

*(None prior to launch. Any operational change before analysis is appended here.)*
