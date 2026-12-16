# OpenFeature review cost under two pricing assumptions

Review inventory as of 2026-12-08T03:13:23.042542Z. The latest scoring inventory covers intake through 2026-12-08T02:29:09.428238Z.

On the 12 shared, fully scored prospective PRs, replacing Sonnet's first low pass with high changes list-equivalent spend by **-0.0120873 USD** using the receipt's cache mix. Pricing the same input and output tokens with caching disabled changes spend by **0.029364 USD**.

Both columns use the token counts of the original run. The first applies each reported read and write tariff. The second charges ordinary input rates for every read and write token and retains the output tariff. This estimates price sensitivity for the same work. An isolated deployment can experience a different cache history. All dollar amounts below are estimated provider review costs. Research judging, human time and subscriptions are outside the review numerator.

## Original November Luna replay

All 80 PRs completed all three reviews. Distinct behaviors require agreement from both original machine judges. A retry, human severity label or alternative panel is outside this calculation.

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.0103502 | 0.0103502 | 5 | 0.002070040 | 0.002070040 | 0 |
| high | 0.0238282 | 0.0238282 | 1 | 0.023828200 | 0.023828200 | 0 |
| low2 | 0.0106072 | 0.0106072 | 4 | 0.002651800 | 0.002651800 | 0 |
| low1+low2 | 0.0209574 | 0.0209574 | 8 | 0.002619675 | 0.002619675 | 0 |

## Prospective matched costs and bug counts

**claude-sonnet-5-5, common panel, 12 scored primary PRs**

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.0952592 | 0.074656 | 0 | undefined | undefined | 0 |
| high | 0.0831719 | 0.10402 | 0 | undefined | undefined | 0 |
| low2 | 0.0474096 | 0.06887 | 0 | undefined | undefined | 0 |
| low1+low2 | 0.1426688 | 0.143526 | 0 | undefined | undefined | 0 |

**gpt-6-luna, common panel, 12 scored primary PRs**

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.0016083 | 0.0016083 | 0 | undefined | undefined | 0 |
| high | 0.0041928 | 0.0041928 | 0 | undefined | undefined | 0 |
| low2 | 0.0015893 | 0.0015893 | 0 | undefined | undefined | 0 |
| low1+low2 | 0.0031976 | 0.0031976 | 0 | undefined | undefined | 0 |

**gpt-6-luna, luna panel, 11 scored primary PRs**

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.0017611 | 0.0017611 | 0 | undefined | undefined | 0 |
| high | 0.0034851 | 0.0034851 | 0 | undefined | undefined | 0 |
| low2 | 0.0019421 | 0.0019421 | 0 | undefined | undefined | 0 |
| low1+low2 | 0.0037032 | 0.0037032 | 0 | undefined | undefined | 0 |

Zero confirmed bugs leaves dollars per bug undefined. The two-low row pays for both passes and uses the manifest's deduplicated outcome. Raw counts and P0/P1 unit costs are in the JSON. Panel outcomes can lag receipt arrival.

## Receipt coverage and spend

The next table includes every pinned PR, including baseline drafts. Known cost includes metered failures. Missing prices are excluded from sums. The delivered column excludes all failed attempts. A priced failure still consumed review budget.

| Reviewer | Arm | Planned | Delivered | Known prices | Unpriced or unrun | Known USD | Known uncached USD | Delivered USD | Delivered uncached USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6-luna | low1 | 16 | 14 | 14 | 2 | 0.0027061 | 0.0027061 | 0.0027061 | 0.0027061 |
| gpt-6-luna | high | 16 | 14 | 14 | 2 | 0.0067496 | 0.0067496 | 0.0067496 | 0.0067496 |
| gpt-6-luna | low2 | 16 | 14 | 14 | 2 | 0.0031531 | 0.0031531 | 0.0031531 | 0.0031531 |
| claude-sonnet-5-5 | low1 | 16 | 16 | 16 | 0 | 0.1478816 | 0.147984 | 0.1478816 | 0.147984 |
| claude-sonnet-5-5 | high | 16 | 15 | 15 | 1 | 0.309056 | 0.347708 | 0.1232635 | 0.16433 |
| claude-sonnet-5-5 | low2 | 16 | 16 | 16 | 0 | 0.148571 | 0.141094 | 0.148571 | 0.141094 |

