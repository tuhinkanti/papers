# What does another code review buy?

**Tuhin Kanti Sharma** · 28 December 2026 · [Original paper](https://arxiv.org/abs/2612.25690) · [One-page comparison](haiku-ten-pass.pdf)

After four reviews of the same pull request, what does a fifth through tenth review add? I ran Claude Haiku 5.5 ten times per pull request on two benchmarks. I counted every comment a downstream fixer would have to read. Each known serious issue earned credit only on its first match.

**The last six passes added new matches on both benchmarks.** Compared with passes 2–4, the estimated review cost per additional match rose **3.79× on Validation Bench** and **4.27× on Martian**.

| Experiment | First pass | New in passes 2–4 | New in passes 5–10 | Comments per new match, 2–4 → 5–10 | Review USD per new match, 2–4 → 5–10 |
|---|---:|---:|---:|---:|---:|
| [Validation Bench v0.1](validation-bench/) · 168 PRs | 21 | 22 | 11 | 20.0 → 76.8 | $0.097 → $0.368 |
| [Martian Code Review Bench](martian/) · 50 PRs | 20 | 13 | 6 | 25.3 → 109.2 | $0.021 → $0.090 |

Validation Bench supplies P0/P1 labels. Martian supplies High/Critical labels. These definitions and the grading batches differ, so I compare review blocks **within each benchmark**. I chose the four-pass split after seeing Validation Bench and kept it fixed before running Martian.

The original paper studied a two-comment limit. These follow-ups remove that limit. They measure the extra cost of matching another reference, including the cost of repeats and reviews with no comments. They do not measure repair success or tell a team when to stop reviewing.

## How the experiments worked

1. Each low-effort Haiku session received the same frozen PR title, description and diff. It had no repository tools, reference labels or prior reviews. The [review and grading prompts](prompts.md) cover functional regressions.
2. GPT-6.3 Astra at low effort compared comments to known issues on the same PR. It saw neither pass numbers nor reviewer identities. A match score of at least 0.6 counted. The grader saw each distinct file, line and comment tuple once, using the first 800 characters of the text. Each repeated occurrence still counts toward comment volume.
3. For each block I added up the cost and comments for **all** PRs, then divided each total by the number of labels first matched in that block. When no label was added the ratios are undefined. A label may group several symptoms, and a comment can match more than one label.
4. Review dollars are Claude CLI list-price estimates with prompt caching and available retry receipts. They exclude grading, fixes and requests with no price record. They are estimates of model usage, not subscription invoices.

The later group receives no extra credit for a match the earlier group already made. That accounting rule contributes to diminishing returns. It doesn't mean Haiku's ability declines from one pass to the next.

## Check the numbers offline

Run these commands from this folder with Python 3.10 or newer. They require only the standard library and make no model or network calls.

```sh
python3 verify.py
python3 -m unittest -v
```

[verify.py](verify.py) recalculates each per-pass and block summary and compares it with the published CSVs. Use `--write` to regenerate the summaries. It also holds the first pass fixed and tries all 84 ways of choosing three of the other nine passes as the early group. The same pass numbers apply to every PR. In both datasets the early group produced more new matches per comment in all 84 groupings. These are rearrangements of the same reviews. Costs stay in actual execution order because caching affects prices.

Each `reviews.csv` contains one row per completed session. The numbers in `hits` and `strict_hits` are space-separated reference IDs local to that PR. A blank field means no match. The stricter checks differ by study and are explained on the individual pages. `labels` is the number of eligible labels for the PR. `source_flag` identifies Martian entries with source caveats. Each `pr` is an anonymous number within one dataset. The rows let readers verify the arithmetic without redistributing PR contents, review text or answer keys. They cannot independently verify the grader's decisions.

These independent experiments use the reference sets from [Validation Bench](https://github.com/greptileai/validation-bench/tree/96e5d54709397244b9b21899fdb4e7fa8e823dd3) and [Martian](https://github.com/withmartian/code-review-benchmark/tree/2fe7cc4fb993801774b1d39ab7066be6105692b7/offline). Neither experiment is an official leaderboard run. [Code and data license](../../LICENSE)
