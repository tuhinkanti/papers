# Paper 1 | Study B results

The original +8.73-point high-effort gain did not recur on the same 23 PRs. The 75-PR follow-up's smaller estimate was closer to the repeat result. The two new cohort estimates differed by +0.49 points (95% interval −3.54 to +4.65). These results describe repeated calls on fixed inputs. They leave the earlier studies and their original verdicts unchanged.

| Luna recall | Original 23 | Follow-up 75 |
|---|---:|---:|
| Historical first low | 1.60% | 8.44% |
| Historical high | 10.33% | 10.40% |
| Historical gain | +8.73 pp | +1.97 pp |
| Fresh low draws | 8.84%, 7.02% | 7.48%, 8.68% |
| Fresh high draws | 10.97%, 8.73% | 8.09%, 10.93% |
| Fresh two-draw mean gain | +1.92 pp | +1.43 pp |
| 95% repository bootstrap interval | −1.11 to +5.09 | −1.09 to +4.15 |
| Range of four high-minus-low pairings | −0.11 to +3.95 | −0.59 to +3.45 |
| Gain among PRs with four valid reviews | +1.66 pp (22 PRs) | +0.99 pp (71 PRs) |

## Interpretation

The original low-effort baseline was unusually weak relative to both new draws. Mean low-effort recall rose 6.33 points and high-effort recall fell 0.48 points on those same inputs. The historical gap between cohorts was 6.76 points. With the same first-draw comparison in Study B, the gap was 1.52 points (+2.13 versus +0.61). Averaging two draws at each setting reduced it to 0.49 points. Different PR composition alone cannot account for this change on fixed inputs. The study cannot distinguish draw variability from possible model or grader drift.

The recall score changed across low draws on 6 of 23 and 19 of 75 PRs, versus 3 of 23 and 11 of 75 at high effort. The estimated within-PR noise standard deviations were similar across settings (5.12 versus 5.29 points and 8.04 versus 8.13). High effort changed scores less frequently. Its changes could still be large. For each cohort three of four paired point estimates were positive, none reached five points and one was negative. These comparisons share draws. The original sample's mean-gain interval still includes a five-point benefit.

## Verification and limitations

All 392 final response IDs were distinct. The archived prompts, input packets, effort assignments and no-tool settings matched the 392 successful transport receipts. All review, grade and audit seals verified. The 392 score records include five malformed low-effort responses scored zero, with no unresolved GLM grades. Astra agreed on exact positive matches on 54 of 60 samples. Eleven low-effort reviews needed a second attempt. Token usage from those initial attempts was unavailable, so known spend is incomplete. Do not infer exact cost-effectiveness from the recorded amounts.

The locked summary gives each PR equal weight and uses 10,000 joint repository bootstrap draws. These intervals describe repository sampling conditional on the observed reviews. Two draws per effort cannot establish the long-run frequency of any effect. Study B is descriptive and supplies no independent new PRs.
