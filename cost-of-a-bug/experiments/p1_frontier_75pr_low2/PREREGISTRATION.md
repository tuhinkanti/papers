# Pre-Registration: P1-Frontier-75PR-Low2 (Frontier Repeat-Low & Two-Low Baseline at K = 2)

- **Date:** 2026-12-15
- **Directory:** `tracecr_bench/runs/p1_frontier_75pr_low2`
- **Status:** Frozen before any `low2` review runs (`lock.json` + `APPROVED`)

## 1. Goal
Close the frontier repeat-pass gap on the locked 75-PR AACR-Bench cohort (`p1_haiku/cohort.json`, 493 positive reference comments across 40 repositories, upfront `K = 2` cap) without modifying any frozen prior runs (`p1_haiku`, `p1_extend`, `p1_frontier_75pr`, `p1_frontier_75pr_high`).

Each frontier model — **GPT-6.2 Sol** and **Claude Sonnet 5.5** — runs one fresh low-effort pass (`low2`) on the exact same SHA-256-verified packets, prompt, transports, and output schemas used in `p1_frontier_75pr` (`low`, treated as `low1`) and `p1_frontier_75pr_high` (`high`).

## 2. Design & Execution
- **Reviews:** 150 total (`75` GPT-6.2 Sol `low2` via SIWC + `75` Claude Sonnet 5.5 `low2` via `claude -p --safe-mode --tools "" --effort low`), deterministic shuffled schedule (`seed = 20261215`).
- **Grading:** Blind GLM-5.3 (`effort=low`) with identical `scorer.JUDGE_SYSTEM`; failed JSON or unresolved grades score `0` in primary analysis with full cost retained.
- **Independent Audit:** 30 non-empty `low2` reviews (`15` Sol + `15` Sonnet, deterministic SHA-256 selection) re-graded blind by GPT-6.3 Astra.
- **Pricing:** Uncached December 2026 API list rates (`$2/$10` per MTok for both Sol and Sonnet; Sol `>272k` input surcharge `2x/1.5x`), plus Sonnet CLI-reported cost.

## 3. Pre-Registered Analyses (10,000 Repo-Cluster Bootstrap Resamples, seed `20261215`)
1. **Repeat-low noise (`low2 − low1`):**
   - `FL1`: GPT-6.2 Sol `low2 − low1` (and PR-level % changing recall between `low1` and `low2`).
   - `FL2`: Claude Sonnet 5.5 `low2 − low1` (and PR-level % changing recall between `low1` and `low2`).
2. **High vs. Low Robustness (stress-testing `p1_frontier_75pr_high`):**
   - `high − low2` and `high − mean(low1, low2)` for both Sol and Sonnet, plus drop-unresolved sensitivity.
3. **Two-Low Multi-Pass Baseline (`low1 ∪ low2`, ≤ 4 comments) vs. One High Pass (`high`, ≤ 2 comments):**
   - Matches, equal-PR mean recall, comments/PR, uncached USD, USD/match, and paired `two_low − high` recall difference for Sol and Sonnet.
4. **Serious Bugs (locked `p1_extend` model-rated P0/P1 & locked `Packet 5A` author-rated P0/P1):**
   - `low2` and `two_low` serious-bug match counts and PR-mean recall for Sol and Sonnet.
