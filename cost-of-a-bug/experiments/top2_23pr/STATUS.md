# Fixed two-comment review experiment

207/207 reviewer receipts; 207/207 final strategy records.

Participants: GPT-6.2 Sol, GPT-6 Luna and Claude Sonnet 5.5. GLM-5.3 is the blind reference-matching judge. [Frozen protocol and packet hashes](lock.json).

| Reviewer | Strategy | Operational recall bounds | Mean comments | Mean USD per priced PR | Priced PRs |
|---|---|---:|---:|---:|---:|
| gpt-6.2-sol | one_low | 14.8%–14.8% | 1.70 | 0.02437 | 22 |
| gpt-6.2-sol | one_high | 14.2%–14.2% | 1.70 | 0.03179 | 22 |
| gpt-6.2-sol | two_low | 14.4%–14.4% | 1.70 | 0.05022 | 22 |
| gpt-6-luna | one_low | 1.6%–1.6% | 0.87 | 0.00114 | 23 |
| gpt-6-luna | one_high | 10.3%–10.3% | 1.17 | 0.00174 | 23 |
| gpt-6-luna | two_low | 5.8%–5.8% | 1.09 | 0.00237 | 21 |
| claude-sonnet-5-5 | one_low | 18.9%–21.4% | 2.00 | 0.05208 | 23 |
| claude-sonnet-5-5 | one_high | 20.7%–21.7% | 1.96 | 0.06772 | 23 |
| claude-sonnet-5-5 | two_low | 20.7%–21.8% | 1.83 | 0.12385 | 23 |

GPT costs use the prior study’s standard API-equivalent rate snapshot. Sonnet costs use CLI-reported USD. Two-pass costs include selection. Operational bounds count unusable deliveries as zero and unresolved matches as unknown. Per-PR paired estimates and repository-bootstrap intervals are in [results.json](results.json).
