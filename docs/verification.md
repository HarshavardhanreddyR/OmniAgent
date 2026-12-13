# Verification for OmniAgent 0.2.1

2026-12-13 · CPython 3.12.14 · CPU only · No external model calls

| Check | Result |
|---|---|
| `python scripts/smoke_release.py` | Four expected decisions, including a cross-experiment mismatch and a one-call recovery |
| `python -m unittest discover -v` | 87 passed |
| `python -m bench.run --split dev --offline` | 840 evaluations. Frozen inputs, decisions, calls and simulated costs match the accepted build |
| Published summary | All 35 non-timing metric rows match the reproduction. Timing differs by machine |

## Three-call budget

Each method sees the same 24 synthetic cases. Six are initially complete, six recoverable, six impossible and six conflicting. Correct completions count only answers whose values and joint citations pass the independent scorer. Withheld answers and reviews are separate outcomes.

| Method | Correct completions / 24 | Wrong completions / 24 | Recovered / 6 | Total calls |
|---|---:|---:|---:|---:|
| C · field presence only | 6 | 18 | 0 | 0 |
| D · fixed order | 12 | 0 | 6 | 33 |
| F · fewest gaps first | 12 | 0 | 6 | 27 |
| J · metadata filter | 12 | 0 | 6 | 30 |
| M · mapping first | 12 | 0 | 6 | 30 |
| V · value first | 12 | 0 | 6 | 28 |
| All · full read when feasible | 12 | 0 | 6 | 36 |

C is a deliberately weak evaluation control. It cannot be selected as a production completion policy. Its 18 errors are properties of these fixtures. They do not estimate an error rate in deployed agents.

F used nine fewer calls than All here. These are simulated actions with fixed responses. Call counts cannot be translated directly into money, model tokens or production latency. No strict policy outperformed fixed order on recovery at three calls.

## Comparing budgets

The [summary CSV](results.csv) uses each method's applicable cases. The run directory also contains `comparable-all.json` for comparisons on exactly the cases where All is applicable. Initial success and blocking conflicts can terminate before any reads. Otherwise All checks the whole catalog against both call and cost limits before starting.

| Calls allowed | Common cases | Recoverable cases in common |
|---:|---:|---:|
| 0 | 12 | 0 |
| 1 | 12 | 0 |
| 2 | 12 | 0 |
| 3 | 24 | 6 |
| 5 | 24 | 6 |

At budgets zero through two, the shared recovery rate is undefined. The CSV uses empty cells for undefined values. Seven methods and five budgets applied to the same cases do not create 840 independent observations. Each case currently has one accepted gold group. No held-out evaluation, PDF extraction or model-generated error study is included.
