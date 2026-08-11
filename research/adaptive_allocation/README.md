# Adaptive allocation and risk-control result

Run through 2026-08-11 with 10 basis points of one-way trading cost.

## Full-period comparison

| Model | Total return | CAGR | Volatility | Sharpe | Maximum drawdown |
|---|---:|---:|---:|---:|---:|
| Current fixed 75/25 | 1,599.61% | 16.85% | 20.93% | 0.85 | -41.67% |
| Adaptive allocation | **1,794.33%** | **17.55%** | 20.24% | **0.90** | **-29.62%** |
| Adaptive plus 10% stop | 1,332.05% | 15.76% | **19.11%** | 0.86 | -32.01% |
| QQQ buy and hold | 1,585.16% | 16.80% | 22.05% | 0.82 | -48.02% |

The adaptive allocation passed every point-estimate performance condition. The
trailing stop did not: 23 stop events lowered return materially, illustrating the cost
of selling after declines and then waiting for a scheduled re-entry.

## Period results

| Period | Adaptive CAGR | Current CAGR | QQQ CAGR | Adaptive Sharpe | QQQ Sharpe |
|---|---:|---:|---:|---:|---:|
| Development through 2014 | 12.70% | 10.68% | 13.01% | 0.79 | 0.66 |
| Validation 2015-2019 | 15.89% | 16.62% | 16.25% | 0.95 | 0.93 |
| 2020-2024 | 20.82% | 20.81% | 20.32% | 0.90 | 0.87 |
| 2025-present | 34.35% | 32.64% | 23.87% | 1.27 | 1.05 |

The model's strongest feature was loss avoidance and subsequent compounding, not
frequent return outperformance. It beat QQQ in 38.0% of rolling three-year periods and
23.8% of rolling five-year periods. Median rolling CAGR differences were -0.70 and
-0.98 percentage points.

The paired 21-session block-bootstrap 95% interval for annual mean advantage over QQQ
was -3.26% to +3.52%. This is too uncertain to claim a dependable return edge.

## Allocation behavior

Across 219 monthly observations, the model used:

- 40% tactical exposure in 147 months.
- 15% tactical exposure in 22 months.
- No tactical exposure in 50 months.
- A 40% BIL defensive allocation in 44 of those months.

The latest target was 60% QQQ and 40% SMH.

## Execution stress for adaptive allocation

| Scenario | CAGR | Sharpe | Maximum drawdown |
|---|---:|---:|---:|
| 0 bps | 17.71% | 0.91 | -29.62% |
| 10 bps | 17.55% | 0.90 | -29.62% |
| 25 bps | 17.31% | 0.89 | -29.62% |
| 50 bps | 16.90% | 0.87 | -29.63% |
| 10 bps plus one-day delay | 17.18% | 0.89 | -30.24% |

## Decision

**Paper-track the adaptive allocator, but do not promote it yet.** It is the strongest
point-estimate challenger tested so far, and its economic behavior is understandable.
However, the bootstrap interval crosses zero, rolling outperformance is infrequent,
and all historical periods have now influenced the research process. Run the current
fixed model and this adaptive model side by side without changing either for at least
6-12 months.

**Reject the trailing stop.** It reduced profit and did not improve Sharpe enough to
justify its missed recoveries and extra trading.

## Do news or earnings need to be added?

Not for this ETF allocation model. Price, momentum, trend, and realized risk already
let it react to AI/semiconductor strength without needing to label the cause. News or
earnings could be separate research, but a credible backtest requires timestamped
historical articles, point-in-time analyst expectations and revisions, release times,
and historical constituent membership. SEC filing data alone does not supply all of
that. Adding current snapshots would introduce look-ahead and survivorship bias.

The CSV files contain all period metrics, gates, robustness diagnostics, daily paths,
stress tests, and target weights.
