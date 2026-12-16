# What Does It Actually Cost an AI Reviewer to Find a Bug?

**Draft for arXiv v1 · December 2026 · Tuhin Kanti Sharma, Salesforce (tsharma@salesforce.com)**

---

## Abstract

Does giving AI code reviewers more time to reason help them find more bugs when they can post only a few comments? We evaluated seven AI models across 150 benchmark pull requests and 172 open-source pull requests. Without a comment limit, reviewers found a larger share of known bugs at higher reasoning effort across all four models tested, alongside more comments. Those gains disappeared once we matched comment counts. Because developers only read a few comments per pull request, we next evaluated five models under a two-comment limit. Higher reasoning effort raised the cost per matched bug for all five models, and only GPT-6.2 Sol showed a statistically significant detection gain. At low effort, Claude Haiku 5.5 caught more known bugs than GPT-6.2 Sol and nearly as many as Claude Sonnet 5.5, at roughly one-twelfth the cost per match. On the historical open-source pull requests, we tested GPT-6 Luna and Claude Haiku 5.5. For both models, one low-effort pass cost less per bug confirmed by two AI judges than one high-effort pass or two low-effort passes. To control review cost and comment volume, we recommend setting a comment limit before each review, comparing models at low reasoning effort, and measuring cost per human-confirmed serious bug across every incoming pull request, including reviews with zero comments.

---

## 1. Introduction

Suppose an AI reviewer reports a bug in its fifth comment. A benchmark counts this as a successful detection. A developer who reads only the first two comments misses the bug. Ehrlich et al. `[R1]` showed test-time scaling gains on software engineering tasks when solutions can be checked against tests. Prior work on automated code review focused largely on comment generation and refinement quality on benchmark diffs `[R3]`, `[R4]`, leaving open how test-time reasoning effort interacts with strict comment limits and whole-stream review costs.

An AI reviewer can catch more bugs simply by posting more comments. Each additional comment takes time to read. To understand whether extra reasoning improves code review, we need to compare reviews with the same comment limit. We tested two ways to limit comments. First, we shortened high-effort reviews to match the number of comments in low-effort reviews. However, shortening a review after the model generates it gives the model no chance to choose which findings to include. In the second test, we asked the model to report at most two findings per pull request (PR).

Teams also pay for every review, even when the reviewer finds no bugs. Routine changes, dependency updates, and failed reviews all consume tokens. Measuring cost only on PRs with known bugs underestimates the cost of running a reviewer in production.

We evaluated seven models on 150 benchmark PRs (from AACR-Bench `[R2]` and a clean-PR split) plus 172 open-source PRs (160 historical replays and 12 prospective PRs) from two projects. We studied two questions:

- Does higher reasoning effort help models catch more bugs when we limit the number of comments?
- Across models and live PR streams, what does each caught bug actually cost when every incoming PR is counted?

We first compared low and high effort at equal comment counts (Section 3) and under a two-comment limit (Section 4). We then compared the cost and recall of five models at low effort (Section 5). Finally, we replayed 160 historical PRs with GPT-6 Luna and Claude Haiku 5.5 to measure cost on ordinary PRs (Section 6). Higher effort raised the cost per matched bug for all five models. On the historical PRs, one low-effort pass had the lowest cost per confirmed bug for both models. Section 8 turns these results into three recommendations: limit comments before each review, compare models at low effort, and measure cost per human-confirmed serious bug across every PR.

---

## 2. Study Design

We gave each model the same code changes and surrounding context at both reasoning levels (verified by SHA-256 hash). We disabled repository browsing `[T1]`. (Only the context-size test in Section 7 varied surrounding code.)

We evaluated seven review models: two higher-cost models (GPT-6.2 Sol, Claude Sonnet 5.5) and five low-cost models (GPT-6 Luna, Claude Haiku 5.5, Gemini 4 Hydrogen, Gemini 4 Neon, DeepSeek V4.1 Flash). Harness details, pre-registration locks, statistical tests, and cost receipts appear in the Appendix (`[T1]`–`[T15]`). Code, prompts, and analysis outputs are available at https://github.com/tuhinkanti/papers/tree/main/cost-of-a-bug.

We use the following definitions:

* **Comment cap (`K`):** An upfront instruction limiting a reviewer to at most `K` comments per PR (`K = 2` or `K = 5`).
* **Mean PR recall:** For each PR, we divided the number of matched bugs by the number of known bugs, then averaged those fractions across PRs. Equal-PR weighting means two reviews with the same total match count can still differ in mean recall (for example, catching 1 of 2 bugs on one PR counts as 50%, whereas catching 1 of 10 on another counts as 10%). The 20-PR pilot in Section 7 instead reports pooled recall across all bugs. A blind LLM judge (GLM-5.3 on all capped benchmarks, and cross-family judges on uncapped experiments `[T2]`, `[T4]`) scored matches against expert references, checked by independent cross-model audits (GPT-6.2 Astra, GPT-6.3 Astra, and Claude Opus 5.5) and a 138-item blinded audit by the author `[T10]`, `[T12]`, `[T14]`.
* **Clean PRs:** We selected 16 PRs with no known defects at the time of selection.
* **Silent reviews:** A review was silent if it returned zero comments. A clean PR does not always produce a silent review (Section 7).
* **Cost per bug:** Total review spend divided by the number of bugs found. The benchmark PRs have a list of known bugs, so we report cost per *matched* bug. The open-source PRs have no such list, so we report cost per *confirmed* bug, which counts a bug only when two AI judges both confirm it. We estimated spend from recorded token counts using December 2026 uncached API list rates so prompt-cache warming does not skew comparisons. Because API prices change over time, cost ratios (such as +48% or 12×) are the more durable comparison. Timed-out or malformed runs count as zero catches at full spend `[T8]`, `[T9]`.

We ran five experiments across 150 benchmark PRs (134 PRs with known bugs split into four separate sets, plus 16 clean PRs) and 172 open-source PRs from two projects (80 historical replays plus 12 prospective PRs from OpenFeature, and 80 historical replays from Metabase):

| Experiment | PRs & Runs | Comment Limit | Question Answered | Models Tested | Section |
|---|---|---|---|---|---|
| **1. Review-length check** | 16 buggy PRs from 15 repos (759/768 scored) | Uncapped, then trimmed to match | Does higher effort hold up at equal comment counts? | Sol, Luna, Neon, Hydrogen | §3 |
| **2. Capped benchmarks & repeatability** | 23 initial PRs (`K = 2, 5`) + **75 pre-registered PRs** (1,125 runs: 675 low-cost + 450 higher-cost) + 392 Study B runs + 16 clean PRs | Upfront cap (`K = 2`; `K = 5` on 23 PRs) | Does higher effort pay off under a cap, how do five models compare across effort levels, and how noisy are single runs? | Sol, Luna, Sonnet 5.5, Hydrogen, Haiku 5.5 | §4, §5 |
| **3. Open-source PR streams** | 80 historical + 12 prospective OpenFeature; 80 historical Metabase (68 complete); 56 silent user PRs audited | Upfront cap (`K = 2`) | How do silent and bot PRs change cost per bug, and what do silent reviews miss? | Luna; Haiku 5.5 *(160 historical)*; Sonnet 5.5 *(12 new)*; Astra & Opus *(audit)* | §6 |
| **4. Clean PRs & early pilot** | 16 clean PRs (576 runs) + 20 buggy pilot PRs (241 known bugs) | Uncapped | What operational risks (clean-PR comments, token cutoffs) appear without a cap? | Sonnet 5.5, Sol, DeepSeek V4.1 Flash | §7 |
| **5. Added context & filtering** | Context-size tests (pilot + 16-PR set); 10-PR second-pass filter test | Uncapped | Can added repository code or second-pass filtering substitute for effort? | Sol, Luna, Sonnet 5.5, DeepSeek, Neon, Hydrogen | §7 |

