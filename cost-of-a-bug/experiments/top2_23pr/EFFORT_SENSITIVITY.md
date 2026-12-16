# How much did the return on effort differ across reviewers?

Exploratory analysis after completion of the two-comment study. The frozen schedule, original results and primary contrasts are in [the final report](FINAL_REPORT.md) and [results.json](results.json).

## Direct comparison of effort gains

For each reviewer and PR, subtract low-effort recall from high-effort recall. For each pair of reviewers, keep PRs with an OK high and low judgment for both, subtract their gains on each shared PR, and average equally over PRs. Intervals use the original analysis.intervals function with 10,000 repository-cluster bootstrap draws and seed 40731. Intervals are nominal. The comparisons were chosen after seeing the results.

| Reviewer difference | Shared PRs | Repositories | Difference in recall gain (pp) | 95% interval (pp) |
|---|---:|---:|---:|---:|
| Luna minus Sol | 21 | 14 | +9.97 | [+2.97, +18.22] |
| Luna minus Sonnet | 21 | 14 | +7.80 | [+1.85, +14.44] |
| Sonnet minus Sol | 19 | 12 | +4.54 | [−0.86, +9.68] |

## Where the catches occurred

For each PR with both judgments OK, let k be the smaller number of comments actually emitted at high and low effort. Count positive reference matches in the first k comments of each output using the frozen judge pairs and the original finding order. Count matches below that cutoff separately. A pair of lists of lengths zero and one has zero shared positions. This describes realized output and does not identify a causal effect at forced equal lengths.

| Reviewer | Shared-position hits, low → high | Remaining hits, low → high | PRs with more / equal / fewer hits at high effort | References caught only at low / only at high / both |
|---|---:|---:|---:|---:|
| Sol | 20 → 19 | 1 → 0 | 2 / 15 / 4 | 6 / 4 / 15 |
| Luna | 2 → 9 | 2 → 6 | 11 / 12 / 0 | 3 / 14 / 1 |
| Sonnet | 26 → 28 | 1 → 0 | 4 / 14 / 3 | 10 / 11 / 17 |

Luna's 11 PRs with a positive net gain span nine repositories. Seven of its eleven net additional hits occurred within shared positions. Counts use PR-local reference IDs, so a reference appearing in two independent outputs on the same PR counts as shared. These tables use distinct complete-case sets by reviewer or pair. Unresolved grades remain unresolved. Reference matches say nothing by themselves about defect severity or whether a second low-effort draw could have found the same issue.
