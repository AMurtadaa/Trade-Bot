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

## First library comparison result

- Annual 50% UPRO / 50% GLD was selected using 2010-2019 data. On the full common
  window it produced 21.87% CAGR versus 18.95% for the incumbent, but Sharpe was
  lower (0.93 versus 0.96) and maximum drawdown was materially worse (-41.53% versus
  -32.90%). It failed the strict promotion gate.
- QQQ 50/200 SMA switching, trend-filtered RSI, and monthly 60/25/15
  SPY/QQQ/IWM all had lower full CAGR than the incumbent.
- The non-promotable present-day Magnificent Seven control produced 37.26% CAGR but
  suffered a -49.13% drawdown. Its universe embeds hindsight and survivorship bias.
- The annual UPRO/GLD result was insensitive to the tested transaction-cost range
  because it traded very infrequently; a one-day delay slightly worsened drawdown.

The only follow-up admitted is a single, pre-specified incorporation test: allocate
75% to the incumbent model and 25% to the annually rebalanced UPRO/GLD portfolio.
This caps UPRO at 12.5% of capital. Because the underlying tactic's later history has
now been viewed, this is sequential exploration, not a new pristine holdout test.

## Capped-satellite result and decision

The 75% incumbent / 25% annual UPRO-GLD blend held 12.5% UPRO and 12.5% GLD while
retaining 75% of the existing model. On the 2010-present common window it produced:

| Metric | Capped satellite | Incumbent |
|---|---:|---:|
| CAGR | 20.03% | 18.95% |
| Sharpe | 0.98 | 0.96 |
| Sortino | 1.37 | 1.34 |
| Maximum drawdown | -33.92% | -32.90% |

It improved return and the point estimates of risk-adjusted performance, but worsened
maximum drawdown by 1.02 percentage points and therefore failed the frozen strict
gate. At 50 basis points of one-way cost it retained 19.68% CAGR; with a one-day delay
it produced 19.84% CAGR and a -34.50% drawdown.

Paired 21-session block bootstrap showed a 95% interval of -0.56% to +2.43% for its
annual mean-return advantage and -0.06 to +0.09 for its Sharpe advantage. Both include
zero. It won 72.0% of rolling three-year and 82.5% of rolling five-year windows, but
median CAGR advantages were only 0.42% and 0.57%.

Decision: do not merge it into the best-model branch. It is the only library-derived
candidate worth shadow paper trading, with no real money and no parameter changes.
Its 12.5% UPRO position still introduces daily-reset leverage, and the available UPRO
history begins after the 2008 financial crisis.

Run this research from its branch with:

```powershell
.\.venv\Scripts\python.exe .\nexustrade_library_research.py
```
