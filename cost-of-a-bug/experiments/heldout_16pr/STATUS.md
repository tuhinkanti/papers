# TraceCR held-out context and effort study

Updated 2026-12-01 08:43 PST

768 of 768 scheduled reviews have terminal records.

| Model | Scheduled | Delivered | Other terminal outcomes |
|---|---:|---:|---|
| gpt-6.2-sol | 192 | 190 | UNCERTAIN (2) |
| gpt-6-luna | 192 | 191 | UNCERTAIN (1) |
| gemini-4-neon | 192 | 187 | PROVIDER_ERROR (5) |
| gemini-4-hydrogen | 192 | 191 | SCHEMA_FAILURE (1) |

Judging: 759 ok.

Sol and Luna use the validated tool-free transport. Neon and Hydrogen use headless Antigravity; the runner excludes reviews whose event streams show extra steps or turns.

[Frozen schedule and packet fingerprints](lock.json) · [Participant log](participant.log) · [Judge log](judge.log)

## Held-out results

Interaction is (high − low) on relevant context minus (high − low) on control context. Values below are percentage points, with repository-cluster bootstrap intervals.

| Model | Interaction | Nominal 95% interval | PRs with complete judgments |
|---|---:|---:|---:|
| gpt-6.2-sol | -2.34 | [-5.39, 0.94] | 16 |
| gpt-6-luna | 0.69 | [-3.93, 5.28] | 16 |
| gemini-4-neon | 4.75 | [0.04, 10.89] | 16 |
| gemini-4-hydrogen | -1.18 | [-4.57, 2.01] | 16 |

[Full estimates, missing-judgment bounds, length checks and per-reference comparisons](results.json)

### Paired high-effort reasoning tokens (secondary endpoint)

Prespecified secondary contrast (`relevant − control` reported reasoning tokens per PR at high effort, averaged across paired replicates within PR prior to 10,000-draw repository-cluster bootstrap, read directly from `paired_high_effort_reasoning_tokens` in [results.json](results.json)).

| Model | `relevant − control` | Nominal 95% interval | Adjusted 98.75% interval | Leave-one-repo-out range | Paired PRs (repos) |
|---|---:|---:|---:|---:|---:|
| gpt-6.2-sol | −117 | [−320, +108] | [−372, +165] | [−181, −40] | 16 (15) |
| gpt-6-luna | −4 | [−143, +146] | [−179, +197] | [−63, +26] | 16 (15) |
| gemini-4-neon | +2,392 | [+1,280, +3,586] | [+1,032, +3,936] | [+1,959, +2,584] | 15 (14) |
| gemini-4-hydrogen | +656 | [−179, +1,468] | [−408, +1,688] | [+456, +895] | 16 (15) |

Neon had 14 of 15 paired PRs positive (`mpv#pr16090` had provider errors on both control replicates). Decomposing against `diff` with the same bootstrap (`relevant − diff` / `control − diff`, nominal 95% intervals): Neon `+1,137 [−383, +2,562]` (16 PRs) and `−1,219 [−2,260, −287]` (15 PRs); Hydrogen `+161 [−821, +1,012]` and `−570 [−1,752, +547]`; Sol `+82 [−83, +287]` and `+205 [+73, +317]`; Luna `−53 [−149, +45]` and `−49 [−189, +113]`.

## Finding volume, pool precision and review burden

Post-hoc audit of 759 scored deliveries. Arrows show low to high effort. Raw precision is the fraction of emitted findings matched to positive AACR references by the single judge. Trap hits count matches to expert-rejected references. Each replicate contributes its own findings.

| Model | Context | Findings/review | Raw pool precision | Trap hits | Mean wall time (s) |
|---|---|---:|---:|---:|---:|
| gemini-4-hydrogen | diff | 0.91 → 2.06 | 86.2% → 64.1% | 2 → 9 | 10 → 42 |
| gemini-4-hydrogen | relevant | 0.81 → 1.94 | 73.1% → 64.5% | 2 → 11 | 10 → 42 |
| gemini-4-hydrogen | control | 0.69 → 1.88 | 77.3% → 70.0% | 3 → 9 | 10 → 39 |
| gemini-4-neon | diff | 1.66 → 3.19 | 66.0% → 58.6% | 8 → 13 | 27 → 134 |
| gemini-4-neon | relevant | 1.78 → 3.47 | 64.9% → 64.4% | 8 → 12 | 28 → 149 |
| gemini-4-neon | control | 1.59 → 2.93 | 66.7% → 62.5% | 9 → 11 | 27 → 126 |
| gpt-6-luna | diff | 1.06 → 1.12 | 64.7% → 52.8% | 5 → 5 | 66 → 130 |
| gpt-6-luna | relevant | 1.19 → 1.06 | 51.4% → 55.9% | 5 → 5 | 100 → 118 |
| gpt-6-luna | control | 1.06 → 1.03 | 70.6% → 63.6% | 3 → 2 | 67 → 86 |
| gpt-6.2-sol | diff | 2.25 → 3.19 | 50.0% → 43.4% | 12 → 16 | 63 → 116 |
| gpt-6.2-sol | relevant | 2.44 → 3.31 | 47.4% → 45.3% | 12 → 17 | 61 → 122 |
| gpt-6.2-sol | control | 2.29 → 3.28 | 50.7% → 49.5% | 11 → 15 | 75 → 132 |

### Equal-volume sensitivity and context balance

For each delivered PR/replicate pair, retain a uniformly random subset of each review equal in size to the shorter list. The expected positive matches are retained count × positive matches / emitted findings, with zero assigned when the shorter list is empty. The table shows the exact expectation, averaged first within PR and then across PRs. This exploratory calculation conditions on output volume. A prospectively capped reviewer could choose different findings.

| Model | Relevant-context recall gain (pp) | At equal volume (pp) | High-effort triples passing input check / available | PRs passing in both reps |
|---|---:|---:|---:|---:|
| gemini-4-hydrogen | +5.55 | -1.14 | 6/31 | 1 |
| gemini-4-neon | +11.53 | -0.88 | 1/29 | 0 |
| gpt-6-luna | +1.62 | +1.18 | 10/32 | 5 |
| gpt-6.2-sol | +3.69 | +0.08 | 10/31 | 5 |

The 2% check uses the relevant-minus-diff token increment as denominator. Neon had 29 complete triples, including seven with a nonpositive increment. One of the 22 positive-denominator comparisons passed. Its signed discrepancy range describes the estimated increment, not the total prompt.

High effort increased known-defect coverage and comment volume for Sol, Neon and Hydrogen. The pilot and held-out experiments used different context sizes and comparators. Relevance, length and truncation effects remain unresolved. All four primary interaction intervals include zero after adjustment for multiple comparisons.

A single uncalibrated Claude judge scored the held-out findings. This defect-only cohort provides neither independent validity judgments for unmatched findings nor a clean-PR false-alarm estimate. These limits preclude a net-utility conclusion.

[All arm counts, trap shares and follow-up contrasts](crosscheck.json) · [Reproduce the cross-check](crosscheck.py)