---

## 3. Recall at Equal Comment Counts

*Setup: 16 buggy PRs from 15 separate repositories (759 of 768 reviews scored by a Claude judge). Claude reviewers were excluded here to keep judging cross-family. Models reviewed the PR diff plus relevant repository files with no comment limit, and we matched review lengths after generation `[T4]`.*

When models could post unlimited comments, raising reasoning effort increased recall across all four models tested, by +1.62 to +11.53 percentage points (pp). However, high-effort reviews were also longer.

To separate review quality from review length, we controlled for comment count. On each PR, we kept the low-effort review as written and trimmed the paired high-effort review to the exact same number of comments, keeping its highest-severity findings first. For example, if a low-effort review posted three comments and its high-effort pair posted six, we kept only the three highest-severity comments from the high-effort review. Once comment counts matched, the high-effort gains disappeared `[T4]`:

| Model (16 buggy PRs) | Unlimited (high − low) | Top-severity match (high − low) | Random match (high − low) |
|---|---:|---:|---:|
| Gemini 4 Neon | +11.53 pp | **−0.33 pp** | −1.06 pp |
| Gemini 4 Hydrogen | +5.55 pp | **−0.11 pp** | −1.14 pp |
| GPT-6.2 Sol | +3.69 pp | **−0.25 pp** | −0.44 pp |
| GPT-6 Luna | +1.62 pp | **−0.93 pp** | −0.93 pp |

None of the four length-matched differences was distinguishable from zero (all four 95% confidence intervals included zero). We also calculated the expected recall for a random selection of the same number of comments. Selecting comments at random also yielded small negative differences (−1.14 to −0.44 pp, all four 95% confidence intervals including zero), which weakens the explanation that noisy severity labels caused the drop `[T4]`.

Because trimming after generation gives a model no chance to pick which comments to keep, Section 4 tests an upfront cap.

---

## 4. Reasoning Effort Under a Two-Comment Limit

*Setup: We tested five models on 75 pre-registered PRs under a two-comment cap (1,125 reviews across 40 repositories), compared them with an earlier 23-PR test (`K = 2` and `K = 5`), and ran a 392-review repeatability check across all 98 PRs `[T5]`, `[T9]`–`[T13]`.*

### 4.1 Pre-registered test across five models (75 new PRs, `K = 2`)

We pre-registered a benchmark of 75 new AACR-Bench PRs across 40 repositories (493 known bugs) with an upfront limit of at most 2 comments per PR. Before the study, we defined a meaningful gain as an increase of at least 5 percentage points in mean recall. If a model's 95% confidence interval (CI) stayed entirely below +5 pp, we ruled out a meaningful gain. If it crossed both 0 and +5 pp, we marked the result inconclusive.

We tested three low-cost models (GPT-6 Luna, Claude Haiku 5.5, and Gemini 4 Hydrogen) and two higher-cost models (GPT-6.2 Sol and Claude Sonnet 5.5). Each model reviewed every PR three times: two low-effort passes (`low1`, `low2`) and one high-effort pass (`high`), totaling 1,125 reviews (675 low-cost + 450 higher-cost). Running a second low-effort pass let us measure run-to-run noise (`low2 − low1`) and test a multi-pass baseline combining both low passes (allowing up to 4 comments total). GLM-5.3 graded all reviews blind, and independent Astra checks matched GLM-5.3 on 80% to 90% of sampled reviews across every batch `[T10]`, `[T12]`, `[T13]`.

Only GPT-6.2 Sol showed a statistically significant recall gain at high effort (+4.63 pp, or +3.38 pp without two unresolved low-effort grades). The estimate was below five percentage points, although its confidence interval included larger gains. Hydrogen showed no meaningful gain, and results for Luna, Haiku, and Sonnet were inconclusive. High effort raised cost per matched bug by 19% to 157% across all five models:

| Model & Policy (75 new PRs, `K = 2`) | Matches | Mean PR recall | High − low (95% CI, verdict) | Comments / PR | Uncached USD / match |
|---|---:|---:|---|---:|---:|
| **GPT-6 Luna · low1** *(4 malformed)* | 33 | 8.44% | — | 0.73 | **\$0.00254** |
| GPT-6 Luna · high | 33 | 10.40% | +1.97 pp [−1.55, +5.45] *(inconclusive)* | 0.87 | \$0.00376 *(+48%)* |
| GPT-6 Luna · two low *(≤4 comments)* | **44** | 10.57% | — | 1.51 | \$0.00395 |
| **Claude Haiku 5.5 · low1** | **68** | 20.77% | — | 1.88 | **\$0.00344** |
| Claude Haiku 5.5 · high | 68 | 23.54% | +2.76 pp [−0.81, +7.00] *(inconclusive)* | 1.92 | \$0.00548 *(+59%)* |
| **Claude Haiku 5.5 · two low** *(≤4 comments)* | **96** | **26.45%** | — | 3.69 | **\$0.00496** |
| **Gemini 4 Hydrogen · low1** | 39 | 12.85% | — | 0.76 | **\$0.00650*** |
| Gemini 4 Hydrogen · high *(1 malformed, 1 unres.)* | 45 | 12.87% | **+0.02 pp [−3.69, +3.01]** *(no meaningful gain)* | 1.16 | \$0.01668* *(+157%)* |
| **Gemini 4 Hydrogen · two low** *(≤4 comments)* | **46** | **13.67%** | — | 1.47 | **\$0.01102*** |
| **GPT-6.2 Sol · low1** *(2 unres.)* | 45 | 12.37% | — | 1.51 | \$0.04004 |
| GPT-6.2 Sol · high | 51 | 17.00% | **+4.63 pp [+1.63, +8.08]** *(sig. gain)* | 1.61 | \$0.04747 *(+19%)* |
| GPT-6.2 Sol · two low *(≤4 comments)* | **55** | 15.97% | — | 3.00 | \$0.06550 |
| **Claude Sonnet 5.5 · low1** *(6 unres.)* | 73 | 22.42% | — | 1.84 | \$0.04168† |
| Claude Sonnet 5.5 · high *(1 unres.)* | 75 | 23.33% | +0.92 pp [−3.80, +5.90] *(inconclusive)* | 1.68 | \$0.05847† *(+40%)* |
| **Claude Sonnet 5.5 · two low** *(≤4 comments)* | **98** | **28.82%** | — | 3.73 | \$0.06251† |

