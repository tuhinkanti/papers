# What did six more Haiku reviews add on Martian?

**Tuhin Kanti Sharma** · 27 December 2026 · [Study design and verification](../) · [Comparison PDF](../haiku-ten-pass.pdf) · [Validation Bench experiment](../validation-bench/)

The first four reviews per PR matched **33 of 66** High or Critical references. The next six matched 36 distinct references. Of those, 30 had already appeared. The **six additional matches** came from five PRs and required **655 more comments**.

| Passes | New matches | Cumulative matches | Comments | Review cost | Cost per new match | Comments per new match |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 20 | 20 | 114 | $0.326 | $0.016 | 5.7 |
| 2–4 | 13 | 33 | 329 | $0.275 | $0.021 | 25.3 |
| 5–10 | 6 | 39 | 655 | $0.541 | $0.090 | 109.2 |

The estimated cost per additional match was **4.27 times as high** in passes 5–10 as in passes 2–4. Across 500 reviews, including 37 with no comments, Haiku produced 1,098 comments at an estimated $1.14. Astra matched 39 labels, or 59.1% of the 66. Passes four and ten added none.

[Per-pass data](passes.csv) · [Block totals and sensitivity checks](blocks.csv) · [500 anonymous reviews](reviews.csv)

## What changed from Validation Bench?

I fixed the split at four passes before collecting Martian reviews. Astra graded the ten reviews together in one batch per PR against all 173 reference descriptions, without severity or category. I then counted matches to the 54 High and 12 Critical labels.

The [pinned Martian offline set](https://github.com/withmartian/code-review-benchmark/tree/2fe7cc4fb993801774b1d39ab7066be6105692b7/offline/golden_comments) covers ten PRs each from Cal.com, Discourse, Grafana, Keycloak and Sentry. Only 34 of the 50 PRs have a High or Critical reference. The other 16 still contribute their full cost and comment counts. Their lack of a serious reference does not prove they are bug-free.

## How much do the counts depend on grading and source selection?

- **Higher match threshold.** Raising Astra's threshold from 0.6 to 0.9 in an exploratory check changed the three blocks to **20, 12 and 7** matches. A rejected early match can shift first credit to a later pass. The same grader supplied both sets of scores.
- **Source flags.** I used each benchmark entry's PR URL, including forks. Excluding the five entries with source caveats and their costs gave **18, 10 and 6** matches on 45 PRs. Two of those five, [Sentry fork PR 1](https://github.com/ai-code-review-evaluation/sentry-greptile/pull/1) and [PR 2](https://github.com/ai-code-review-evaluation/sentry-greptile/pull/2), share a head commit and three file changes but have different bases. They count as separate PRs in the primary analysis.

The [earlier Martian analysis](../../codereviewbench/) used reported costs for three Minimal Review Agent configurations. This experiment measures fresh Haiku sessions on the updated benchmark. The reference sets and reviewers differ.
