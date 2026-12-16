# Paper 1 | Study B — fixed-packet repeatability

Authorized in the user's December 12, 2026 Study B request. Freeze this protocol, code, schedule and input digests separately before any new call. Existing historical results and the fresh-PR proposal are unchanged. No candidate selection, pooling of historical outcomes or tuning on the new responses. Historical estimates are known. This is a descriptive repeated-measures study.

## Design

Use the 23 eligible original and all 75 replication PRs exactly once per draw, without replacing unavailable inputs. Copy the exact packet bytes into this study and verify them against the respective archived SHA-256 values. Copy the original system prompt, check both studies' prompt and reference hashes and retain all reference labels. Keep source packet, prompt, route, decoding settings and graders unchanged. If a check fails, pause. Record changes in DEVIATIONS.md.

Use seed 20261211, prefix P1M-v1/B and SHA-256 ranks. Within each cohort cycle in hash order through LLHH, LHLH, LHHL, HLLH, HLHL, HHLL. Independently rank each cohort for each setting, placing draw 1 first on the first floor(n/2) PRs and draw 2 first on the rest. Interleave cohorts by hashed PR order per round. Four fresh isolated tool-free gpt-6-luna calls per PR with explicit low or high effort and an 8192-token output allowance. Use the previous signed-in route serially. The two-comment cap applies separately to each review.

The 392 slots are fixed. Allow one logical retry on transport failure, timeout or empty completion under the previous transport's internal handling of zero-charge failures. Pause on quota, authentication, route, contract, or persistent infrastructure trouble. Preserve all receipts and resume unfinished work only. Refusals, invalid JSON under the historical parser, excessive comments and exhausted isolated delivery failures score zero with costs retained. Distinguish valid empty lists from failed replies. Report missing token receipts.

## Grading

Finish all reviews first. Send only the original grading prompt, PR identifier, references and findings to GLM-5.3 at low effort in opaque hash order, using the previous parser and one-to-one index checks. Allow a second delivery attempt after a failed transport. Unresolved grades score zero. Empty or invalid responses need no grader call. Independently regrade the first 60 valid nonempty reviews by separate seeded hash with GPT-6.2 Astra, or all if fewer, reporting exact positive pair agreement and unresolved counts. No adjudication changes GLM scores. Seal all review and grading records before the single analysis. No interim outcome comparisons.

## Analysis

Recall is 100 times distinct matched label-1 references divided by the PR's label-1 count. Give every PR equal weight within each cohort. The main summary is mean(H1,H2) minus mean(L1,L2) per PR, averaged within cohort. Compare the 23-PR estimate minus the 75-PR estimate. Report four high-minus-low pairings, H2 minus H1 and L2 minus L1, mean absolute within-setting differences, fraction of PRs changing recall, positive reference set disagreement and the square root of half the mean squared draw difference as a within-PR noise estimate. Show the paired gain with unresolved grades excluded and on complete valid quadruples. Do not combine comment lists.

Describe recurrence by signed distance to the historical gain, historical first-low and high means, range of four pairings, number positive and number at least +5 points. The pairings share draws and are not four independent replications. Resample the sorted union of 43 repositories jointly with replacement 10,000 times using Python Random(20261211), retaining all PRs and draws together. Report percentile intervals at ordered positions 250 and 9750 for both cohorts and their differences. These reflect repository composition conditional on the draws. Report each draw's utilization and delivery status, estimated review spend and cost per match at historical uncached rates of USD 0.10/0.50 per million input/output tokens. No significance verdict or independent replication claim. Model or grader drift may affect comparisons.
