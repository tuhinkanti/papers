# OpenFeature review cost under two pricing assumptions

Review inventory as of 2026-12-11T06:11:07.769533Z. The latest scoring inventory covers intake through 2026-12-11T06:08:42.886596Z.

On the 20 shared, fully scored prospective PRs, replacing Sonnet's first low pass with high changes list-equivalent spend by **0.0009227 USD** using the receipt's cache mix. Pricing the same input and output tokens with caching disabled changes spend by **0.038632 USD**.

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

**claude-sonnet-5-5, common panel, 20 scored primary PRs**

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.1485262 | 0.129792 | 0 | undefined | undefined | 0 |
| high | 0.1494489 | 0.168424 | 0 | undefined | undefined | 0 |
| low2 | 0.0919612 | 0.124976 | 0 | undefined | undefined | 0 |
| low1+low2 | 0.2404874 | 0.254768 | 0 | undefined | undefined | 0 |

**gpt-6-luna, common panel, 20 scored primary PRs**

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.0026415 | 0.0026415 | 0 | undefined | undefined | 0 |
| high | 0.0063475 | 0.0063475 | 0 | undefined | undefined | 0 |
| low2 | 0.0027455 | 0.0027455 | 0 | undefined | undefined | 0 |
| low1+low2 | 0.005387 | 0.005387 | 0 | undefined | undefined | 0 |

**gpt-6-luna, luna panel, 20 scored primary PRs**

| Policy | With cache USD | Fully uncached USD | Panel-supported bugs | With cache USD/bug | Fully uncached USD/bug | P0/P1 |
|---|---:|---:|---:|---:|---:|---:|
| low1 | 0.0028433 | 0.0028433 | 0 | undefined | undefined | 0 |
| high | 0.0057268 | 0.0057268 | 0 | undefined | undefined | 0 |
| low2 | 0.0031478 | 0.0031478 | 0 | undefined | undefined | 0 |
| low1+low2 | 0.0059911 | 0.0059911 | 0 | undefined | undefined | 0 |

Zero confirmed bugs leaves dollars per bug undefined. The two-low row pays for both passes and uses the manifest's deduplicated outcome. Raw counts and P0/P1 unit costs are in the JSON. Panel outcomes can lag receipt arrival.

## Receipt coverage and spend

The next table includes every pinned PR, including baseline drafts. Known cost includes metered failures. Missing prices are excluded from sums. The delivered column excludes all failed attempts. A priced failure still consumed review budget.

| Reviewer | Arm | Planned | Delivered | Known prices | Unpriced or unrun | Known USD | Known uncached USD | Delivered USD | Delivered uncached USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-6-luna | low1 | 25 | 23 | 23 | 2 | 0.0037883 | 0.0037883 | 0.0037883 | 0.0037883 |
| gpt-6-luna | high | 25 | 23 | 23 | 2 | 0.0089913 | 0.0089913 | 0.0089913 | 0.0089913 |
| gpt-6-luna | low2 | 25 | 23 | 23 | 2 | 0.0043588 | 0.0043588 | 0.0043588 | 0.0043588 |
| claude-sonnet-5-5 | low1 | 25 | 25 | 25 | 0 | 0.2052995 | 0.208128 | 0.2052995 | 0.208128 |
| claude-sonnet-5-5 | high | 25 | 24 | 24 | 1 | 0.3784159 | 0.416056 | 0.1926234 | 0.232678 |
| claude-sonnet-5-5 | low2 | 25 | 25 | 25 | 0 | 0.2006026 | 0.202232 | 0.2006026 | 0.202232 |

Non-delivering attempts with a known price include the following.

- open-feature/java-sdk#2092, claude-sonnet-5-5 high, TOOL_CONTRACT_FAILURE. With cache 0.1857925 USD, fully uncached 0.183378 USD.

The frozen runner also left the following native meter readings unresolved. The sensitivity values below are excluded from all preceding totals.

| PR and arm | Native source | Output tokens | Cache-adjusted USD | Fully uncached USD |
|---|---|---:|---:|---:|
| open-feature/js-sdk#1523 claude-sonnet-5-5 high | top_level_usage | 1071 | 0.0128792 | 0.024458 |
| open-feature/js-sdk#1523 claude-sonnet-5-5 high | model_usage | 1116 | 0.0133292 | 0.024908 |

Across 25 prospective pins, 24 belong to the primary frame. 21 primary PRs have all six calls delivered and priced before imposing panel completeness. Those records are distinct from the all-delivered set. Per-PR IDs and totals for every cohort are in the JSON.

## Run order and cache influence

The original November plans rotate the order within each wave. The prospective assignment hashes each PR ID into one of six permutations and assigns both models that order. Observations use the Sonnet invocation start and the Luna dispatch receipt, with launcher start as the fallback. Only complete triples enter the position counts.

| Scope | Full orders | Incomplete orders | Differ from plan | low1 first | high first | low2 first |
|---|---:|---:|---:|---:|---:|---:|
| November Luna | 80 | 0 | 0 | 28 | 26 | 26 |
| All prospective Luna | 23 | 2 | 0 | 11 | 5 | 7 |
| All prospective Sonnet | 25 | 0 | 0 | 13 | 5 | 7 |
| Matched prospective Sonnet | 21 | 0 | 0 | 11 | 5 | 5 |

Sonnet on the same common-panel scored PRs had the following disjoint input categories. Cache writes can cost more than ordinary input and reads can cost less. The earlier arm can pay to populate the cache and a later arm can reuse it. Shared system prompts, expiry and other PRs can also affect these counts, so the comparison cannot identify the causal effect of position.

| Arm | Regular input | Cache reads | 5m writes | 1h writes | Output incl. reasoning |
|---|---:|---:|---:|---:|---:|
| low1 | 40 | 20402 | 0 | 28749 | 3141 |
| high | 40 | 30069 | 0 | 19078 | 7005 |
| low2 | 40 | 33672 | 0 | 15481 | 2659 |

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
| gpt-6-luna | 21 | 0.04541 | 0.04541 |
| claude-sonnet-5-5 | 21 | 1.54152 | 1.66543 |

The original enrollment forecast included both judge panels and a separate high-usage scenario. The scenario above cannot serve as an upper bound or predict actual subscription charges. [Original forecast](../../prospective-panel/FORECAST.md)

Reproduce offline from this directory with `python3 account.py` and `python3 -m unittest -v test_account`. The JSON stores cell status, native receipt digests, source hashes, native token categories, timestamps, planned positions, totals and exact roster IDs. [Machine-readable result](accounting.json) · [Frozen November plan](../../november-audit/replay/assignment.json) · [Prospective design lock](../../prospective-panel/design-lock.json) · [Sonnet receipt audit](../../prospective-panel/first-wave-sonnet-transport-audit.json)