*Malformed JSON replies and unresolved judge grades count as zero matches at full cost. \*Hydrogen pricing uses the \$0.10/\$0.50 per million tokens fast-tier rate, including ~11k fixed system-prompt tokens per call; under the higher \$1.50/\$7.50 Gemini rate, dollar figures scale by 15× with the same 2.57× high/low cost ratio `[T12]`. †Sonnet USD reflects uncached API list rates; CLI-billed cost was \$0.0777/match at `low1`, \$0.0936/match at `high`, and \$0.1162/match for `two low` `[T13]`.*

* Equal-PR weighting (§2) explains why Luna and Haiku had identical match counts at low and high effort yet slightly higher mean PR recall at high effort, and why Hydrogen's mean PR recall stayed flat despite six additional matches. Dropping unresolved grades did not change any low-cost verdict `[T10]`, `[T12]`.
* For Sonnet, excluding the seven PRs with an unresolved grade turned its +0.92 pp estimate negative (−1.54 pp), while high effort more than tripled latency (5.6s to 18.4s per PR). For Sol, high effort more than doubled latency (11.9s to 29.5s) and still left Sol behind low-effort Haiku `[T13]`.
* Repeat low-effort runs (`low2 − low1`) shifted recall by roughly 1 pp or less for Luna (−0.62 pp), Haiku (−0.67 pp), and Sol (+1.02 pp). Sonnet's estimated difference fell from +2.34 to +0.07 pp after excluding unresolved grades. Hydrogen dropped by 2.73 pp (95% CI [−5.11, −0.62]), far larger than its +0.02 pp high-effort change `[T12]`, `[T13]`. Comparing high effort against each model's two-run low average left Sol at +4.12 pp and Sonnet at −0.25 pp (95% CI [−3.81, +3.29], ruling out a 5-point gain) `[T13]`.
* With up to four comments per PR instead of two, combining `low1` and `low2` matched more bugs than one high-effort pass for every model, lowering cost per match for Haiku and Hydrogen and raising it for Luna, Sol, and Sonnet `[T10]`, `[T12]`, `[T13]`.

### 4.2 Why our earlier 23-PR test looked different

An earlier `K = 2` test on 23 PRs across 16 repositories (217 known bugs) looked different in both directions: the two low-cost models showed clear gains that did not recur on 75 PRs, while GPT-6.2 Sol looked slightly negative (−1.55 pp) on 23 PRs before gaining +4.63 pp on 75 PRs `[T5]`, `[T9]`. Widening the cap to `K = 5` on those same 23 PRs reduced Luna's estimated gain from +8.73 to +3.58 pp and increased Hydrogen's from +4.92 to +10.35 pp:

| Model (earlier 23-PR set; paired n) | `K = 2` gain (high − low, 95% CI) | `K = 5` gain (high − low, 95% CI) |
|---|---|---|
| **GPT-6.2 Sol** *(n = 21)* | −1.55 pp [−4.89, +1.62] | −1.00 pp |
| **Claude Sonnet 5.5** *(n = 21)* | +1.16 pp [−3.03, +5.19] | — |
| **GPT-6 Luna** *(n = 23 at `K = 2`, 22 at `K = 5`)* | **+8.73 pp [+3.19, +16.06]** | +3.58 pp [−1.22, +7.34] |
| **Gemini 4 Hydrogen** *(n = 23)* | **+4.92 pp [+1.65, +8.88]** | +10.35 pp [+5.37, +16.16] |

*Paired counts reflect PRs with complete valid grades (19 shared PRs across Sol, Sonnet, and Luna `[T5]`). A blinded audit by the author of 30 sampled `K = 2` matches from this set confirmed 30/30 judge matches, 28/30 valid bugs, and 21/30 high-severity P1 bugs `[T14]`.*

Why did Luna's +8.73 pp gain drop to +1.97 pp on the 75 new PRs? Luna's high-effort recall was nearly identical on the two sets, 10.33% and 10.40%. Its low-effort recall differed by nearly seven points (1.60% vs. 8.44%, while a second low-effort pass in the earlier 23-PR study had already scored 5.90% `[T10]`).

To see whether the gap persisted, we ran a repeatability study (Study B), repeating each effort setting twice on identical SHA-256-verified packets across all 98 PRs (392 fresh Luna `K = 2` reviews across 23 original plus 75 new PRs; 90% Astra agreement) `[T11]`:

| GPT-6 Luna (`K = 2`) | Original (23 PRs) | Follow-up (75 PRs) | Gap (Orig − New) |
|---|---:|---:|---:|
| Earlier `low1` → `high` recall | 1.60% → 10.33% | 8.44% → 10.40% | — |
| **Earlier gain (`high − low1`)** | **+8.73 pp** | **+1.97 pp** | **+6.76 pp** |
| Fresh low → high recall *(2-run means)* | 7.93% → 9.85% | 8.08% → 9.51% | — |
| **Fresh gain *(2-run mean, 95% CI)*** | **+1.92 pp [−1.11, +5.09]** | **+1.43 pp [−1.09, +4.15]** | **+0.49 pp [−3.54, +4.65]** |
| PRs changing recall between repeat runs *(low vs. high)* | 26.1% vs. **13.0%** | 25.3% vs. **14.7%** | — |

The gap between the estimated gains fell from +6.76 to +0.49 pp (95% CI, −3.54 to +4.65): on the exact same 23 PRs, fresh low-effort recall rose to 7.93%, matching the 8.08% on the 75 new PRs, while high effort stayed near 10%. Because we reran the tests later, we cannot separate run variation from model or judge changes (though the earlier 5.90% second low pass points toward run variation).

Recall changed less frequently between high-effort runs (13.0% to 14.7% of PRs) than between low-effort runs (25.3% to 26.1%), though the average size of those swings across all PRs stayed similar. Eleven low-effort retries lacked initial-attempt usage receipts `[T11]`.

---

## 5. Cost and Recall for Five Models at Low Effort

*Setup: We compared all five models on the 75 benchmark PRs from Section 4 (including 450 valid reviews for Sol and Sonnet, with 80% to 90% Astra judge agreement). We also rated the severity of all 493 bugs (checked by a 36-item blinded author audit) and ran 128 `K = 2` reviews on 16 clean PRs with cross-model and author false-alarm audits `[T9]`, `[T12]`, `[T13]`, `[T14]`.*

### 5.1 Five models head-to-head on the same 75 PRs (`K = 2`, low effort)

Because raw recall treats a minor style comment the same as a crash, GPT-6.3 Astra and Claude Opus 5.5 independently rated all 493 benchmark bugs as P0/P1 (serious), P2 (moderate), or P3 (minor) `[T12]`. About 75% of benchmark bugs are minor P3 issues (74.4% Astra; 77.9% Opus). Both models jointly flagged 12 bugs (9 PRs) as serious (P0/P1), and at least one flagged 28 bugs (18 PRs).

