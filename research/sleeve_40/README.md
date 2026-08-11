# 40% tactical-sleeve result

Run through 2026-08-11 with 10 basis points of one-way trading cost.

## Full-period results

| Model | Total return | CAGR | Sharpe | Maximum drawdown |
|---|---:|---:|---:|---:|
| Current 25% sleeve | 1,723.33% | 16.97% | 0.86 | -41.69% |
| Proposed 40% sleeve | 1,680.13% | 16.82% | 0.85 | -37.92% |
| QQQ buy and hold | 1,750.31% | 17.06% | 0.82 | -48.02% |

Increasing the sleeve did make the portfolio safer than both alternatives by maximum
drawdown. It did not produce the requested combination of higher return and lower
risk: CAGR and Sharpe were slightly lower than the existing 25% model, and CAGR was
also lower than QQQ.

## Later periods

| Period | 40% sleeve CAGR | 25% sleeve CAGR | QQQ CAGR |
|---|---:|---:|---:|
| 2015-2019 | 16.79% | 16.62% | 16.25% |
| 2020-2024 | 21.05% | 20.81% | 20.32% |
| 2025-present | 37.52% | 32.64% | 23.87% |

The challenger looked stronger in recent periods, but the full history and rolling
windows do not support treating that recent advantage as a dependable improvement.
It beat QQQ in 41.4% of rolling three-year windows and 43.1% of rolling five-year
windows. Its median rolling CAGR differences were -0.88 and -0.23 percentage points.

The paired block-bootstrap 95% interval for annual mean advantage versus QQQ was
-3.83% to +2.58%, which includes both meaningful underperformance and outperformance.

## Execution stress

| Scenario | CAGR | Sharpe | Maximum drawdown |
|---|---:|---:|---:|
| 0 bps | 17.00% | 0.86 | -37.82% |
| 10 bps | 16.82% | 0.85 | -37.92% |
| 25 bps | 16.55% | 0.84 | -38.07% |
| 50 bps | 16.10% | 0.82 | -38.32% |
| 10 bps plus one-day delay | 16.56% | 0.84 | -37.26% |

## Decision

**Do not replace the 25% sleeve with 40%.** The 40% allocation is a useful lower-
drawdown variant for someone explicitly prioritizing safety, but it did not meet this
project's objective of outperforming QQQ while remaining safer. The latest historical
40% target was 60% QQQ and 40% SMH.

The CSV files in this directory contain the complete metrics, promotion checks,
robustness results, daily return paths, execution stresses, and target weights.
