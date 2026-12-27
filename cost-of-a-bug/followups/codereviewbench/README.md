# What does it cost an AI reviewer to find a bug?

**Tuhin Kanti Sharma** · An independent follow-up using Martian’s CodeReviewBench

[Original paper](https://arxiv.org/abs/2612.25690) · [Original code and data](https://github.com/tuhinkanti/papers/tree/main/cost-of-a-bug) · [One-page analysis](./cost-of-a-bug-codereviewbench.pdf) · [Results by judge](./table3-costs.csv)

In [my study of 75 pull requests](https://arxiv.org/html/2612.25690v1#S4.SS1), I asked five models to post at most two comments per review. Higher reasoning effort raised the cost per matched bug by 19% to 157% compared with one low-effort pass. Only GPT-6.2 Sol showed a statistically significant gain in mean recall per pull request.

Here I apply the same cost-per-match calculation to a different question. **If two reviewers match the same number of issues, which one costs less per High or Critical match?**

## Three configurations, 48 matches each

[Zhang et al., Table 3](https://arxiv.org/html/2611.26942v1#S5) reports three configurations of the Minimal Review Agent on the same 50 pull requests. All three matched 48 of 137 references. I counted how many of those matches the benchmark labeled High or Critical.

| Configuration | Reported cost (USD) | USD per match | High or Critical matches | USD per High or Critical match |
| --- | ---: | ---: | ---: | ---: |
| mra-openai | 87 | 1.81 | 25 of 50 | 3.48 |
| mra-mix | 491 | 10.23 | 23 of 50 | 21.35 |
| mra-claude | 408 | 8.50 | 14 of 50 | 29.14 |

The lowest cost per match in both columns belongs to `mra-openai`. The other two change places. **`mra-mix` cost 20% more overall than `mra-claude`, yet 27% less per High or Critical match.** It matched 23 of those references versus 14.

I treated the reported costs as totals for the 50-PR runs. Dividing each cost by the number of High or Critical matches gives the last column. The relative reduction is `1 - (491 / 23) / (408 / 14)`, using unrounded values.

## Does the comparison hold across judges?

[Martian updated its references](https://github.com/withmartian/code-review-benchmark/pull/49) and [added three new evaluations](https://github.com/withmartian/code-review-benchmark/pull/86). Holding the reported costs fixed, the cost per High or Critical match for `mra-mix` was 18% lower with Opus 5.5, 24% lower with Sonnet 5.5 and 20% lower with GPT-6.2 Sol than for `mra-claude`. Those evaluations use 173 references, including 66 High or Critical ones. They rescore the same reviews.

These figures describe benchmark matches. A severity label does not establish real-world harm. Changing model stacks also changes more than reasoning effort. No new model runs were used in this analysis.

## What would a two-comment limit change?

The original evaluation counted more than two deduplicated finding groups in **130 of 150 reviews** across three configurations on the same 50 PRs. This tells us how often review volume exceeded two groups. It cannot tell us which issues a reviewer would choose if given a limit in advance.

A follow-up could hold one model stack and the inputs fixed. Compare low and high effort on each PR with and without a two-comment limit set before review. Measure High or Critical recall, finding volume and total review cost per match, including spend on silent and failed reviews.

## Reproduce the analysis

Use Python 3.11 or later from this directory. No API key or third-party package is needed. The first command reads [the saved counts](./results.json) and prints the 12 rows in [the cost table](./table3-costs.csv). The second runs the eight tests for the counting logic.

```sh
python3 table3_cost.py
(cd contribution/offline && python3 -m unittest discover -s tests -p 'test_finding_summary.py' -v)
```

To check the counts from source, set `BENCH` to a checkout of [Code Review Bench at 2fe7cc4f](https://github.com/withmartian/code-review-benchmark/tree/2fe7cc4fb993801774b1d39ab7066be6105692b7). Each command below reads the saved `evaluations.json` and `dedup_groups.json` for one judge. Compare the output with the matching entry in `results.json`.

```sh
for judge in anthropic_claude-opus-4-5-20251101 anthropic_claude-opus-5-5 anthropic_claude-sonnet-5-5 openai_gpt-6.2-sol
do
  python3 contribution/offline/code_review_benchmark/finding_summary.py \
    "$BENCH/offline/results/$judge" mra-openai mra-mix mra-claude
done
```

The report uses all references in each evaluation, including categories outside the Core profile. It checks PRs, reference text and severity labels across configurations. A finding can match more than one reference. A review with zero candidates still counts as a review.

## Sources

- [Sharma, *What does it cost an AI reviewer to find a bug?*](https://arxiv.org/abs/2612.25690)
- [Zhang et al., *CodeReviewBench*, Tables 3 and 17](https://arxiv.org/abs/2611.26942)
- [Zverianskii et al., *Code Review Bench*, public data and evaluation pipeline](https://github.com/withmartian/code-review-benchmark/tree/2fe7cc4fb993801774b1d39ab7066be6105692b7/offline/results)