To check those labels against human judgment, the author (the sole human rater) rated 36 items blind to model labels: all 28 model-flagged P0/P1 bugs plus 8 P2 controls `[T14]`. The author classified 23 of the 28 model-flagged bugs (confirming 12/12 dual-model P0/P1 bugs) and 5 of the 8 controls as serious, yielding 28 author-rated P0/P1 bugs across 18 PRs. The table below reports both bug counts and equal-PR mean recall across the affected PRs:

| Model on 75 new PRs (`K = 2`, low effort) | Tier | Matches (PR recall) | Comments / PR | Model P0/P1 *(12; PR rec.)* | Author P0/P1 *(28; PR rec.)* | Uncached USD / match |
|---|---|---:|---:|---:|---:|---:|
| **Claude Sonnet 5.5 · low** *(6 unres. = 0)* | Higher-cost | **73 (22.42%)** | 1.84 | 9 (77.8%) | 14 (54.6%) | \$0.04168† |
| **Claude Haiku 5.5 · low1** | Low-cost | **68 (20.77%)** | 1.88 | 8 (72.2%) | 13 (46.3%) | **\$0.00344** |
| **Gemini 4 Hydrogen · low1** | Low-cost | 39 (12.85%) | 0.76 | **9** (83.3%) | **14** (53.7%) | \$0.00650* |
| **GPT-6.2 Sol · low** *(2 unres. = 0)* | Higher-cost | 45 (12.37%) | 1.51 | 8 (77.8%) | 11 (42.6%) | \$0.04004 |
| **GPT-6 Luna · low1** | Low-cost | 33 (8.44%) | 0.73 | 5 (44.4%) | 7 (24.1%) | **\$0.00254** |
| *(Ref)* **Claude Haiku 5.5 · two low** *(≤4 comments)* | Low-cost | **96 (26.45%)** | 3.69 | 9 (83.3%) | — | **\$0.00496** |

*Percentages in the P0/P1 columns are equal-PR mean recall across the affected PRs (9 PRs for dual-model P0/P1; 18 PRs for author P0/P1), not raw match counts divided by 12 or 28. \*Hydrogen uses the fast-tier tariff from Section 4.1 (`[T12]`). †Sonnet USD reflects uncached API list rates; CLI-billed cost was \$0.0777 per match (`[T13]`).*

At low effort on these 75 PRs `[T12]`, `[T13]`, `[T14]`:

* Haiku matched 68 bugs vs. 45 for Sol, an 8.40 pp lead in mean recall (95% CI [3.64, 13.90]) at one-twelfth the cost per match. Even at high effort, Sol still trailed low-effort Haiku at 14× the cost per match, and trailed high-effort Haiku by 6.54 pp. Low-effort Sol also showed no clear advantage over Hydrogen (−0.48 pp).
* Sonnet matched 73 bugs vs. 68 for Haiku (+1.65 pp mean recall, 95% CI [−4.05, +7.30], or +3.87 pp without the six PRs the judge failed to grade), at roughly 12× the uncached API cost per match (or 22.6× comparing Sonnet's observed CLI bill against Haiku's uncached API estimate). At high effort, Sonnet and Haiku had nearly identical mean recall (−0.20 pp) at 10.7× the uncached cost. With up to four comments per PR, two low passes of Haiku caught 96 bugs for \$0.48, compared with 73 bugs for \$3.04 from one low pass of Sonnet (or 98 for \$6.13 from two low passes).
* Within the higher-cost tier, Sonnet beat Sol by +10.05 pp (95% CI [+5.38, +15.27]) in half the latency (5.6s vs. 11.9s per PR).
* On serious bugs, low-effort recall was similar across Sonnet, Hydrogen, Haiku, and Sol, while Sol and Sonnet cost 8× to 24× as much per serious match. At high effort, serious-bug counts changed by at most two matches except for Luna, which rose from 7 to 13 author-rated P0/P1 bugs and 5 to 9 dual-model bugs `[T13]`, `[T14]`.

### 5.2 Comment volume on clean PRs and whole-stream cost

Haiku matched 68 bugs and averaged 1.88 comments per PR, while Luna matched 33 and averaged 0.73. To measure comment volume on PRs with no known bugs directly, we ran `K = 2` reviews on our 16 clean PRs for four models: Luna, Sol, Haiku, and Sonnet (126 of 128 calls valid) `[T9]`, `[T13]`.

To estimate cost when most PRs have no bugs, we assumed that 10% of PRs had bugs (using the 75-PR catch rates) and 90% were clean (using the 16-PR clean costs):

| Model at `K = 2` (low effort) | 75-PR recall | 16-PR clean comments *(silent PRs)* | Clean at high | Assumed 10%-bug USD / match |
|---|---:|---:|---:|---:|
| **GPT-6 Luna** | 8.44% | **14 (0.93/PR; 5/15 silent)** | 12 (8/16 silent) | **\$0.0285** (4.40 / 100 PRs) |
| **GPT-6.2 Sol** | 12.37% | 21 (1.40/PR; 2/15 silent) | 23 (3/16 silent) | \$0.4349 (6.00 / 100 PRs) |
| **Claude Haiku 5.5** | **20.77%** | **25 (1.56/PR; 3/16 silent)** | 29 (1/16 silent) | **\$0.0316** (9.07 / 100 PRs) |
| **Claude Sonnet 5.5** | 22.42% | 31 (1.94/PR; 0/16 silent) | 24 (3/16 silent) | \$0.417–\$0.781† (9.73 / 100 PRs) |

*One Luna low call and one Sol low call lacked terminal usage logs (15 valid PRs each). †Sonnet's range reflects minimal vs. full CLI system-prompt overhead (`[T9]`, `[T13]`).*

Under the `K = 2` cap, clean-PR comments fell at high effort for Luna and Sonnet, and rose slightly for Sol (1.40 to 1.44 per PR) and Haiku (paired +0.25 comments/PR, 95% CI [0.00, +0.56]). At low effort, Haiku produced fewer comments than Sonnet (25 vs. 31) and caught over twice as many bugs per 100 PRs as Luna at nearly the same assumed 10%-bug cost per match. Under that assumed 10% bug rate, Sol and Sonnet cost 13× to 25× as much per match as Haiku.

