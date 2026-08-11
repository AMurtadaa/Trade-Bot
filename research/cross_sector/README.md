# Cross-sector adaptive and ATR result

Standardized 2008-06-02 through 2026-08-11 window, 10 basis points one-way cost,
shared QQQ control snapshot `399b7917ca61b3a9`, and cross-sector OHLC snapshot
`932a5b35fb8e5c3d`.

## Full-period comparison

| Portfolio | CAGR | Sharpe | Maximum drawdown | Total return |
|---|---:|---:|---:|---:|
| Two-asset adaptive | **17.55%** | **0.90** | **-29.62%** | **1,794.33%** |
| Fixed 75/25 | 16.85% | 0.85 | -41.67% | 1,599.61% |
| Fixed 60/40 | 16.79% | 0.85 | -37.86% | 1,583.08% |
| QQQ buy and hold | 16.80% | 0.82 | -48.02% | 1,585.16% |
| Cross-sector adaptive | 15.09% | 0.82 | -33.99% | 1,188.68% |
| Cross-sector plus 3xATR | 14.38% | 0.81 | -31.62% | 1,052.36% |
| Two-asset plus fixed stop | 15.76% | 0.86 | -32.01% | 1,332.05% |

## What happened

The broader sector universe increased completed tactical holding episodes from 48
to 106 and annual turnover to 1.66x, but more observations did not produce a better
signal. Cross-sector adaptive lagged QQQ by 1.71 percentage points of CAGR and the
two-asset adaptive challenger by 2.46 points.

Its annual mean-return advantage over QQQ had a paired block-bootstrap 95% interval
of -5.02% to +0.74%. It beat QQQ in 20.0% of rolling three-year windows and 9.3% of
rolling five-year windows; median CAGR differences were -2.49% and -2.84%.

The primary model's allocation states across 219 monthly observations were:

- 40% tactical in 173 months.
- 25% tactical in 10 months because a single ETF hit its absolute cap.
- 15% tactical in 13 months.
- No tactical sector in 23 months.

The latest target was 60% QQQ, 25% ITA, and 15% SMH.

## ATR control

The 14-day, 3xATR overlay generated 104 distinct stop episodes. It lowered maximum
drawdown modestly from -33.99% to -31.62%, but lowered CAGR from 15.09% to 14.38%
and Sharpe from 0.82 to 0.81. Its bootstrap interval versus QQQ was -5.81% to +0.11%,
and it beat QQQ in only 0.6% of rolling five-year windows.

This confirms the concern that even volatility-adjusted stops can repeatedly exit
normal sector volatility and miss recoveries. ATR is a better-scaled trigger than a
fixed percentage, but it did not create return-predictive information here.

## Execution stress for cross-sector adaptive

| Scenario | CAGR | Sharpe | Maximum drawdown |
|---|---:|---:|---:|
| 0 bps | 15.28% | 0.83 | -33.95% |
| 10 bps | 15.09% | 0.82 | -33.99% |
| 25 bps | 14.80% | 0.81 | -34.05% |
| 50 bps | 14.33% | 0.79 | -34.15% |
| 10 bps plus one-day delay | 14.74% | 0.81 | -34.36% |

## Decision

**Reject both candidates.** The sector expansion and ATR overlay fail the frozen
promotion rules by wide margins. The fixed 75/25 model remains the active baseline,
and the two-asset adaptive model remains the strongest paper-tracked challenger.

The CSV files contain complete daily paths, metrics, weights, promotion gates,
execution stresses, and robustness diagnostics. The snapshot folder preserves the
adjusted sector OHLC inputs and metadata needed to reproduce this experiment.
