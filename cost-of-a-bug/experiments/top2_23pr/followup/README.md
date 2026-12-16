# Raw second-pass comparison and human audit

Read [the findings](ANALYSIS.md) for the comparison of a fresh low-effort pass with high effort. Each earns credit for a positive reference missed by the same first low-effort pass. The second reviews never saw the first review. Distinct PR/reference IDs are counted before selection. The union of two review lists can contain four comments. The original [two-comment report](../FINAL_REPORT.md) evaluates the lists that reach the developer after selection.

## Findings

On complete triplets, a high pass added 4, 14 and 10 positive references beyond the scheduled first low pass for Sol, Luna and Sonnet, respectively. A fresh low added 3, 8 and 5. Luna found 11 references at high effort that both observed low passes missed. Across the 17 Luna high/first-low disagreements selected for audit, the fresh low recovered 3 of the 14 high-only matches and zero of the 3 first-low-only matches. All 17 had a usable fresh-low grade. The grade linkage is kept in the organizer directory.

Luna's estimated incremental advantage over a fresh low was +4.05 percentage points, with a nominal 95% repository-bootstrap interval of −4.06 to +13.43. Averaging over which low pass was the starting point gave intervals spanning zero for every model. Sonnet's original-anchor advantage was nominally positive and sensitive to this choice. These data support checking the actual high-exclusive catches and their severity. They leave the choice between higher effort and repeating low effort uncertain.

GLM returned usable grades for 65 of the 69 second-pass assignments, including empty delivered reviews. Three had no usable reviewer list and one judgment violated the matching rule. Among 11 requests identical to a prior judge input, 10 had usable grades both times and nine of those produced the same pair set. Reported list cost for the 59 newly dispatched nonempty grading requests totaled $0.172.

## Audit trail

- [Grading plan](grading_plan.json) binds each assignment to the saved reviewer receipt, anonymous prompt and original results hash. The follow-up uses GLM-5.3 at low effort with the original reference-matching instructions. All 23 PRs and all three scheduled models are included.
- [Grade verification](grade_verification.json) records receipt checks and the consistency of repeated judgments on identical requests. The repeated-request subset consists of cases where the selected list exactly matched a raw second review. Agreement concerns the judge's repeatability on that subset.
- [Per-PR analysis](analysis.json) includes exact positive-reference overlap, costs, missingness and repository-bootstrap intervals.
- [Organizer instructions](audit/README.md) describe the independent validity, priority and reference-match exercise. The audit closed with Rater A’s 17 judgments. The [single-rater results](audit/RELEASE_SUMMARY.md) link those judgments to both observed low passes.

## Offline reproduction

With the sibling experiments and core TraceCR package in their working layout, run these commands from this directory after grading:

```sh
python3 verify_grades.py
python3 analyze.py
python3 audit/link_low2.py
```

## Original context-versus-thinking hypothesis

The protocol asked whether providing repository context with minimal reasoning beats high-effort review of a diff at matched or lower cost on defects that require file or repository context. All three passes in this follow-up use the same packet. This analysis measures the return on additional reasoning versus another independent sample. The original matched-cost context question remains open.
