# Yield of a second independent review

The 768 attempts form 384 planned same-PR, same-context, same-effort pairs. Each pass started fresh. Positive matches refer to the 149 AACR positive reference IDs across the 16 PRs. Individual PRs receive equal weight. Repeated hits in different experimental arms count separately.

The observed new-hit count credits references caught by replicate two and missed by replicate one. For the main gain estimate, either replicate can serve as the first pass. Gain is union recall minus average single-pass recall, equal to half the count of references found by exactly one pass divided by the number of positive references on that PR. The operational sensitivity credits failed participant deliveries with zero returned matches.

| Model | Context | Effort | Complete PR pairs | Single recall | Union recall | Gain (pp) | Actual new hits on pass 2 | PRs with new hits | Operational gain (pp) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| gemini-4-hydrogen | diff | low | 16 | 8.4% | 11.3% | +2.94 | 4 | 4 | +2.94 |
| gemini-4-hydrogen | diff | high | 15 | 13.5% | 16.8% | +3.26 | 5 | 4 | +3.51 |
| gemini-4-hydrogen | relevant | low | 16 | 6.7% | 8.1% | +1.45 | 1 | 1 | +1.45 |
| gemini-4-hydrogen | relevant | high | 16 | 12.2% | 15.2% | +2.94 | 3 | 2 | +2.94 |
| gemini-4-hydrogen | control | low | 16 | 5.8% | 7.0% | +1.20 | 3 | 3 | +1.20 |
| gemini-4-hydrogen | control | high | 16 | 12.5% | 15.5% | +2.98 | 4 | 3 | +2.98 |
| gemini-4-neon | diff | low | 16 | 11.9% | 12.8% | +0.85 | 3 | 3 | +0.85 |
| gemini-4-neon | diff | high | 15 | 19.5% | 20.6% | +1.17 | 0 | 0 | +1.61 |
| gemini-4-neon | relevant | low | 16 | 12.2% | 13.9% | +1.71 | 4 | 4 | +1.71 |
| gemini-4-neon | relevant | high | 14 | 25.9% | 28.6% | +2.65 | 3 | 3 | +2.84 |
| gemini-4-neon | control | low | 16 | 11.2% | 11.9% | +0.73 | 1 | 1 | +0.73 |
| gemini-4-neon | control | high | 15 | 18.6% | 19.0% | +0.33 | 1 | 1 | +0.31 |
| gpt-6-luna | diff | low | 16 | 7.6% | 10.6% | +3.00 | 5 | 3 | +3.00 |
| gpt-6-luna | diff | high | 16 | 6.9% | 9.7% | +2.78 | 5 | 5 | +2.78 |
| gpt-6-luna | relevant | low | 15 | 6.0% | 10.0% | +3.96 | 9 | 8 | +3.71 |
| gpt-6-luna | relevant | high | 16 | 7.2% | 9.9% | +2.63 | 3 | 3 | +2.63 |
| gpt-6-luna | control | low | 16 | 6.9% | 8.8% | +1.87 | 2 | 2 | +1.87 |
| gpt-6-luna | control | high | 16 | 7.9% | 9.4% | +1.59 | 3 | 2 | +1.59 |
| gpt-6.2-sol | diff | low | 16 | 11.5% | 13.6% | +2.10 | 3 | 3 | +2.10 |
| gpt-6.2-sol | diff | high | 15 | 14.1% | 16.0% | +1.89 | 4 | 3 | +3.02 |
| gpt-6.2-sol | relevant | low | 16 | 12.4% | 16.0% | +3.57 | 6 | 5 | +3.57 |
| gpt-6.2-sol | relevant | high | 16 | 16.1% | 18.3% | +2.20 | 5 | 3 | +2.20 |
| gpt-6.2-sol | control | low | 15 | 12.8% | 14.7% | +1.90 | 1 | 1 | +1.78 |
| gpt-6.2-sol | control | high | 16 | 18.0% | 20.2% | +2.14 | 4 | 4 | +2.14 |

## Two low-effort passes versus one high-effort pass

Each comparison uses PRs with all four reviews scored. One high-effort pass is the average of the two high-effort replicates. Intervals are exploratory 95% percentile intervals from 10,000 whole-repository bootstrap draws. These comparisons have no multiplicity adjustment. The study did not match the strategies on cost, latency or comment count.

| Model and context | PRs | Two low minus one high (pp) | 95% interval | High minus low second-pass gain (pp) | 95% interval |
|---|---:|---:|---:|---:|---:|
| gemini-4-hydrogen / diff | 15 | -1.45 | [-6.70, +3.36] | +0.13 | [-2.39, +2.98] |
| gemini-4-hydrogen / relevant | 16 | -4.10 | [-9.92, +0.47] | +1.49 | [+0.00, +3.71] |
| gemini-4-hydrogen / control | 16 | -5.54 | [-11.26, +0.30] | +1.78 | [-1.37, +4.97] |
| gemini-4-neon / diff | 15 | -6.37 | [-12.61, -1.79] | +0.26 | [-1.24, +2.34] |
| gemini-4-neon / relevant | 14 | -10.63 | [-18.82, -3.83] | +0.70 | [-2.39, +4.13] |
| gemini-4-neon / control | 15 | -6.46 | [-12.94, -1.26] | -0.44 | [-2.14, +0.83] |
| gpt-6-luna / diff | 16 | +3.64 | [-1.32, +8.12] | -0.22 | [-2.37, +2.25] |
| gpt-6-luna / relevant | 15 | +2.23 | [-3.83, +9.10] | -1.16 | [-4.94, +2.77] |
| gpt-6-luna / control | 16 | +0.94 | [-5.03, +5.84] | -0.28 | [-1.82, +1.56] |
| gpt-6.2-sol / diff | 15 | -2.19 | [-6.90, +2.00] | +0.32 | [-1.78, +2.72] |
| gpt-6.2-sol / relevant | 16 | -0.12 | [-3.90, +3.31] | -1.37 | [-3.68, +0.92] |
| gpt-6.2-sol / control | 15 | -3.98 | [-7.69, -0.99] | -0.17 | [-2.31, +2.13] |

[Per-PR reference IDs and estimates](second_pass.json) · [Analysis code](second_pass.py)
