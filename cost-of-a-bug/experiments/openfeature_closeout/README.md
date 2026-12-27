# OpenFeature field study

[*What does it cost an AI reviewer to find a bug?*](https://arxiv.org/abs/2612.25690) · [Section 6](https://arxiv.org/html/2612.25690v1#S6)

The study uses the registered November replay and the original 30-day OpenFeature window. Enrollment ends January 3, 2027 at 03:30 Pacific. The registered review and judging cutoffs are January 4 and January 7 at 03:30 Pacific. The independent multi-repository 300-PR design is a possible follow-up; it is outside this release. This folder has the field supplement and a reproducible December 7 checkpoint.

## Human rating

Open the self-contained [field form](human/Rater-A.html) in a browser. Download just that HTML file to move it to another computer. It contains the review comments and frozen code evidence. The organizer key stays with the study. Judge each comment against the displayed revision. If it describes a concrete failure, identify the affected behavior and priority. Link repetitions to the same behavior within the PR; one comment may describe more than one defect. Use the uncertainty option when the evidence falls short. Save a draft or export the completed ratings. Preserve the exported JSON inside the study environment.

The December 7 packet covers **49 comments on 15 PRs**. November supplied 23 on nine PRs. The live primary cohort supplied 19 on five PRs; a separate baseline draft supplied seven on one PR. No ratings have been inferred from the machine panels. The packet includes partial cases so genuine comments can be judged even if another review on the same PR failed. Ordinary zero-comment PRs contribute costs to completed policy comparisons.

Save the returned field export as `human/returned/ratings.json` to include it in the [field status](FIELD_STATUS.md). Preserve earlier exports privately if you replace a draft. You can also run `python3 human/score.py RATINGS.json` to validate an export and print its results. See the [field rating tools](human/) for the exact output contract. Versions preserve the prior packet and its organizer key. Import the previous export into a later form to continue across new comments.

Two other blinded audits cover the benchmark experiments in the paper. The local Wave-1 organizer has the earlier 17 Packet 1 judgments from Rater A. Its frozen remaining form has 13 items. Packet 1 has 30 items for Rater B, and Packet 2 has 24 items per rater. Return status is recorded separately from the field packet. Completing the sampled ratings establishes labels for the items assessed. Total recall over all P0/P1 defects requires a severity-rated inventory of the underlying defects.

## Field evidence

- [Published preprint](https://arxiv.org/abs/2612.25690) and [December 7 field-section text](FIELD_SECTION.md).
- [Descriptive author-account and comment counts](field_readout.json), [historical human and machine audit context](../november-audit/llm-judging/SUMMARY.md), and [registered live outcome](../prospective-panel/SUMMARY.md).
- [Dual-cost analysis](cost/COST_ACCOUNTING.md) and [December 7 manuscript checkpoint](checkpoint-20261207/). The first reports both known attempted spend and delivered-only spend. Cost per bug uses the same eligible graded roster for its numerator and denominator.
- [Receipt recovery audit](../recovery-20261207/README.md). Direct-confirmation failures, ordinal or grouping disagreements, incomplete PRs and unpriced calls are visible. Existing observations can support supplemental human judgments or bounds. They cannot establish the result of a call that never delivered.
- [Wave-1 rater forms](../../../../../Code%20Review%20Improvements/human_packets/FOR_RATERS/index.html).

## Refresh and release

At the December 7 checkpoint the known prospective spend was $1.07 across 16 pinned PRs, including review failures with a price and research judging. At that pace 80 pins would cost about $5.35. Some receipts are missing and one pin is a supplemental draft. The mix of future PRs and comments can change the bill. The original [80-PR planning forecast](../prospective-panel/FORECAST.md) gives $15.34 at its assumed usage and $132.01 in its high-use scenario. All three projections use estimated API-equivalent dollars.

`python3 refresh.py` rebuilds field composition, cache accounting and the blinded form from local saved receipts. `python3 refresh.py --watch` checks for changes every ten minutes, then collects late field and Wave-1 returns after the registered grading window. Once both sets of returns validate and the upstream coordinators close, it hands the results back for author review. It uses the foreground process on this Mac, keeps one writer, and sends zero provider requests. Check [refresh status](refresh-status.json) for the last successful update or outstanding error. If the Mac restarts, relaunch the original monitors and the refresher. The December 7 manuscript checkpoint is static; subsequent data go into the live reports and new packet versions.

At close, reconcile openings and gaps in the five-repository ledger, record which PRs reached each denominator, validate actual human exports, and report valid findings/PR, distinct bugs per policy and P0/P1 separately. Keep November, prospective new openings, and supplemental drafts identifiable. Show both price valuations, missingness, and the related-.NET-patch sensitivity. Record human effort separately if measured. Use signed-off Wave-1 results for their respective benchmark claims. A submission-ready manuscript must carry the final observed numbers and identify any outstanding validation. The existing draft separately describes a capped clean-PR experiment and its current status should be checked before finalizing those claims. No experiment measured latent production defect prevalence or identified an optimal routing policy.
