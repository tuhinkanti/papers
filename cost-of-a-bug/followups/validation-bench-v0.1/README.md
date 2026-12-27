# How the precision rule affects F1 on Validation Bench v0.1

Changing which comments count toward precision reverses the F1 order of **54 of 528 pairs** of reviewer configurations. Each configuration keeps its published recall. No reviewer or judge ran again.

This is a follow-up to [What does it cost an AI reviewer to find a bug?](https://arxiv.org/abs/2612.25690). The [original study](https://arxiv.org/html/2612.25690v1#S6) compared grading procedures on the same reviews. This analysis uses only public Validation Bench results released after the paper.

## Example

Both Astra 6.3 settings have 504 graded attempts and zero unjudged comments. With the published scoring rule, xhigh leads by 1.95 percentage points. When only matches to the answer key earn precision credit, high leads by about 2.14 points.

| Codex Astra 6.3 | P0/P1 recall | Judged precision | Strict precision | Published F1 | F1 with strict precision |
|---|---:|---:|---:|---:|---:|
| High | 64.90% | 88.85% | 68.99% | 75.01% | 66.88% |
| Xhigh | 69.60% | 86.06% | 60.52% | 76.96% | 64.74% |

## How often does the order change?

| Configurations included | Rows | Pairs with reversed F1 order | All pairs |
|---|---:|---:|---:|
| All public leaderboard rows | 33 | 54 | 528 |
| Three attempts per pull request and 504 graded attempts | 30 | 48 | 435 |
| Same group with zero unjudged comments | 21 | 21 | 210 |

Each pair appears once. The groups overlap. Because a configuration appears in multiple pairs, the counts describe this table and do not estimate a probability for future reviewers.

[Strict precision](https://github.com/greptileai/validation-bench/blob/96e5d54709397244b9b21899fdb4e7fa8e823dd3/judge/src/validation_bench_judge/metrics.py#L22-L39) counts comments that match a listed bug of any severity. [Judged precision](https://validationbench.com/#scoring) also counts unmatched comments that both judges accept. This matters because the answer key can omit real bugs.

The comparison shows how the choice of metric affects F1. It cannot establish which comments are correct, how many distinct bugs the judges added, or which reviewer is better. The order by recall stays unchanged.

## Reproduce

Run these commands in this directory with Python 3.9 or later. They use the standard library and work offline.

```sh
python3 verify.py --pairs reproduced.csv
python3 -m unittest -v test_verify
```

The script compares published F1 with `2 × recall × strict precision / (recall + strict precision)`. It allows every printed percentage to vary by 0.005 percentage points in either direction. Since F1 increases with each input, the lower and upper endpoints bound the recalculated score. A pair counts only when the two orderings are opposite and neither ordering can change within those bounds. All 528 pairs have a clear order under both rules at the published precision. This check covers rounding only.

The tests also compute both rankings directly from recall and the two precision columns and check that the same pairs reverse. [reversals.csv](reversals.csv) lists the 54 pairs. Its F1 values are rounded for display after the comparison.

## Public data

The data comes from Greptile's [public results](https://validationbench.com/#results) for [Validation Bench v0.1.0](https://github.com/greptileai/validation-bench/blob/96e5d54709397244b9b21899fdb4e7fa8e823dd3/CITATION.cff), retrieved December 27, 2026 UTC.

[leaderboard-2026-12-27.csv](leaderboard-2026-12-27.csv) contains ten columns from all 33 configurations in the [public results file](https://validationbench.com/validation-bench/results.mjs?v=7). The field names follow the [website's CSV export](https://validationbench.com/validation-bench/leaderboard.mjs?v=88). The rows are sorted by recall. The snapshot omits fields unrelated to scoring. It contains no review text or answer key.

The SHA-256 of the source results file was `abe9b382471bd530fc70dfc8fe42c0045e0176c9ea62d5f187999284b7926005`. The website can change. To check an unfiltered v0.1 export from **Download CSV**, run `python3 verify.py validation-bench-v0.1.csv`.
