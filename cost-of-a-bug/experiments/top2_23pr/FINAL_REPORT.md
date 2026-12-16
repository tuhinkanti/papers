# TraceCR fixed two-comment study

On 23 previously unused pull requests from 16 repositories, each reviewer could emit at most two comments. The cohort contains 217 positive AACR reference comments. GLM-5.3 matched the final comments to references. The three strategies were a single low-effort review, a single high-effort review, and two independent low-effort passes with a same-model low-effort selector when needed. One low uses the first scheduled low pass.

**Higher effort increased Luna’s recall under the two-comment cap.** On the same 23 PRs, Luna went from 4 positive reference matches at low effort to 15 at high. Its mean review grew from 0.87 to 1.17 comments within the cap, and its estimated cost rose from $0.00114 to $0.00174 per PR. Sol and Sonnet had smaller estimated recall differences with intervals spanning zero. Each of the three comparisons of two low passes against one high pass also had an interval spanning zero.

The earlier held-out analysis shortened existing reviews after generation. Here the reviewers received the cap in their prompt and could emit zero, one or two findings. Differences between studies may reflect changes in cohort and judging as well as the instruction. The capped study shows what extra effort bought under this deployment constraint; it does not isolate ranking quality at exactly equal list lengths.

## Does high effort improve the final list?

Differences are percentage points of known-reference recall, with each PR equally weighted. The nominal 95% intervals resample repositories. Each contrast uses PRs with usable judgments for both strategies.

| Reviewer | Difference | Paired PRs | Mean difference | 95% interval |
|---|---|---:|---:|---:|
| gpt-6.2-sol | One high minus one low | 21 | -1.55 | [-4.89, +1.62] |
| gpt-6.2-sol | Two low + selection minus one low | 22 | -0.45 | [-2.16, +1.39] |
| gpt-6.2-sol | Two low + selection minus one high | 21 | +1.07 | [-1.53, +4.12] |
| gpt-6-luna | One high minus one low | 23 | +8.73 | [+3.19, +16.06] |
| gpt-6-luna | Two low + selection minus one low | 21 | +4.62 | [+1.32, +9.45] |
| gpt-6-luna | Two low + selection minus one high | 21 | -4.93 | [-14.08, +3.10] |
| claude-sonnet-5-5 | One high minus one low | 21 | +1.16 | [-3.03, +5.19] |
| claude-sonnet-5-5 | Two low + selection minus one low | 20 | +1.19 | [-2.24, +5.11] |
| claude-sonnet-5-5 | Two low + selection minus one high | 21 | +0.77 | [-1.84, +3.94] |

## Coverage and review cost

Operational recall below covers all 23 PRs. An unusable final list yields zero returned hits. Unresolved grades range from zero hits to one positive reference per emitted finding. These bounds reflect missing judgments. Costs average the PRs with sufficient receipts in that row. GPT uses the frozen API-equivalent rates, Sonnet uses CLI-reported USD, two-pass cost includes selection, and research grading costs are excluded.

| Reviewer | Strategy | Operational recall | Known matches | Mean comments | Mean USD | Priced PRs |
|---|---|---:|---:|---:|---:|---:|
| gpt-6.2-sol | One low | 14.8%–14.8% | 23 | 1.70 | 0.02437 | 22 |
| gpt-6.2-sol | One high | 14.2%–14.2% | 21 | 1.70 | 0.03179 | 22 |
| gpt-6.2-sol | Two low + selection | 14.4%–14.4% | 22 | 1.70 | 0.05022 | 22 |
| gpt-6-luna | One low | 1.6%–1.6% | 4 | 0.87 | 0.00114 | 23 |
| gpt-6-luna | One high | 10.3%–10.3% | 15 | 1.17 | 0.00174 | 23 |
| gpt-6-luna | Two low + selection | 5.8%–5.8% | 9 | 1.09 | 0.00237 | 21 |
| claude-sonnet-5-5 | One low | 18.9%–21.4% | 27 | 2.00 | 0.05208 | 23 |
| claude-sonnet-5-5 | One high | 20.7%–21.7% | 29 | 1.96 | 0.06772 | 23 |
| claude-sonnet-5-5 | Two low + selection | 20.7%–21.8% | 28 | 1.83 | 0.12385 | 23 |

## Receipt audit

All 207 reviewer assignments and 207 final strategy records are accounted for. Grade statuses: {'OK': 197, 'NO_DELIVERY': 6, 'UNRESOLVED': 4}. Four historical Sonnet grades failed the one-to-one reference matching requirement and remain unresolved. The n8n PR 20210 continuation reused its delivered first low pass, archived its quota failure unchanged, and ran the remaining calls for Sonnet only. The archived provider error reported $0 and 1.745 seconds; the standard runtime rollup excludes this failed attempt.

The 6-item blinded sample in blinded_disagreements.json is available for independent review. The measured outcome is known-reference coverage. A subsequent [single-rater audit](followup/audit/RELEASE_SUMMARY.md) assessed priority and reference correspondence for all 17 Luna first-low/high disagreements. Overall P0/P1 recall remains open. Gemini Neon and Hydrogen contributed to the earlier held-out comparison. Neither was scheduled for this follow-up.

[Frozen schedule](lock.json) · [Per-PR measures and uncertainty intervals](results.json) · [Run log](run.log)