To check whether those `K = 2` clean-PR comments were real edge cases or false alarms, we ran two blinded audits on the 91 low-effort comments `[T13]`, `[T14]`. First, GPT-6.3 Astra and Claude Opus 5.5 independently classified all 91 comments blind to model identity: each model flagged 15 of 91 comments (16.5%) as false positives, agreeing jointly on 9 of 91 (9.9%, binary false-positive κ = 0.52). By model, dual-confirmed false positives were 0 of 21 for Sol, 2 of 25 (8.0%) for Haiku, 3 of 31 (9.7%) for Sonnet, and 4 of 14 (28.6%) for Luna. Second, the author (sole human rater) audited a blinded stratified sample of 32 comments (8 per model): 25 of 32 (78.1%, Luna 7, Haiku 7, Sonnet 6, Sol 5) were rated valid defects, 7 (21.9%) nitpicks, and 0 false positives (whereas on those same 32 comments, Astra flagged 7 and Opus flagged 6 as false positives, 4 jointly). Because the author is not a maintainer of these repositories and evaluated unfamiliar codebases across six languages from PR diffs and excerpts, the author may have classified more findings as valid defects than maintainers would. Neither audit indicated a higher false-alarm share for Haiku than for Sonnet, though the human sample was small (8 comments per model) and the two model raters disagreed on nearly half of four-class labels.

---

## 6. Open-Source PR Streams

*Setup: 80 historical replays + 12 new OpenFeature SDK PRs (Luna; plus Sonnet on 12 new PRs), 80 historical Metabase PRs (68 complete across all three policies, Luna), a later Haiku replay of all 160 historical PRs, and an uncapped cross-model and author audit of all 56 silent user-opened PRs `[T8]`, `[T9]`, `[T12]`, `[T14]`, `[T15]`.*

All 75 PRs in the capped recall comparison had known bugs. For OpenFeature and Metabase, we had no complete list of defects, and teams pay to review every incoming PR. We counted a bug only when two blind AI judges jointly confirmed a distinct failure on a PR. For both Luna and Haiku, one low-effort pass had the lowest cost per confirmed bug on both projects. The first table shows the original Luna replay, and the second shows both models graded together:

| Live PR Stream & Luna Policy (`K = 2`) | Review USD | Confirmed bugs | P0/P1 | USD / confirmed bug |
|---|---:|---:|---:|---:|
| **OpenFeature past (80 PRs; 71 silent, 54 bot)** · One low | \$0.01035 | **5** | 0 | **\$0.00207** |
| OpenFeature past · One high | \$0.02383 | 1 | 0 | \$0.02383 *(11.5× costlier)* |
| OpenFeature past · Two low *(+3 from 2 .NET PRs)* | \$0.02096 | **8** | 0 | \$0.00262 |
| **Metabase past (68 complete of 80; 40 silent, 5 bot)** · One low | \$0.02299 | 3 | 0 | **\$0.00766** |
| Metabase past · One high | \$0.05370 | **4** | **1** | \$0.01343 |
| Metabase past · Two low *(deduplicated)* | \$0.04464 | 3 | 0 | \$0.01488 |

*Two low on Metabase includes a small prompt-cache discount. At uncached list rates it cost \$0.0456, or \$0.0152 per bug. All other rows are the same at either rate.*

We later ran Haiku on the same 160 PRs and graded both models together under one procedure. Luna's counts differ from the table above because of the new grading `[T15]`:

| Model & policy (`K = 2`) | Review USD | Confirmed bugs | P0/P1 | USD / confirmed bug |
|---|---:|---:|---:|---:|
| **OpenFeature (80 PRs)** · Haiku, one low | \$0.0458 | 4 | 0 | **\$0.0115** |
| OpenFeature · Haiku, one high | \$0.0821 | 4 | 0 | \$0.0205 |
| OpenFeature · Haiku, two low | \$0.0870 | 6 | 0 | \$0.0145 |
| OpenFeature · Luna, one low | \$0.0104 | 3 | 0 | **\$0.0035** |
| OpenFeature · Luna, one high | \$0.0238 | 2 | 0 | \$0.0119 |
| OpenFeature · Luna, two low | \$0.0210 | 3 | 0 | \$0.0070 |
| **Metabase (79 PRs; 1 unresolved)** · Haiku, one low | \$0.1032 | 10 | 0 | **\$0.0103** |
| Metabase · Haiku, one high | \$0.2363 | 9 | 1 | \$0.0263 |
| Metabase · Haiku, two low | \$0.2064 | 10 | 0 | \$0.0206 |
| Metabase · Luna, one low | \$0.0263 | 5 | 0 | **\$0.0053** |
| Metabase · Luna, one high | \$0.0633 | 5 | 0 | \$0.0127 |
| Metabase · Luna, two low | \$0.0520 | 6 | 0 | \$0.0087 |

* On 68 Metabase PRs (94% human-opened), one low-effort pass had the lowest cost per confirmed bug (\$0.00766), catching 3 bugs vs. 4 at high effort (an average difference of −0.015 bugs per PR, 95% CI [−0.074, +0.029]). However, only the high-effort pass found the one bug the models rated serious (P0/P1) `[T9]`. On 80 OpenFeature PRs, one low-effort pass was also cheapest (\$0.00207 vs. \$0.02383 at high effort, which caught 1 bug vs. 5). The 54 bot-opened PRs made up 67.5% of PRs and 39.8% of Luna's review spend while drawing zero comments from Luna `[T8]`.
* We then ran Haiku on the same 160 historical PRs with the same prompt, comment cap, and three passes. The two Luna replays had used different judging procedures. To compare the models fairly, we pooled Haiku's comments with Luna's, hid the model and effort, and had the same two judges grade them together. For both models and both projects, one low-effort pass had the lowest cost per confirmed bug. For Haiku, high effort cost 1.8× as much per bug on OpenFeature (95% CI [0.57, 3.77]) and 2.5× as much on Metabase (95% CI [1.76, 3.94]) `[T15]`.
* The OpenFeature result for Haiku is weak evidence. It rests on 4 to 6 bugs per policy, and the second low-effort pass, taken alone, cost about the same per bug as high effort (\$0.0206 vs. \$0.0205). Under a stricter grouping rule, high effort was cheapest on OpenFeature, based on 1 or 2 bugs per policy `[T15]`.
* Haiku found more bugs than Luna but posted many more comments. Across the 160 PRs, its first low-effort pass posted 210 comments, of which the judges confirmed 14 distinct bugs. Luna posted 29 comments for 8 bugs. Haiku cost 2.3× as much per confirmed bug as Luna (\$0.0106 vs. \$0.0046, 95% CI for the ratio [1.06, 3.74]), a wider gap than the benchmark-based estimate in Section 5.2 `[T15]`.
* On the 12 new OpenFeature PRs (9 silent, 0 confirmed bugs), we ran low effort first. With prompt caching, the high-effort run cost \$0.012 less (\$0.083 vs. \$0.095). At uncached list prices, we estimate it would have cost \$0.029 more (\$0.104 vs. \$0.075) `[T8]`. Teams should report both costs.
* Two models (GPT-6.3 Astra and Claude Opus 5.5) ran uncapped audits on all 56 silent user-opened PRs (36 Metabase, 17 past OpenFeature, 3 new OpenFeature; bot PRs excluded) and jointly agreed on 19 bugs (16 moderate P2, 3 minor P3) in 12 of the 56 PRs (21.4%, 95% CI 12.7%–33.8%) `[T12]`. The model audit classified none as serious (0/56, 95% upper bound 6.4%). Blind to model labels, the author (sole human rater) rated 11 of the 16 moderate bugs as serious (P1), across 7 of the 56 PRs (12.5%) `[T14]`.

