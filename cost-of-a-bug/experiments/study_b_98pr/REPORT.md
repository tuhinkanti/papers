# Paper 1 | Study B repeatability results

Fixed packets and new draws. The gap is original minus follow-up. All intervals use 10,000 joint repository draws. No historical verdict changes.

| Measure in percentage points | Original 23 | Follow-up 75 | Gap |
|---|---:|---:|---:|
| gain | 1.92 [-1.11, 5.09] | 1.43 [-1.09, 4.15] | 0.49 [-3.54, 4.65] |
| L | 7.93 [4.36, 12.13] | 8.08 [5.19, 11.45] | -0.15 [-5.24, 5.18] |
| H | 9.85 [5.36, 15.56] | 9.51 [5.33, 14.53] | 0.34 [-6.60, 7.64] |
| L1 | 8.84 [4.96, 13.15] | 7.48 [4.48, 10.92] | 1.36 [-4.22, 6.95] |
| L2 | 7.02 [3.11, 11.53] | 8.68 [5.42, 12.38] | -1.66 [-7.04, 4.16] |
| H1 | 10.97 [5.78, 18.15] | 8.09 [4.20, 13.08] | 2.88 [-4.80, 11.48] |
| H2 | 8.73 [4.86, 13.11] | 10.93 [6.31, 16.27] | -2.20 [-8.74, 4.25] |
| H1-L1 | 2.13 [-2.31, 6.95] | 0.61 [-1.93, 3.38] | 1.52 [-3.86, 7.42] |
| H1-L2 | 3.95 [0.66, 7.69] | -0.59 [-3.89, 2.70] | 4.54 [-0.10, 9.42] |
| H2-L1 | -0.11 [-3.88, 3.67] | 3.45 [0.20, 6.98] | -3.56 [-8.58, 1.58] |
| H2-L2 | 1.71 [-0.93, 4.49] | 2.24 [-0.79, 5.51] | -0.53 [-4.58, 3.55] |
| L2-L1 | -1.82 [-4.92, 0.95] | 1.20 [-1.16, 3.77] | -3.02 [-7.02, 1.06] |
| H2-H1 | -2.24 [-5.56, 0.00] | 2.84 [0.62, 5.55] | -5.08 [-9.21, -1.65] |
| L_MAD | 3.27 [0.89, 6.53] | 4.60 [2.53, 6.99] | -1.33 [-4.71, 2.46] |
| H_MAD | 2.24 [0.00, 5.56] | 3.68 [1.62, 6.17] | -1.44 [-5.07, 2.53] |
| L_noise_sd | 5.12 [1.96, 7.93] | 8.04 [4.94, 10.85] | -2.93 [-7.27, 1.32] |
| H_noise_sd | 5.29 [0.00, 9.07] | 8.13 [4.32, 11.28] | -2.85 [-9.30, 2.63] |
| L_changed_recall_pct | 26.09 [9.09, 46.67] | 25.33 [16.25, 34.72] | 0.75 [-19.33, 23.53] |
| H_changed_recall_pct | 13.04 [0.00, 29.17] | 14.67 [8.14, 21.43] | -1.62 [-16.04, 15.88] |
| L_changed_hits_pct | 34.78 [15.79, 57.89] | 30.67 [20.78, 41.18] | 4.12 [-19.12, 29.82] |
| H_changed_hits_pct | 21.74 [5.56, 42.11] | 20.00 [11.39, 28.57] | 1.74 [-17.63, 25.71] |

MAD is mean absolute draw difference. Noise SD is the square root of half the mean squared draw difference. Changed recall and changed reference sets are percentages of PRs.

## Original sample

Historical gain +8.73 points. New gain minus historical gain -6.80. Low and high means shifted +6.33 and -0.48 points. Of four dependent pairings, 3 were positive and 0 reached five points.

Complete quadruples 22. Resolved quadruples 23. See RESULTS.json for sensitivity estimates, usage and failures.

## Replication sample

Historical gain +1.97 points. New gain minus historical gain -0.54. Low and high means shifted -0.36 and -0.90 points. Of four dependent pairings, 3 were positive and 0 reached five points.

Complete quadruples 71. Resolved quadruples 75. See RESULTS.json for sensitivity estimates, usage and failures.

## Agreement

Exact positive pair agreement in 54 of 60 sampled reviews. Astra unresolved 0, GLM unresolved in the sample 0.

The same inputs were reused. Sampling and model or grader drift can affect repeatability. These comparisons cannot establish generalization to new PRs.
