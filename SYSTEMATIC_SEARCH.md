# Frozen systematic combination search

This experiment removes ad hoc requests for individual blends. It exhaustively
enumerates every simple allocation satisfying all of these precommitted constraints:

- Components are selected from eight distinct, already implemented strategy families:
  incumbent signal, expanded absolute technology sleeve, trend/momentum ensemble,
  defensive core rotation, volatility-targeted dual momentum, QQQ 50/200 regime,
  static balanced allocation, and UPRO/GLD.
- Allocations use 25-percentage-point increments and sum to 100%.
- No portfolio may contain more than three strategy components.
- UPRO/GLD may receive at most 25%, limiting UPRO itself to 12.5%.
- Every combined target rebalances monthly using prior-close information and the next
  available open, with 10 basis points of one-way cost.
- Current Magnificent Seven membership, fixed-dollar DCA, non-point-in-time
  fundamentals, and undisclosed optimized rules are excluded.

Selection uses only 2010-2014 development and 2015-2019 validation. It maximizes the
worst volatility-penalized utility advantage across those two periods, then average
advantage, then lower complexity. The selected combination must subsequently beat the
unchanged incumbent's full CAGR and Sharpe without a worse maximum drawdown, and show
higher utility in both 2020-2024 and 2025-present. Finally, the paired block-bootstrap
95% lower bounds must be positive for annual mean return advantage and nonnegative for
Sharpe advantage. These rules are frozen before viewing the search results.

Because these component families have already been researched on the same historical
record, this experiment can identify the strongest historical combination but cannot
create a genuinely untouched holdout. Any selected result still requires unchanged
prospective paper trading.

The completed result and its promotion decision are recorded in
`research/systematic_combinations/README.md`. The historical winner did not pass the
precommitted promotion gates, so the existing incumbent remains unchanged.
