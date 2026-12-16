# Does raising effort add more than a fresh low-effort pass?

This exploratory analysis reuses reviews from the prospective two-comment study. Both candidate second passes started fresh on the same packet. For a given PR, credit a second pass only for positive reference IDs the first low pass missed. The two lists together can contain up to four comments. The original two-comment selector plays no role in this comparison.

## Additional known defects

The middle columns count distinct new PR/reference matches over the complete triplets for each reviewer. The contrast averages paired recall differences in percentage points, with each PR weighted equally. Brackets are nominal 95% repository-cluster bootstrap intervals (10,000 draws).

| Reviewer | PRs / repos | High adds | Fresh low adds | High minus fresh low, pp | PRs favoring high / tied / favoring low |
|---|---:|---:|---:|---:|---:|
| gpt-6.2-sol | 21 / 14 | 4 | 3 | +1.01 [-0.30, +3.03] | 2 / 18 / 1 |
| gpt-6-luna | 21 / 15 | 14 | 8 | +4.05 [-4.06, +13.43] | 9 / 9 / 3 |
| claude-sonnet-5-5 | 20 / 14 | 10 | 5 | +2.71 [+0.09, +5.70] | 5 / 14 / 1 |

## Where the overlap occurs

Each column counts positive PR/reference matches in exactly that subset of the three passes. A high-only hit means neither of these two observed low draws found it. Future low draws could still find it.

| Reviewer | First low only | Fresh low only | High only | Both lows only | First low + high only | Fresh low + high only | All three |
|---|---:|---:|---:|---:|---:|---:|---:|
| gpt-6.2-sol | 3 | 1 | 2 | 3 | 2 | 2 | 13 |
| gpt-6-luna | 3 | 5 | 11 | 0 | 1 | 3 | 0 |
| claude-sonnet-5-5 | 6 | 2 | 7 | 3 | 2 | 3 | 15 |

## Sensitivity to which low pass came first

The raw contrast compares high with the fresh low pass as standalone reviews. The swapped contrast starts with low pass two and compares the new matches from high and low pass one. The symmetric contrast averages the original and swapped differences within each PR. The last column uses all 23 scheduled PRs, treating undelivered lists as empty and allowing unresolved comments to match any positive reference within the one-to-one grading rule. This last range measures missing grades only.

| Reviewer | Raw high minus fresh low (pp, 95% CI) | Swapped (pp, 95% CI) | Symmetric (pp, 95% CI) | All-PR bounds on original contrast (pp) |
|---|---:|---:|---:|---:|
| gpt-6.2-sol | +0.56 [-0.55, +1.71] | -1.15 [-4.22, +2.16] | -0.07 [-2.03, +2.43] | [+1.65, +1.65] |
| gpt-6-luna | +4.85 [-3.32, +14.26] | +7.75 [+1.81, +15.95] | +5.90 [-0.60, +14.40] | [+3.70, +3.70] |
| claude-sonnet-5-5 | +2.40 [-0.95, +5.19] | -0.97 [-6.28, +3.05] | +0.87 [-2.57, +4.12] | [+1.16, +4.06] |

## Review cost and finding volume

Costs refer to the additional review alone, on the same priced complete-triplet PRs for high and fresh low. GPT costs use the original study’s API-equivalent prices. Sonnet uses CLI-reported USD. The initial low call is common to both options. Research grading and selector costs are excluded. The outputs column shows known positive matches / emitted comments among all complete triplets for each pass.

| Reviewer | Priced PRs | Fresh low USD/PR | High USD/PR | First low hits/comments | Fresh low hits/comments | High hits/comments |
|---|---:|---:|---:|---:|---:|---:|
| gpt-6.2-sol | 21 | 0.02440 | 0.03223 | 21/37 | 19/35 | 19/37 |
| gpt-6-luna | 21 | 0.00117 | 0.00177 | 4/18 | 8/20 | 15/25 |
| claude-sonnet-5-5 | 20 | 0.05328 | 0.07083 | 26/40 | 23/39 | 27/39 |

How much extra review spend bought one additional positive reference after the common first pass? These ratios divide total second-pass cost by the number of added matches on the same paired, priced PRs. A few changed matches can move a ratio substantially.

| Reviewer | Fresh low new hits | Fresh low USD/new hit | High new hits | High USD/new hit |
|---|---:|---:|---:|---:|
| gpt-6.2-sol | 3 | 0.1708 | 4 | 0.1692 |
| gpt-6-luna | 8 | 0.0031 | 14 | 0.0027 |
| claude-sonnet-5-5 | 5 | 0.2131 | 10 | 0.1417 |

## Coverage

Each entry counts successfully scored / undelivered / unresolved reviews among the 23 scheduled PRs. Failed deliveries contribute no findings to the all-PR sensitivity.

| Reviewer | First low | Fresh low | High |
|---|---:|---:|---:|
| gpt-6.2-sol | 22 / 1 / 0 | 23 / 0 / 0 | 22 / 1 / 0 |
| gpt-6-luna | 23 / 0 / 0 | 21 / 2 / 0 | 23 / 0 / 0 |
| claude-sonnet-5-5 | 21 / 0 / 2 | 21 / 1 / 1 | 22 / 0 / 1 |

The reference pool is incomplete. A reference match establishes neither human-confirmed severity nor overall precision. Model-specific coverage and the small number of repository clusters limit generalization. All contrasts are exploratory; intervals have no multiple-testing adjustment. The JSON includes per-PR reference sets, grade statuses and excluded rows.

[Per-PR data and intervals](analysis.json) · [Original capped-strategy results](../results.json)
