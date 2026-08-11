# Best currently defended model

The selected model is the existing **growth 75/25 core-tactical portfolio**. This
branch exists separately from `main` and from the full experiment archive at
`experiment/strategy-research`.

## Rules

- Keep 75% permanently in QQQ.
- Re-evaluate the other 25% on the first trading day of each month.
- Rank SMH and IGV using composite medium-term momentum over approximately 3, 6,
  and 12 months while skipping the newest month.
- A candidate must also be above its 200-day moving average.
- Hold the strongest eligible candidate; otherwise put the sleeve in BIL.
- Calculate the signal from the prior close and trade at the next monthly open.
- Let holdings drift between rebalances and charge explicit transaction costs.

Run it from PowerShell:

```powershell
.\.venv\Scripts\python.exe .\run_best_model.py
```

## Why this model was retained

Three frozen research families compared 18 alternatives and controls: diversified
trend, inverse-volatility trend, dual momentum, volatility targeting, signal
ensembles, full and partial dynamic cores, defensive rotation, relative core
rotation, expanded technology sleeves, and a permanent SMH tilt.

Using data available through August 10, 2026, the canonical backtest beginning
February 1, 2008 had:

| Period/metric | Retained model | QQQ |
|---|---:|---:|
| Canonical full CAGR | 17.18% | 17.29% |
| Canonical full Sharpe | 0.86 | 0.83 |
| Canonical full maximum drawdown | -41.69% | -48.02% |

The challenger comparison required every model to share the later June 2, 2008
start date. On that exact common window:

| Period/metric | Retained model | QQQ |
|---|---:|---:|
| Common-window full CAGR | 16.89% | 16.80% |
| Common-window full Sharpe | 0.85 | 0.82 |
| Common-window full maximum drawdown | -41.67% | -48.02% |
| 2015-2019 CAGR | 16.62% | 16.25% |
| 2020-2024 CAGR | 20.81% | 20.32% |
| 2025-present CAGR | 33.07% | 23.84% |

The closest new challenger raised full CAGR to 17.67%, but worsened maximum
drawdown to -42.63% and failed the precommitted requirement to dominate the
incumbent in later periods. Its paired block-bootstrap 95% interval for annual
mean-return advantage was -0.20% to +1.81%, which includes no advantage. It was
not promoted.

## Research foundation

The tested building blocks came from primary research on time-series momentum,
long-history trend following, tactical asset allocation, volatility management,
momentum crashes, and machine-learning asset pricing:

- https://pages.stern.nyu.edu/~lpederse/papers/TimeSeriesMomentum.pdf
- https://www.aqr.com/Insights/Research/Journal-Article/A-Century-of-Evidence-on-Trend-Following-Investing
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461
- https://www.nber.org/papers/w22208
- https://www.nber.org/papers/w20439
- https://doi.org/10.1016/j.jfineco.2019.08.004
- https://academic.oup.com/rfs/article/33/5/2223/5758276

## What this conclusion does not mean

This is the strongest **defensible result in this project**, not a guarantee or a
proven source of alpha. It trails QQQ by 0.11 percentage points of CAGR in the
canonical full period and leads by only 0.09 points on the later common research
window. Its case rests on modestly higher risk-adjusted performance and a smaller
historical drawdown, not reliable market-beating return. The 2025-present result is
short, and technology and semiconductor concentration remain substantial. Backtests
cannot establish future profitability. Paper trade the unchanged rules for at least
6-12 months before any real-money decision.

News and earnings signals were not added because a credible historical test needs
point-in-time analyst expectations, revision histories, exact timestamps, and
delisted-company coverage. Free present-day snapshots would introduce look-ahead
and survivorship bias rather than improve the model.
