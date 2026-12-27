# Generalization experiments · What does it cost an AI reviewer to find a bug?

Coverage at this readout: 184/184 new cap cells have a grading disposition. Field coverage appears below.

## Effort across two comment caps

The 23 previously pinned defect PRs receive the original two-comment prompt or a five-comment version. Each cell uses one low or high pass. The original GPT two-comment grades are reused. Hydrogen is the lower-priced Gemini model in the held-out comparison. Each estimate is a within-PR change in reference recall, with equal PR weight and repository-clustered bootstrap intervals.

| Model | K=2 high − low | K=5 high − low | Change in effort effect (K=5 − K=2) |
|---|---:|---:|---:|
| gemini-4-hydrogen | +4.92 pp [+1.65, +8.88], 23 PRs | +10.35 pp [+5.37, +16.16], 23 PRs | +5.43 pp [+1.94, +9.59], 23 PRs |
| gpt-6-luna | +8.73 pp [+3.19, +16.06], 23 PRs | +3.58 pp [-1.22, +7.34], 22 PRs | -5.54 pp [-14.10, +1.37], 22 PRs |
| gpt-6.2-sol | -1.55 pp [-4.89, +1.62], 21 PRs | -1.00 pp [-3.79, +2.11], 23 PRs | +1.25 pp [-3.69, +7.26], 21 PRs |

Intervals cover observed complete pairs. The cap interaction uses PRs with valid grades for all four model cells. Each model contrast in the accompanying JSON uses the intersection of the two models’ complete PRs.

## Metabase field replay

The sample comprises 80 consecutive PR openings, 75 from GitHub user accounts and five from bot accounts. Each PR uses the base and head at intake. OpenFeature used first-review-ready snapshots. The replay compares three Luna passes with counterbalanced order on the same PR. Two blinded judges assess the bounded diff and deduplicated comments. A defect requires agreement, a supporting source quotation, and consistent grouping. Diff-only adjudication and intake-time revision selection limit cross-study comparisons.

| Policy | Fully priced, graded PRs | Known review USD | Jointly supported defects | Joint P0/P1 | USD / supported defect |
|---|---:|---:|---:|---:|---:|
| low1 | 68 | 0.02299 | 3 | 0 | 0.00766 |
| high | 68 | 0.05370 | 4 | 1 | 0.01343 |
| two_low | 68 | 0.04464 | 3 | 0 | 0.01488 |

low1 minus high: -0.015 supported defects per PR (paired PR bootstrap 95% interval -0.074 to +0.029).

two low minus high: -0.015 supported defects per PR (paired PR bootstrap 95% interval -0.074 to +0.029).

Coverage across the 80 enrolled PRs: {'commented_triplets': 40, 'valid_panel_triplets': 68, 'unresolved_panel': 12, 'silent_triplets': 40}.
Review spend excludes judging and human time. Silent complete triplets are included. Incomplete triplets, missing prices or unresolved panel evidence restrict the matched comparison. The JSON retains known costs for all attempts.
