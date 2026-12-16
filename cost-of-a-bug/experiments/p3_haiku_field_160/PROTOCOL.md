# Haiku on the 160 historical open-source PRs

Written and hashed into `lock.json` before any Haiku review of these PRs. Not externally registered.

**Why.** The paper says a single low-effort pass was the cheapest way to catch bugs on the historical
open-source PRs. Only GPT-6 Luna was tested there. This run repeats the replay with Claude Haiku 5.5.

**Reviews.** 80 OpenFeature + 80 Metabase PRs, the same frozen packets (SHA-256 checked), the same `K = 2`
prompt. Three independent Haiku passes per PR: low1, high, low2. Arm order is counterbalanced over the six
permutations. 480 calls through the isolated CLI (`--safe-mode`, no tools), as in the 75-PR benchmark. Background CLI traffic is switched off, because
the current CLI otherwise makes a small extra Haiku call that is not part of the review.
Timeouts, provider errors and empty replies get one retry, and both attempts are charged. Malformed replies
and replies with more than two comments score zero bugs at full cost.

**Judging.** The two Luna replays used different judging procedures, so published Luna counts cannot be set
beside new Haiku counts. Each PR's Haiku comments and existing Luna comments are pooled, stripped of model and
effort, and judged together by the two original judges (GLM-5.3 and Claude Sonnet 5.5, low effort) with the
Metabase judge prompt. OpenFeature gets the same prompt with the repository name changed. An unusable judge
reply gets one retry. A PR still lacking a usable reply from either judge is unresolved and leaves every arm.

**Counting rule (primary).** A comment is confirmed when both judges mark it supported and both quotations
appear in the packet. Confirmed comments are one bug if either judge groups them. This merges generously, so
it does not inflate counts. The original Metabase rule drops a PR whenever judges group comments differently.
With up to 12 comments per PR that would drop many PRs, so it is reported as a sensitivity check.

**Cost.** Main figure: uncached list price on measured tokens ($0.10 / $0.50 per MTok for both models).
Cache-adjusted or CLI-reported cost is reported alongside. Judge cost is excluded.

**Primary question.** For Haiku, does one low pass have the lowest USD per confirmed bug among one low,
one high and two low (deduplicated), on each stream?

**Wording rule, fixed now.** The paper may say the result holds for both models only if one low pass is
cheapest per confirmed bug for Haiku on both streams. Otherwise the sentence names Luna, and the Haiku
result is reported as it came out.

**Also reported.** Paired bootstrap intervals over PRs (10,000 draws); low2 in place of low1; each judge alone
(Sonnet and Haiku share a vendor); the original strict rule; Haiku against Luna; P0/P1 counts; silent PRs.