---

## 7. Output Limits, Added Context, and Filtering

*Setup: 16 clean PRs (576 uncapped runs), 20-PR uncapped buggy pilot (pooled recall), context-size tests, and a 10-PR second-pass filtering test `[T2]`, `[T3]`, `[T4]`, `[T6]`, `[T14]`.*

* **Clean-PR comments without a cap.** Across 16 clean PRs (three uncapped repeats), higher effort increased comment counts for both higher-cost models: +0.77 to +1.19 extra comments per PR for Sonnet 5.5, and +0.65 to +1.02 for Sol 6.2 (all 95% CIs above zero) `[T3]`. In a blinded audit of 24 sampled comments on PRs with no known bugs (12 from low effort and 12 from high effort), the author judged 20 of 24 (83%) to be valid defects, 4 as nitpicks, and 0 as false positives `[T14]`. Because the sample split evenly between low and high effort, this checks clean-PR comments overall rather than the extra high-effort comments alone.
* **Output-token cutoffs.** On the 20-PR uncapped pilot, eight of 40 buggy reviews (and 23 of 96 clean reviews) from DeepSeek V4.1 Flash returned no answer after using all 32,768 output tokens for reasoning, costing 12.6 to 13.4 pp of pooled recall. All eight dropped buggy reviews returned answers when we doubled the limit to 65,536 tokens `[T2]`.
* **Added repository context.** On the 20-PR pilot, adding repository files cut high-effort reasoning tokens by roughly 600 to 720 tokens per PR for Claude and GPT. On the 16 separate PRs from Section 3, however, comparing relevant vs. unrelated code barely changed reasoning tokens for Hydrogen, Sol, and Luna. Gemini 4 Neon was the outlier: it used 2,392 more reasoning tokens on relevant code than on unrelated code (n = 15). Compared with seeing only the diff, Neon used fewer reasoning tokens with unrelated code (−1,219 tokens, n = 15), while relevant code showed no clear change (n = 16) `[T4]`.
* **Second-pass filtering.** On 5 buggy PRs (53 known bugs) and 5 clean PRs, passing exhaustive low-effort reviews through a second verifier model reduced both clean-PR comments and valid bug matches. After DeepSeek filtered Sol's reviews, matches fell from 18 to 6 and comments on the clean set fell from 24 to 8. After Sol filtered Sonnet, matches fell from 13 to 8 and clean comments fell from 12 to 8 `[T6]`.

---

## 8. Recommendations and Limitations

### 8.1 Recommendations

Set a comment limit before each review. Under a two-comment limit on the 75-PR benchmark, higher reasoning effort increased cost per match for every model. Only Sol showed a statistically significant recall improvement (§4.1).

Compare models at low reasoning effort before increasing effort. At low effort, Haiku matched 68 bugs and Sonnet matched 73, while Sonnet cost approximately twelve times as much per match (§5.1). On the historical PRs, one low-effort pass also had the lowest cost per confirmed bug for both models we tested (§6).

Measure cost per human-confirmed serious bug across every incoming PR. Include silent reviews, bot PRs, failed calls, and cache charges (§6, §7). Ask maintainers to assess severity and false alarms on a sample of findings, particularly where automated judges disagree (§5.2, §6). We did not measure this cost ourselves. Our cost figures count bugs that matched the benchmark or that two AI judges confirmed.

### 8.2 Limitations

* **Single-rater external human audit (affects severity and clean-PR defect estimates).** The author was the only human rater for all 138 audited items (30 `K = 2` matches, 24 uncapped clean-PR comments, 36 benchmark severity items, 16 silent live-PR bugs, and 32 `K = 2` clean-PR comments), blind to model, effort level, and model audit labels `[T14]`. In addition, the author is not a maintainer of these repositories and evaluated unfamiliar codebases across six languages from PR diffs and excerpts. The author may have classified more findings as valid defects than maintainers would. An independent second-rater check is planned for a future revision.
* **Scope of wider caps and live PR streams.** On our main 75-PR benchmark, we tested only a two-comment cap (`K = 2`). The looser five-comment cap (`K = 5`) ran only on the earlier 23-PR set `[T9]`, so we cannot say whether higher effort would pay off on the 75 PRs with five comments allowed. Also, our historical live-PR replays (OpenFeature and Metabase) tested only Luna and Haiku. Live-stream cost patterns for the other models remain inferred from the benchmark and clean-PR split rather than measured directly on those streams `[T8]`, `[T9]`. The confirmed-bug counts on those streams are small (at most 10 per policy on either project), and no human checked the bugs confirmed in the Haiku replay. One of its two judges, Sonnet, comes from the same vendor as Haiku `[T15]`.
* **Repeatability timing and missing retry logs (affects Study B attribution and spend).** Because Study B ran later in time, it cannot separate random run variation from possible model or judge drift, and 11 low-effort retries lacked initial-attempt usage logs `[T11]`.
* **Unaudited subsets and early pilot telemetry (limits bot-PR and pilot claims).** The silent live-PR audit excluded bot PRs `[T12]`. Three smaller caveats apply to the early 20-PR pilot: incomplete GPT token logs prevented a matched-cost comparison of added context vs. higher effort `[T1]`, pilot precision checks were small (3 ratings per setting by one rater) `[T2]`, and four single-run DeepSeek clean records differ from an earlier snapshot (the three-run clean split reproduces byte-for-byte `[T7]`).
* **Public repository data (potential pretraining overlap).** All benchmark and live PRs come from public GitHub repositories and may appear in model pretraining data.

---

## References

* **`[R1]`** Ryan Ehrlich, Bradley Brown, Jordan Juravsky, Ronald Clark, Christopher Ré, and Azalia Mirhoseini (2025). *CodeMonkeys: Scaling Test-Time Compute for Software Engineering*. https://arxiv.org/abs/2501.14723.
* **`[R2]`** Lei Zhang, Yongda Yu, Minghui Yu, Xinxin Guo, Zhengqi Zhuang, Guoping Rong, Dong Shao, Haifeng Shen, Hongyu Kuang, Zhengfeng Li, Boge Wang, Guoan Zhang, Bangyu Xiang, and Xiaobin Xu (2026). *AACR-Bench: Evaluating Automatic Code Review with Holistic Repository-Level Context*. https://arxiv.org/abs/2601.19494.
* **`[R3]`** Zhiyu Li, Shuai Lu, Daya Guo, Nan Duan, Shailesh Jannu, Grant Jenks, Deep Majumder, Jared Green, Alexey Svyatkovskiy, Shengyu Fu, and Neel Sundaresan (2022). *Automating Code Review Activities by Large-Scale Pre-training (CodeReviewer)*. ESEC/FSE 2022. https://arxiv.org/abs/2203.09095.
* **`[R4]`** Rosalia Tufano, Simone Masiero, Antonio Mastropaolo, Luca Pascarella, Denys Poshyvanyk, and Gabriele Bavota (2022). *Using Pre-Trained Models to Boost Code Review Automation*. ICSE 2022. https://arxiv.org/abs/2201.06850.