Non-delivering attempts with a known price include the following.

- open-feature/java-sdk#2092, claude-sonnet-5-5 high, TOOL_CONTRACT_FAILURE. With cache 0.1857925 USD, fully uncached 0.183378 USD.

Across 16 prospective pins, 15 belong to the primary frame. 12 primary PRs have all six calls delivered and priced before imposing panel completeness. Those records are distinct from the all-delivered set. Per-PR IDs and totals for every cohort are in the JSON.

## Run order and cache influence

The original November plans rotate the order within each wave. The prospective assignment hashes each PR ID into one of six permutations and assigns both models that order. Observations use the Sonnet invocation start and the Luna dispatch receipt, with launcher start as the fallback. Only complete triples enter the position counts.

| Scope | Full orders | Incomplete orders | Differ from plan | low1 first | high first | low2 first |
|---|---:|---:|---:|---:|---:|---:|
| November Luna | 80 | 0 | 0 | 28 | 26 | 26 |
| All prospective Luna | 14 | 2 | 0 | 6 | 4 | 4 |
| All prospective Sonnet | 16 | 0 | 0 | 8 | 4 | 4 |
| Matched prospective Sonnet | 12 | 0 | 0 | 6 | 4 | 2 |

Sonnet on the same common-panel scored PRs had the following disjoint input categories. Cache writes can cost more than ordinary input and reads can cost less. The earlier arm can pay to populate the cache and a later arm can reuse it. Shared system prompts, expiry and other PRs can also affect these counts, so the comparison cannot identify the causal effect of position.

| Arm | Regular input | Cache reads | 5m writes | 1h writes | Output incl. reasoning |
|---|---:|---:|---:|---:|---:|
| low1 | 24 | 9932 | 0 | 19737 | 1527 |
| high | 24 | 20559 | 0 | 9107 | 4464 |
| low2 | 24 | 20716 | 0 | 8950 | 949 |

## Price sources and planning

The rate cards were frozen on December 4, 2026. The dated study lock identifies the Luna pricing implementation, and the first-wave transport audit identifies the Sonnet implementation. Frozen cell plans must agree with these files. The verifier checks Luna input partitions against native terminal usage and checks Sonnet usage, modelUsage and native USD within one nanodollar.

| Reviewer | Ordinary input | Read | Short write | Long write | Output |
|---|---:|---:|---:|---:|---:|
| gpt-6-luna | 0.1 | 0.01 | 0.125 | 0.25 | 0.5 |
| claude-sonnet-5-5 | 2 | 0.1 | 2.5 | 4 | 10 |

Rates above are USD per million tokens. Luna write TTLs are 30 minutes and 12 hours. Sonnet write TTLs are 5 minutes and 1 hour. Luna's frozen long-input threshold applies its documented multipliers to both accounting bases. Output includes reasoning tokens once.

For a planning illustration, the next rows scale the review-only mean of the six-arm complete primary PRs to 80 PRs with the same mix and three successful calls per model. These scenarios exclude failures, incomplete PRs, retries and judging. Small changes in the PR mix or cache behavior can move the total.

| Model | Calibration PRs | With cache USD for 80 PRs | Fully uncached USD for 80 PRs |
|---|---:|---:|---:|
| gpt-6-luna | 12 | 0.04927 | 0.04927 |
| claude-sonnet-5-5 | 12 | 1.50560 | 1.65031 |

The original enrollment forecast included both judge panels and a separate high-usage scenario. The scenario above cannot serve as an upper bound or predict actual subscription charges. [Original forecast](../../prospective-panel/FORECAST.md)

Reproduce offline from this directory with `python3 account.py` and `python3 -m unittest -v test_account`. The JSON stores cell status, native receipt digests, source hashes, native token categories, timestamps, planned positions, totals and exact roster IDs. [Machine-readable result](accounting.json) · [Frozen November plan](../../november-audit/replay/assignment.json) · [Prospective design lock](../../prospective-panel/design-lock.json) · [Sonnet receipt audit](../../prospective-panel/first-wave-sonnet-transport-audit.json)
