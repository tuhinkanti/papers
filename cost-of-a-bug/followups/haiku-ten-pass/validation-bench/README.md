# What did six more Haiku reviews add on Validation Bench?

**Tuhin Kanti Sharma** · 26 December 2026 · [Study design and verification](../) · [Comparison PDF](../haiku-ten-pass.pdf) · [Martian replication](../martian/)

The first four reviews per PR matched **43 of 227** known P0/P1 labels. The next six matched 45 distinct labels, but 34 had already appeared. The **11 additional matches** came from ten PRs and required **845 more comments**.

| Passes | New matches | Cumulative matches | Comments | Review cost | Cost per new match | Comments per new match |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 21 | 21 | 141 | $4.869 | $0.232 | 6.7 |
| 2–4 | 22 | 43 | 440 | $2.135 | $0.097 | 20.0 |
| 5–10 | 11 | 54 | 845 | $4.047 | $0.368 | 76.8 |

The estimated cost per new match was **3.79 times as high** in passes 5–10 as in passes 2–4. Across 1,680 reviews, including 692 with no comments, Haiku produced 1,426 comments at an estimated $11.05. Astra matched 54 labels, or 23.8% of the 227. Passes six and eight added none.

[Per-pass data](passes.csv) · [Block totals and sensitivity check](blocks.csv) · [1,680 anonymous reviews](reviews.csv)

## What the sample and grader can tell us

[Validation Bench v0.1](https://github.com/greptileai/validation-bench/tree/96e5d54709397244b9b21899fdb4e7fa8e823dd3) includes 168 PRs from 36 repositories, all with at least one serious label. The reference set has 3 P0 and 224 P1 labels. This selected sample cannot estimate yield on ordinary incoming PRs.

The split after pass four was exploratory. It also coincided with the grading boundary. Astra evaluated the first four Haiku reviews alongside another review, then graded previously unseen comments from the remaining passes in a second batch that also included another review. Only Haiku reviews contribute to the results here. The grader received issue descriptions, locations and supporting excerpts. It could miss a match or accept one incorrectly.

For the `strict` check, two additional AI reviewers assessed eligible accepted pairs. Both had to call a match clear. Security pairs outside the audit retained their existing grade. The three blocks then added **18, 20 and 11** matches. This check cannot detect missed pairs. The [Martian replication](../martian/) kept the split fixed and graded all ten passes together.

## Execution details

The earliest calls used a 4,096-token output setting, affecting 21 PRs. After an output-limit failure the run continued with the CLI default. That failure has no price record. One oversized change included two generated snapshots. The second was supplied as an exact delta from the first. Binary change markers do not expose file contents.

About 0.4% of first-pass input and 98.9% of fourth-pass input came from cache. This helps explain why the first pass cost more than the next three combined. Cost per match depends on the timing and caching of calls. The [earlier scoring analysis](../../validation-bench-v0.1/) addresses a separate question about leaderboard credit.
