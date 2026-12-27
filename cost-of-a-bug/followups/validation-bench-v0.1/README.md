# How Validation Bench scores review comments

In my paper [*What does it cost an AI reviewer to find a bug?*](https://arxiv.org/abs/2612.25690), I compared two ways to grade the same code reviews. One method credited Luna with **8 distinct bugs**. The other credited it with **3**.

Luna reviewed 80 OpenFeature pull requests twice at low effort. The first evaluation covered Luna's comments alone. The second included another reviewer's comments alongside Luna's. [Tables 8 and 9](https://arxiv.org/html/2612.25690v1#S6) show both results.

[Validation Bench](https://validationbench.com/#scoring) gives reviewers credit for bugs missing from the answer key if two AI judges confirm them. I wanted to know how often that extra credit changes which of two leaderboard entries scores higher.

It changed the result for **about 1 in 10 pairs** of entries in the [public v0.1 results](https://validationbench.com/#results). [See an example with three effort settings](#what-counts-as-one-comparison).

## How the score works

- **Precision** is the percentage of review comments that earn credit for identifying a bug (P0, P1, or P2).
- **Recall** is the percentage of known critical (P0) and severe (P1) bugs the reviewer finds.
- **F1** combines precision and recall into one score using their harmonic mean. A low value for either measure pulls the score down.

Validation Bench uses this [formula](https://github.com/greptileai/validation-bench/blob/96e5d54709397244b9b21899fdb4e7fa8e823dd3/judge/src/validation_bench_judge/metrics.py#L22-L39) for F1.

```text
F1 = 2 × precision × recall / (precision + recall)
```

For example, Codex Astra 6.3 at `high` effort earned credit for 88.85% of its comments and found 64.90% of the known serious bugs. Its F1 score was **75.01%**.

## Which comments count?

The results CSV reports two precision scores. Both divide the number of credited comments by the total number of comments.

- **Strict precision** counts only comments that match a bug in the answer key.
- **Judged precision** also counts unmatched comments if both judges agree that the bug is real, relates to the code change, and meets the severity threshold (P0 to P2).

For example, suppose a reviewer posts 10 comments. Six match the answer key, and both judges accept 2 more. Strict precision is **6 out of 10 (60%)**. Judged precision is **8 out of 10 (80%)**.

Validation Bench uses judged precision for its published F1 score. I recalculated F1 with strict precision and kept each configuration's recall fixed. I used the published scores without rerunning any reviewers or judges.

## What counts as one comparison?

Each row on the leaderboard represents a reviewer at a particular setting. Pick two rows and ask which has the higher F1 score under each rule. That's one comparison.

Here are three rows for Codex Astra 6.3. The settings control how much effort the model spends on each review.

| Effort | F1 with the answer key alone | F1 with the answer key and judges |
|---|---:|---:|
| `medium` | 57.60% | 61.39% |
| `high` | **66.88%** | 75.01% |
| `xhigh` | 64.74% | **76.96%** |

These three rows give us three pairs.

1. `medium` vs. `high` — **`high`** won under both rules.
2. `medium` vs. `xhigh` — **`xhigh`** won under both rules.
3. `high` vs. `xhigh` — **`high`** won with the answer key alone. **`xhigh`** won when I included the comments both judges accepted.

**Only the third pair changed order.** Both settings gained points, but `xhigh` gained more.

## How do 33 entries give 528 comparisons?

I repeated the same check for all 33 entries. The first entry pairs with 32 others. The second pairs with 31 more because I already compared it with the first. Counting each pair once gives **32 + 31 + … + 1 = 528 pairs**.

- In **474 pairs (89.8%)**, the same entry had the higher F1 score under both rules.
- In **54 pairs (10.2%)**, one entry scored higher with the answer key alone and the other scored higher when the judges' decisions counted.

The 10.2% describes comparisons between entries. To check whether the judges made the right decisions, we'd need to examine individual comments and the code they refer to.

## Did the number of attempts explain the result?

The result stayed close to 1 in 10 when I limited the comparison to entries with the same number of reviews.

1. I kept the 30 entries with three reviews of each of the 168 pull requests. The order changed in **48 of 435 pairs (11.0%)**.
2. I then removed 9 entries where at least one comment lacked a judge's verdict. Among the remaining 21 entries, the order changed in **21 of 210 pairs (10.0%)**.

<details>
<summary>Why did xhigh gain more than high?</summary>

Validation Bench graded 504 reviews for each setting. Neither setting had unjudged comments.

| Codex Astra 6.3 | `high` | `xhigh` |
|---|---:|---:|
| Recall | 64.90% | 69.60% |
| Strict precision | 68.99% | 60.52% |
| Judged precision | 88.85% | 86.06% |

`xhigh` found a larger share of known serious bugs. `high` had better precision under both rules. Including the extra comments both judges accepted narrowed the gap in precision from 8.47 to 2.79 percentage points. That was enough for `xhigh` to score higher on F1.

</details>

## Reproduce the results

Run these commands from this directory with Python 3.9 or later. You can run the analysis offline without API keys or extra packages.

```sh
python3 verify.py --pairs reproduced.csv
python3 -m unittest -v test_verify
```

Compare `reproduced.csv` with [reversals.csv](reversals.csv). Both files should list the same 54 pairs.

To check a newer v0.1 export, select **Download CSV** on the [results page](https://validationbench.com/#results) with all reviewers selected. Run `python3 verify.py validation-bench-v0.1.csv`. The results may change as the leaderboard changes.

<details>
<summary>How the calculation handles rounding</summary>

The leaderboard rounds percentages to two decimal places. The script allows each value to vary by 0.005 percentage points in either direction. If rounding could change which configuration scored higher under either rule, the script would flag that pair as uncertain. It found no uncertain pairs.

</details>

## Data source

I saved [10 columns for all 33 configurations](leaderboard-2026-12-27.csv) from Greptile's [public results file](https://validationbench.com/validation-bench/results.mjs?v=7) for [Validation Bench v0.1.0](https://github.com/greptileai/validation-bench/blob/96e5d54709397244b9b21899fdb4e7fa8e823dd3/CITATION.cff) on December 27, 2026 (UTC). The column names match the [CSV export](https://validationbench.com/validation-bench/leaderboard.mjs?v=88). The analysis uses only these public scores and counts.

<details>
<summary>SHA-256 checksum of the original results file</summary>

```text
abe9b382471bd530fc70dfc8fe42c0045e0176c9ea62d5f187999284b7926005
```

</details>