---

## Appendix: Technical Notes & Run Records

### `[T1]` Protocol & Transports
All runs disabled repository browsing and tool use: DeepSeek V4.1 Flash ran via direct HTTP (`none`/`medium`), GPT-6.2 Sol and GPT-6 Luna via the signed-in Responses client (`low`/`high`), Claude Sonnet 5.5 via the isolated CLI (`low`/`high`), and Gemini 4 Neon and Hydrogen via the headless CLI verified single-turn with zero tool calls. The early pilot used 20 defect PRs (241 known bugs) and 16 signed-off clean PRs across five languages. Incomplete GPT token logs in that pilot prevented a matched-cost comparison of added context vs. higher effort.

### `[T2]` 20-PR Defect Pilot & Output-Token Cutoff
Scored by two cross-family judges (226 of 240 cells delivered, 10,000 PR-cluster bootstrap resamples). High-minus-low pooled recall was +2.5 pp for Sonnet (diff and repo) and +2.1 to +2.7 pp for Sol (all 95% CIs included zero). DeepSeek V4.1 Flash lost 12.6 to 13.4 pp at medium effort because 8 of 40 buggy runs hit its 32,768-token output limit. Raising the cap to 65,536 tokens recovered all 8 runs. Pilot precision checks used 3 ratings per condition by one rater.

### `[T3]` 16-PR Clean Split (Uncapped)
Three uncapped replicates across 16 clean PRs (576 attempted cells: GPT 191/192, Claude 133/192 due to 59 provider errors with all 16 PRs covered, DeepSeek 93/96 at `none` and 63/96 at `medium` with 23 output-budget exhaustions). Across 5,000 paired PR resamples, higher effort added +0.77 to +1.19 comments/PR for Sonnet and +0.65 to +1.02 for Sol (all four 95% CIs above zero).

### `[T4]` Held-Out 16-PR Volume Control & Reasoning-Token Study
759 of 768 uncapped reviews were scored across 15 new repositories by a single Claude judge. All four length-matched recall 95% CIs included zero, and exact random-selection expectations (trimming high-effort reviews to match low-effort counts) were −1.06 pp (Neon), −1.14 pp (Hydrogen), −0.44 pp (Sol), and −0.93 pp (Luna), all four 95% CIs including zero. On the 20-PR pilot, adding repository files reduced high-effort reasoning tokens for Claude (−595 defect, −602 clean) and GPT (−596 defect, −719 clean, all four 95% CIs below zero). On the 16 held-out PRs (relevant minus unrelated code), only Neon shifted strongly (+2,392 tokens/PR, 95% CI +1,280 to +3,586, n = 15, driven by −1,219 on unrelated code vs. diff-only).

### `[T5]` Earlier 23-PR `K = 2` Benchmark
197 of 207 records were scored by GLM-5.3 across 16 repositories (217 known bugs) using equal-PR weighting and repo-clustered 95% bootstrap CIs. Complete paired PR counts were 23 for Luna, 21 for Sol, and 21 for Sonnet (19 shared PRs across 12 repositories).

### `[T6]` Second-Pass Filtering Pilot
Exploratory uncapped test on 5 defect PRs (53 known bugs) and 5 clean PRs, using DeepSeek as verifier during a Claude quota block. DeepSeek filtering cut Sol matches from 18 to 6 (clean comments 24 to 8), and Sol filtering cut Sonnet matches from 13 to 8 (clean comments 12 to 8).

### `[T7]` Clean-Lock Audit
An older single-replicate DeepSeek clean snapshot disagrees with current replicate-1 receipts on 4 of 12 cells. The three-replicate clean lock used in Section 7 reproduces byte-for-byte via `clean_scorer.py`.

### `[T8]` OpenFeature Live PR Stream
Evaluated across five OpenFeature SDKs, counting a bug only when two blind judges confirmed a distinct failure. On 80 historical PRs, 54 bot PRs accounted for 67.5% of PRs and 39.8% of spend with zero comments. On 12 new PRs (9 silent, 0 confirmed bugs), Sonnet billed \$0.09526 at low effort vs. \$0.08317 at high effort with prompt caching, compared with \$0.07466 vs. \$0.10402 at uncached list rates.

### `[T9]` Clean `K = 2` Split, `K = 5` Cap Test, & Metabase Replay
Clean `K = 2` ran 96 planned calls on 16 clean PRs (94/96 valid, missing usage logs on 1 Luna low and 1 Sol low call). On the earlier 23 PRs, widening from `K = 2` to `K = 5` shifted high-minus-low recall by +5.43 pp for Hydrogen [+1.94, +9.59], −5.54 pp for Luna [−14.10, +1.37], and +1.25 pp for Sol [−3.69, +7.26]. On 80 Metabase PRs (75 user, 5 bot, 68 complete after 12 unresolved), both low policies differed from high by −0.015 bugs/PR [−0.074, +0.029].

### `[T10]` Pre-Registered 75-PR Benchmark: Luna & Haiku
Frozen Dec 11, 2026 (`lock.json` + `APPROVED`, zero deviations): 75 unseen AACR-Bench PRs across 40 repositories (493 known bugs, max 4 PRs/repo). Haiku ran via isolated CLI `--safe-mode` (\$0.10/\$0.50 per MTok uncached list rates, 5× surcharge >100k input). Haiku delivered 225/225 usable reviews and Luna delivered 217/225 (8 broken JSON scored 0 at full cost). GLM-5.3 had 4 unresolved Haiku grades (excluding them gave Haiku +2.69 pp, p = 0.212), and GPT-6.2 Astra matched GLM-5.3 on 50/60 (83.3%) sampled reviews. Repo-clustered Holm tests (10,000 resamples): Luna +1.97 pp (p = 0.276), Haiku +2.76 pp (p = 0.174), Luna minus Haiku −0.79 pp (p = 0.763).

### `[T11]` Study B: Luna Repeatability Across 98 PRs
392 fresh GPT-6 Luna reviews (two low, two high) on SHA-256-verified identical packets across all 98 PRs (23 original + 75 follow-up across 43 repositories). Five malformed low-effort replies scored 0, 0 grades were unresolved, and Astra matched GLM-5.3 on 54/60 (90.0%) reviews. Because Study B ran later in time, it cannot separate draw noise from model or judge drift, and 11 low-effort retries lacked initial-attempt usage logs.

