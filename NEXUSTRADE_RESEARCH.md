# NexusTrade library research protocol

Source reviewed: https://nexustrade.io/library and the linked official strategy
recipes and articles on August 11, 2026.

## Reproducible candidates frozen before results

1. Rebalance 50% UPRO / 50% GLD annually on the first available session.
2. Hold QQQ when its prior-close 50-day SMA is above its 200-day SMA; otherwise BIL.
3. Enter QQQ when RSI(14) is below 30 while SMA(50) is above SMA(200), then exit when
   RSI exceeds 70 or the trend breaks.
4. Rebalance 60% SPY / 25% QQQ / 15% IWM monthly.
5. Rebalance today's Magnificent Seven equally every 14 calendar days, retained only
   as a non-promotable hindsight/survivorship-bias control.

All candidates begin on January 4, 2010 and use actual adjusted ETF prices, prior-close
signals, subsequent-open execution, naturally drifting holdings, and 10 basis points
of one-way cost. Selection uses 2010-2014 development and 2015-2019 validation only.
Confirmation is 2020-2024 and quarantine is 2025-present.

Promotion requires the selected reproducible tactic to beat the incumbent's full CAGR
and Sharpe without a worse maximum drawdown, and to have higher volatility-penalized
utility in both later periods.

## Library ideas not admitted to selection

- DCA changes external contributions rather than investment skill and cannot be
  compared with a fixed initial portfolio without specifying a cash-flow schedule.
- TQQQ drawdown accumulation uses fixed dollar deposits and a position-dependent
  profit rule; its result changes with account size and new contributions.
- Fundamental/technical layering needs point-in-time fundamentals, filing availability,
  and a survivorship-safe universe that free current snapshots do not provide.
- The public optimized UPRO/GLD article does not disclose reproducible final rules. It
  reports 2,490 trades versus 19 for the annual rule for only modest risk-statistic
  changes, making costs, taxes, and search overfitting central concerns.
- RSI alone is excluded because NexusTrade's own recipe calls it one of the weakest
  single indicators; only its explicitly suggested trend-filtered version is tested.

