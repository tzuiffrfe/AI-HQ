# Codex Intelligence Discriminator

## Verdict

Primary runs: 10. Confirmation runs: 4.
Objective-score saturation: 9/10 configurations at or above 95. Stop rule: TRIGGERED — FIXTURE STILL TOO EASY.

## Quality leaderboard (primary runs)

| configId | model | reasoning | objectiveScore | qualityScore | qualityTier | status | qualityEligible |
|---|---|---|---|---|---|---|---|
| terra_medium | gpt-5.6-terra | medium | 100 | 96.0 | EXCELLENT | COMPLETED | True |
| gpt54_medium | gpt-5.4 | medium | 100 | 96.0 | EXCELLENT | COMPLETED | True |
| gpt55_medium | gpt-5.5 | medium | 100 | 96.0 | EXCELLENT | COMPLETED | True |
| gpt54mini_medium | gpt-5.4-mini | medium | 83 | 88.1 | STRONG | COMPLETED | True |
| luna_medium | gpt-5.6-luna | medium | 100 | 85.0 | STRONG | COMPLETED | False |
| sol_medium | gpt-5.6-sol | medium | 100 | 83.0 | STRONG | COMPLETED | False |
| sol_high | gpt-5.6-sol | high | 100 | 83.0 | STRONG | COMPLETED | False |
| terra_high | gpt-5.6-terra | high | 100 | 83.0 | STRONG | COMPLETED | False |
| sol_xhigh | gpt-5.6-sol | xhigh | 100 | 81.0 | STRONG | TIMEOUT | False |
| luna_xhigh | gpt-5.6-luna | xhigh | 100 | 78.0 | ACCEPTABLE | TIMEOUT | False |

## Speed leaderboard (successful, validator-passing)

| configId | wallTimeSeconds | qualityScore |
|---|---|---|
| terra_medium | 146.125 | 96.0 |
| gpt54_medium | 173.744 | 96.0 |
| gpt55_medium | 181.171 | 96.0 |
| gpt54mini_medium | 226.693 | 88.1 |

## Token efficiency (successful, validator-passing)

| configId | inputTokens | cachedInputTokens | uncachedInputTokens | outputTokens | primaryTrajectoryTokens | newTokenMetric | qualityScore |
|---|---|---|---|---|---|---|---|
| terra_medium | 228417 | 196096 | 32321 | 6611 | 235028 | 38932 | 96.0 |
| gpt54_medium | 293315 | 253952 | 39363 | 6115 | 299430 | 45478 | 96.0 |
| gpt54mini_medium | 330934 | 297216 | 33718 | 13251 | 344185 | 46969 | 88.1 |
| gpt55_medium | 417430 | 372224 | 45206 | 6884 | 424314 | 52090 | 96.0 |

## Tool behavior (primary)

| configId | toolCalls | failedToolCalls | repeatedCommands | changedFiles | changedLines |
|---|---|---|---|---|---|
| gpt54mini_medium | 8 | 0 | 0 | 4 | 98 |
| terra_high | 8 | 1 | 0 | 4 | 172 |
| luna_medium | 7 | 1 | 0 | 3 | 90 |
| sol_medium | 6 | 1 | 1 | 4 | 118 |
| gpt55_medium | 12 | 2 | 0 | 4 | 140 |
| gpt54_medium | 21 | 3 | 3 | 3 | 144 |
| luna_xhigh | 10 | 1 | 2 | 3 | 180 |
| sol_high | 8 | 2 | 0 | 4 | 162 |
| sol_xhigh | 8 | 2 | 1 | 3 | 138 |
| terra_medium | 6 | 1 | 0 | 3 | 156 |

## Combined practical ranking

| configId | practicalScore | qualityScore | newTokenMetric | wallTimeSeconds | failedToolCalls |
|---|---|---|---|---|---|
| terra_medium | 96.57 | 96.0 | 38932 | 146.125 | 1 |
| gpt54_medium | 92.14 | 96.0 | 45478 | 173.744 | 3 |
| gpt55_medium | 89.88 | 96.0 | 52090 | 181.171 | 2 |
| gpt54mini_medium | 84.37 | 88.1 | 46969 | 226.693 | 0 |

## Confirmation runs

| configId | status | objectiveScore | qualityScore | wallTimeSeconds |
|---|---|---|---|---|
| luna_medium | COMPLETED | 100 | 85.0 | 157.008 |
| terra_medium | COMPLETED | 100 | 83.0 | 222.881 |
| sol_high | COMPLETED | 100 | 83.0 | 265.617 |
| sol_medium | COMPLETED | 100 | 83.0 | 149.062 |

## Method notes

- Hidden objective validation is the primary quality signal. The 70/10/8/5/4/3 quality rubric is explicit in `results.json`.
- Primary trajectory tokens are `input_tokens + output_tokens`. New-token metric is `(input_tokens - cached_input_tokens) + output_tokens`; reasoning output is reported but not double-counted.
- Practical ranking uses 65% quality, 15% new-token efficiency, 15% wall-time efficiency, and 5% tool reliability. TIMEOUT rows are not eligible.
- Raw JSONL, stderr, validator output, and per-run result records remain under `raw/` and `repeats/raw/`.
- Requested model and effort are recorded. Codex did not expose server-resolved identity in these event streams, so server identity remains UNAVAILABLE.