### `[T12]` Pre-Registered Extension: Hydrogen, Severity Ratings, & Silent Audit
Two pre-analysis operational fixes were logged before scoring: a quota-detector pattern was narrowed to stderr/metadata only, and remaining Opus 5.5 severity calls moved to the isolated Claude CLI with identical inputs.
* **Hydrogen 75-PR (`K = 2`, 225 reviews):** 224/225 usable, 1 unresolved grade, 13/15 (86.7%) Astra agreement. High minus low was +0.02 pp (p = 0.992, or +0.56 pp without the unresolved grade). Repeat-low noise was −2.73 pp (p = 0.035). Pricing uses the \$0.10/\$0.50 fast-tier rate (11,006-token fixed preamble).
* **Model severity ratings (493 bugs):** GPT-6.3 Astra and Claude Opus 5.5 agreed on 96.8% of serious vs. non-serious labels (κ = 0.583), jointly flagging 12 P0/P1 bugs (9 PRs) and 28 by at least one model (18 PRs).
* **Silent live-PR audit (56 user-opened PRs):** Astra and Opus jointly confirmed 19 bugs (16 P2, 3 P3) across 12/56 PRs (21.4%, 95% CI 12.7%–33.8%) and 0/56 model-rated P0/P1 (95% upper bound 6.4%).

### `[T13]` Higher-Cost 75-PR Benchmarks, Haiku Clean Split, & Clean-PR Audit
All 450 Sol and Sonnet 75-PR reviews used the identical packets and prompt from `[T10]` at \$2/\$10 per MTok uncached API list rates (450/450 valid JSON, 0 missing usage).
* **Low1 (150 reviews, frozen Dec 12):** 8 unresolved GLM-5.3 grades (2 Sol, 6 Sonnet) and 24/30 (80.0%) Astra agreement. Holm contrasts vs. Haiku `low1`: Sonnet +1.65 pp (p = 0.585, or +3.87 pp without unresolved grades, p = 0.162), Sol −8.40 pp (p = 0.0016, or −8.76 pp without unresolved grades, p = 0.001), Sonnet minus Sol +10.05 pp (p = 0.0003).
* **High (150 reviews, frozen Dec 14):** 24 initial Sol attempts exited undispatched due to an inherited `ELECTRON_RUN_AS_NODE=1` variable (0 tokens spent) and were resumed cleanly under the same `lock.json`. 1 unresolved grade (Sonnet) and 24/30 (80.0%) Astra agreement. Holm high minus `low1`: Sol +4.63 pp (p = 0.0070, or +3.38 pp without unresolved grades, p = 0.038), Sonnet +0.92 pp (p = 0.718, or −1.54 pp without unresolved grades, p = 0.479). Vs. Haiku: Sol high trailed Haiku `low1` (−3.77 pp, p = 0.203) and Haiku high (−6.54 pp, p = 0.0465), while Sonnet high matched Haiku high (−0.20 pp, p = 0.946).
* **Low2 (150 reviews, frozen Dec 15):** 3 unresolved grades (1 Sol, 2 Sonnet) and 27/30 (90.0%) Astra agreement. Repeat-low noise (`low2 − low1`): Sol +1.02 pp (p = 0.556, or +0.37 pp without unresolved grades) and Sonnet +2.34 pp (p = 0.223, or +0.07 pp without unresolved grades). High vs. two-run low mean: Sol +4.12 pp (p = 0.0070, or +2.55 pp without unresolved grades, p = 0.060) and Sonnet −0.25 pp (p = 0.891). `two low` vs. `high`: Sol −1.03 pp (p = 0.489) and Sonnet +5.49 pp (p = 0.0102).
* **Haiku clean `K = 2` & cross-model clean-PR audit:** Haiku completed 32/32 valid calls on the 16 clean PRs (\$0.00284/PR low, \$0.00448/PR high). On all 91 low-effort clean-PR comments, Astra and Opus agreed on 50/91 four-class labels (κ = 0.39) and binary false-positive labels (κ = 0.52), confirming 9/91 (9.9%) false positives (Sol 0/21, Haiku 2/25, Sonnet 3/31, Luna 4/14).

### `[T14]` Blinded Author Human Audits (138 Items)
All 138 items were rated by the author alone (not a maintainer of the audited repositories), blind to model, effort level, and model labels.
* **Packet 1 (30 `K = 2` matches, 23-PR set):** 30/30 confirmed judge matches, 28/30 valid defects, 21/30 P1.
* **Packet 2 (24 uncapped clean-PR comments, 12 low + 12 high):** 20/24 valid defects (17 P1, 3 P2), 4/24 nitpicks, 0/24 false positives.
* **Packet 5A (36 75-PR benchmark bugs):** Confirmed 12/12 dual-model P0/P1 bugs plus 11/16 single-model P0/P1 and 5/8 P2 controls as serious (28 author P0/P1 across 18 PRs, κ = 0.25 vs. dual-model serious).
* **Packet 5B (16 model-confirmed P2 bugs on silent live PRs):** 11/16 upgraded to P1 across 7/56 (12.5%) silent user PRs.
* **Packet 6 (32 sampled `K = 2` clean-PR comments, 8 per model):** 25/32 valid defects (2 P0, 21 P1, 2 P2), 7/32 nitpicks, 0/32 false positives (vs. 7 Astra and 6 Opus false-positive flags on the same 32 items, κ = 0.34 vs. Astra and 0.11 vs. Opus).

### `[T15]` Haiku Replay of the 160 Historical PRs
We fixed the analysis plan, code, prompts, and cohort by hash on Dec 15, 2026, before the first Haiku review. The plan was not externally registered. Haiku reviewed the same frozen packets as Luna (two low passes and one high pass per PR, counterbalanced order, isolated CLI with `--safe-mode`). Of 480 reviews, 477 were valid. Three low-effort reviews took two turns instead of one and scored zero bugs at full cost. One of the three described a bug that both judges confirmed from other Haiku passes, so this rule slightly penalizes low effort.

GLM-5.3 and Claude Sonnet 5.5 graded the pooled Haiku and Luna comments for each PR, blind to model and effort. A bug counted only when both judges supported it and quoted matching code from the diff. Comments that either judge grouped together counted as one bug. One Metabase PR had no usable GLM-5.3 grade after one retry and was excluded. Costs use uncached list rates of \$0.10/\$0.50 per MTok for both models.
* **Haiku cost-per-bug ratios (10,000 paired PR resamples):** High vs. one low was 1.79× [0.57, 3.77] on OpenFeature and 2.55× [1.76, 3.94] on Metabase. Two low vs. one low was 1.27× [0.61, 1.97] and 2.00× [1.94, 2.06].
* **Single-judge check:** One low-effort pass stayed cheaper per bug than one high-effort pass or two low-effort passes for Haiku on both projects when either judge graded alone.
* **Strict grouping check:** The original Metabase rule drops a PR when the judges group comments differently. It left 36 of 160 PRs unresolved. One low-effort Haiku pass stayed cheapest on Metabase (\$0.0220 per bug vs. \$0.0368 at high effort). On OpenFeature, high effort was cheapest (\$0.0315 vs. \$0.0363), based on 2 bugs vs. 1.
* **Silent PRs:** All three passes were silent on 9 of 160 PRs for Haiku and 111 of 160 for Luna.
