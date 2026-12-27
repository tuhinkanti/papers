# OpenFeature field status · What does it cost an AI reviewer to find a bug?

**Open for enrollment.** Intake through 2026-12-11T06:08:42.886596Z. The intake window ends 2027-01-03T11:30:02.955585Z. The judge coordinator reports “waiting for new receipts”.

29 openings, 25 observed eligible and 25 verified pins. The primary cohort has 24 new, previously unexposed PRs. Baseline drafts are supplemental.

| Cohort | PRs | Complete reviews | Complete and silent | Any comment observed | Incomplete with no comment yet |
|---|---:|---:|---:|---:|---:|
| November replay | 80 | 80 | 71 | 9 | 0 |
| Prospective primary | 24 | 21 | 12 | 11 | 1 |

### Machine panels and known review spend

- common panel: 20/24 primary PRs complete. Missing: claude-sonnet-5-5/high TOOL_CONTRACT_FAILURE (1), gpt-6-luna/low1 UNCERTAIN (2), panel judge_error (1).
    - All policy totals on completed PRs are zero panel-supported bugs and zero P0/P1.
- luna panel: 20/24 primary PRs complete. Missing: gpt-6-luna/low1 UNCERTAIN (2), panel judge_error (2).
    - All policy totals on completed PRs are zero panel-supported bugs and zero P0/P1.

| Cohort and reviewer | Known attempted USD | Known delivered USD | Delivered USD with all input uncached |
|---|---:|---:|---:|
| November Luna | 0.0447856 | 0.0447856 | 0.0447856 |
| Prospective claude-sonnet-5-5 | 0.7843180 | 0.5985255 | 0.6430380 |
| Prospective gpt-6-luna | 0.0171384 | 0.0171384 | 0.0171384 |

Totals pool the three scheduled arms and exclude missing prices. [Cost and coverage details](cost/COST_ACCOUNTING.md) · [Cohort and adjudication summary](../prospective-panel/SUMMARY.md).

### Returned human assessments

Awaiting a field export. The current packet contains 66 distinct comments on 21 PRs. Human outcomes remain pending.

| Benchmark packet | Assignment | Return status |
|---|---|---|
| Packet1 | prior17_RaterA | validated 17 of 17 |
| Packet1 | RaterA_Remaining13 | validated 13 of 13 |
| Packet1 | RaterA | awaiting return |
| Packet1 | RaterB | awaiting return |
| Packet2 | RaterA | awaiting return |
| Packet2 | RaterB | awaiting return |
| Packet1 | A and B | independent assigned returns incomplete or identifiers require reconciliation |
| Packet2 | A and B | independent assigned returns incomplete or identifiers require reconciliation |

Packet 1 A accepts either a complete 30-item export or both matching 17- and 13-item returns. Distinct rater identifiers alone do not establish independence. Keep field, benchmark, and machine judgments separate. Publication requires author review of the final evidence, missing outcomes and limitations.
