# Strategy research protocol and evidence log

This project searches for a robust portfolio process, not the highest historical
return obtainable by repeatedly changing parameters. Backtests are hypothetical,
and passing these checks does not establish that a strategy will be profitable.

## Evidence used to define the first challenger family

- Moskowitz, Ooi, and Pedersen, *Time Series Momentum* (Journal of Financial
  Economics, 2012): medium-horizon trend persistence across many liquid futures
  markets.
- Hurst, Ooi, and Pedersen, *A Century of Evidence on Trend-Following Investing*:
  long historical and cross-market evidence for diversified trend following.
- Faber, *A Quantitative Approach to Tactical Asset Allocation*: a deliberately
  simple moving-average asset-allocation rule and real-time follow-up.
- Moreira and Muir, *Volatility-Managed Portfolios* (Journal of Finance, 2017):
  evidence that reducing exposure when volatility is high can improve factor
  risk-adjusted performance.
- Daniel and Moskowitz, *Momentum Crashes* (Journal of Financial Economics,
  2016): momentum can suffer severe reversals, especially after market declines
  and during high-volatility rebounds.
- Huang, Li, Wang, and Zhou, *Time Series Momentum: Is It There?* (Journal of
  Financial Economics, 2020): an important skeptical result showing weak
  asset-by-asset forecasting evidence and performance similar to a historical-
  mean strategy.
- Harvey, Liu, and Zhu's multiple-testing work and later replication research:
  trying many variants and reporting only the winner inflates backtest evidence.
- Gu, Kelly, and Xiu, *Empirical Asset Pricing via Machine Learning* (Review of
  Financial Studies, 2020): successful financial ML used roughly 30,000 stocks,
  94 characteristics, careful regularization, and out-of-sample tests. This ETF
  project has far too little independent data to justify a neural network.

Primary-source links:

- https://pages.stern.nyu.edu/~lpederse/papers/TimeSeriesMomentum.pdf
- https://www.aqr.com/Insights/Research/Journal-Article/A-Century-of-Evidence-on-Trend-Following-Investing
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461
- https://www.nber.org/papers/w22208
- https://www.nber.org/papers/w20439
- https://doi.org/10.1016/j.jfineco.2019.08.004
- https://academic.oup.com/rfs/article/33/5/2223/5758276

## Frozen first experiment

The following models were specified before their 2020-present results were run:

1. Existing 75% core / 25% tactical baseline.
2. Equal-weight assets passing absolute trend and a Treasury-bill momentum hurdle.
3. The same broad trend portfolio with capped inverse-volatility weights.
4. Top-ranked dual momentum with capped inverse-volatility weights.
5. Dual momentum scaled down to a 12% balanced or 18% growth volatility target,
   without leverage.
6. A 50/50 ensemble of broad trend risk parity and dual momentum.
7. A 50% permanent benchmark core plus 50% of that ensemble.

All signals use the prior close and trade at a later open. Portfolios rebalance
monthly, holdings drift between target changes, and the default one-way cost is 10
basis points.

Selection uses only two periods:

- Development: evaluation start through 2014.
- Validation: 2015 through 2019.

The ranking maximizes the worst development/validation advantage in the economic
utility `CAGR - 0.5 * annual_volatility^2`; CAGR and Sharpe advantages break ties.
The 2020-present period is not used for selection. Promotion requires the selected
model to beat its benchmark's holdout CAGR and Sharpe while also improving the
full-period maximum drawdown.

## First experiment result

- Balanced: the existing baseline was selected, but failed promotion because its
  holdout CAGR trailed SPY. No balanced challenger is accepted.
- Growth: the existing baseline was selected and passed the frozen holdout gate.
  Holdout CAGR was 23.66% versus QQQ's 21.14%; Sharpe was 0.99 versus 0.91; its
  full-period maximum drawdown was -41.67% versus -48.02%.
- None of the new first-family challengers displaced the existing growth model.

The exact metrics and daily returns are retained under `research/` rather than
discarding losing experiments.

## Frozen second experiment: dynamic core

The first experiment showed that the existing 75/25 model remained the strongest
pre-2020 selection. The next independent hypothesis directly tests whether the 75%
core should respond to the market instead of remaining permanent. These variants
were committed before their results were run:

1. Put the entire 75% core in its benchmark only when it passes absolute trend and
   the BIL momentum hurdle; otherwise hold that core in BIL.
2. Keep half of the core permanent and apply the same trend rule to the other half.
3. Rotate the core among its benchmark, IEF, and GLD using the same dual-momentum
   rule.
4. Rotate the core into the single strongest regional/growth ETF passing both
   filters.
5. Hold the strongest two regional/growth ETFs with capped inverse-volatility
   sizing.
6. Apply the profile's already-specified volatility target to the existing baseline,
   with no leverage.

Every variant retains the existing independent 25% tactical sleeve. Selection still
uses only data through 2019. Because aggregate 2020-present results were viewed after
the first experiment, that interval is no longer described as pristine for this
sequential research. The second experiment must beat the benchmark separately in
2020-2024 and 2025-present CAGR and Sharpe, and improve full-period drawdown. No
parameters will be tuned after those results are viewed.

## Second experiment result

- Balanced again selected the existing baseline through 2019 and again failed the
  later-period promotion gate. No dynamic balanced core is accepted.
- Growth selected volatility targeting through 2019, but it failed confirmation:
  2020-2024 CAGR was 12.10% versus QQQ's 20.32%, with a lower Sharpe as well.
- Full and half trend overlays substantially reduced drawdown, but the return cost
  was large. Relative and defensive core rotation also failed to improve the current
  model consistently across validation, confirmation, and quarantine periods.
- The evidence therefore rejects rotating the 75% core with these slow signals. The
  core remains permanent in the next experiment.

## Frozen third experiment: technology sleeve improvement

The dynamic-core tests support leaving 75% permanently in QQQ. The third family
changes only the 25% technology sleeve and was committed before results were run:

1. Choose the strongest of QQQ, XLK, SMH, and IGV only when it passes absolute
   trend and the BIL momentum hurdle.
2. Always hold the strongest of those four using relative momentum, avoiding the
   delayed re-entry problem of an absolute filter.
3. Hold the strongest two with capped inverse-volatility sizing.
4. Blend the absolute and always-invested relative signals equally inside the sleeve.
5. Use a permanent 25% SMH tilt as a control, exposing whether apparent skill is
   merely semiconductor concentration.

All other execution and selection rules remain unchanged. Promotion is stricter
than benchmark outperformance: a new model must beat the 75/25 incumbent's
full-period CAGR and Sharpe without a worse maximum drawdown, and must have higher
economic utility in both 2020-2024 and 2025-present. A merely higher return caused
by accepting a larger historical loss does not qualify as an unambiguous improvement.

## Why news and earnings are not in this version

Earnings-surprise and news-sentiment studies can use point-in-time announcement
data, analyst expectations, revisions, precise timestamps, and broad universes that
include companies later delisted. A present-day free API snapshot does not recreate
that information safely. Adding those fields without a licensed point-in-time data
source would create look-ahead, survivorship, timestamp, and publication-selection
bias. SEC EDGAR is authoritative for filing text and timestamps, but it does not
provide analyst consensus surprises. Such a model belongs in a separate research
track only after the required historical data are available.
