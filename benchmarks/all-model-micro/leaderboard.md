# Codex All-Model Micro Benchmark

Single trial per selected configuration. Hidden validation passed for all completed contestants.

## Intelligence / quality

| Rank | Configuration | Score | Objective | Wall | Tokens | Passed |
|---:|---|---:|---:|---:|---:|---|
| 1 | `sol_medium` | 100/100 | 50/50 | 50.6s | 132,036 | YES |
| 2 | `sol_high` | 100/100 | 50/50 | 71.5s | 153,665 | YES |
| 3 | `terra_medium` | 100/100 | 50/50 | 70.7s | 172,619 | YES |
| 4 | `terra_high` | 100/100 | 50/50 | 79.1s | 183,621 | YES |
| 5 | `gpt54_medium` | 100/100 | 50/50 | 96.6s | 194,565 | YES |
| 6 | `sol_xhigh` | 100/100 | 50/50 | 108.0s | 196,892 | YES |
| 7 | `gpt55_medium` | 100/100 | 50/50 | 91.5s | 213,418 | YES |
| 8 | `luna_medium` | 100/100 | 50/50 | 61.5s | 240,058 | YES |
| 9 | `luna_xhigh` | 100/100 | 50/50 | 98.2s | 275,707 | YES |
| 10 | `gpt54mini_medium` | 100/100 | 50/50 | 93.5s | 307,832 | YES |

## Speed

| Rank | Configuration | Wall time | First useful | Passed |
|---:|---|---:|---:|---|
| 1 | `sol_medium` | 50.6s | 1247.8ms | YES |
| 2 | `luna_medium` | 61.5s | 1053.8ms | YES |
| 3 | `terra_medium` | 70.7s | 1904.8ms | YES |
| 4 | `sol_high` | 71.5s | 2349.2ms | YES |
| 5 | `terra_high` | 79.1s | 1113.7ms | YES |
| 6 | `gpt55_medium` | 91.5s | 1051.2ms | YES |
| 7 | `gpt54mini_medium` | 93.5s | 970.8ms | YES |
| 8 | `gpt54_medium` | 96.6s | 987.4ms | YES |
| 9 | `luna_xhigh` | 98.2s | 911.6ms | YES |
| 10 | `sol_xhigh` | 108.0s | 2254.8ms | YES |

## Token efficiency

| Rank | Configuration | Input | Cached | Output | Total input+output | Passed |
|---:|---|---:|---:|---:|---:|---|
| 1 | `sol_medium` | 130,478 | 107,008 | 1,558 | 132,036 | YES |
| 2 | `sol_high` | 151,521 | 126,208 | 2,144 | 153,665 | YES |
| 3 | `terra_medium` | 170,703 | 141,568 | 1,916 | 172,619 | YES |
| 4 | `terra_high` | 181,373 | 155,392 | 2,248 | 183,621 | YES |
| 5 | `gpt54_medium` | 192,028 | 160,128 | 2,537 | 194,565 | YES |
| 6 | `sol_xhigh` | 193,373 | 146,432 | 3,519 | 196,892 | YES |
| 7 | `gpt55_medium` | 210,621 | 176,256 | 2,797 | 213,418 | YES |
| 8 | `luna_medium` | 238,192 | 209,152 | 1,866 | 240,058 | YES |
| 9 | `luna_xhigh` | 271,620 | 236,800 | 4,087 | 275,707 | YES |
| 10 | `gpt54mini_medium` | 304,579 | 269,184 | 3,253 | 307,832 | YES |

## Combined

| Rank | Configuration | Quality | Time | Tokens | Overall | Failed tools |
|---:|---|---:|---:|---:|---:|---:|
| 1 | `sol_medium` | 100 | 50.6s | 132,036 | 98.75 | 1 |
| 2 | `sol_high` | 100 | 71.5s | 153,665 | 90.80 | 2 |
| 3 | `terra_medium` | 100 | 70.7s | 172,619 | 90.20 | 1 |
| 4 | `terra_high` | 100 | 79.1s | 183,621 | 88.26 | 1 |
| 5 | `luna_medium` | 100 | 61.5s | 240,058 | 86.19 | 3 |
| 6 | `gpt54_medium` | 100 | 96.6s | 194,565 | 85.81 | 1 |
| 7 | `gpt55_medium` | 100 | 91.5s | 213,418 | 84.67 | 3 |
| 8 | `sol_xhigh` | 100 | 108.0s | 196,892 | 84.01 | 2 |
| 9 | `luna_xhigh` | 100 | 98.2s | 275,707 | 81.68 | 1 |
| 10 | `gpt54mini_medium` | 100 | 93.5s | 307,832 | 80.03 | 4 |

## Pareto frontier

`sol_medium`

## Interpretation

- All completed configurations scored 100/100, so this fixture did not establish a unique smartest configuration.
- Practical tie-break leader: sol_medium.
- Fastest successful: sol_medium.
- Most token-efficient successful: sol_medium.
- Best overall: sol_medium.
- Quality is a screening result, not a universal intelligence claim.
- The benchmark used requested model/effort metadata; Codex did not expose server-resolved model identity in the event stream.
