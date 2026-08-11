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

Using the frozen snapshot through August 11, 2026 and the standardized June 2, 2008
start/open convention:

| Period/metric | Retained model | QQQ |
|---|---:|---:|
| Full total return | 1,599.61% | 1,585.16% |
| Full CAGR | 16.85% | 16.80% |
| Full Sharpe | 0.85 | 0.82 |
| Full maximum drawdown | -41.67% | -48.02% |
| 2015-2019 CAGR | 16.62% | 16.25% |
| 2020-2024 CAGR | 20.81% | 20.32% |
| 2025-present CAGR | 32.64% | 23.87% |

The adaptive challenger produced stronger point estimates—17.55% CAGR, 0.90 Sharpe,
and -29.62% maximum drawdown—but its paired block-bootstrap 95% interval for annual
mean-return advantage over QQQ was -3.26% to +3.52%. It remains a paper-tracked
challenger rather than replacing the fixed model.

Earlier archived headline tables used different start or first-return conventions.
They remain preserved as experiment history but are not current comparison evidence.
See `BACKTEST_STANDARD.md` for the binding reporting contract.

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

This is the active **defensible baseline**, not a guarantee or a proven source of
alpha. It leads QQQ by only 0.05 percentage points of standardized full-period CAGR.
Its case rests on modestly higher risk-adjusted performance and a smaller historical
drawdown, not reliable market-beating return. The 2025-present result is short, and
technology and semiconductor concentration remain substantial. Backtests cannot
establish future profitability. Paper trade the unchanged rules and the adaptive
challenger side by side for at least 6-12 months before any real-money decision.

News and earnings signals were not added because a credible historical test needs
point-in-time analyst expectations, revision histories, exact timestamps, and
delisted-company coverage. Free present-day snapshots would introduce look-ahead
and survivorship bias rather than improve the model.
