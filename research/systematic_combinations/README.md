# Systematic combination result

Run through 2026-08-11 with 10 basis points of one-way trading cost.

The frozen search evaluated all 224 permitted allocations. The winner selected using
only the 2010-2014 development and 2015-2019 validation periods was:

- 75% incumbent growth signal
- 12.5% UPRO
- 12.5% GLD

This is equivalently 75% incumbent plus 25% of a 50/50 UPRO-GLD sleeve. Its latest
underlying target was 56.25% QQQ, 18.75% SMH, 12.5% GLD, and 12.5% UPRO.

## Full common-window comparison

| Model | CAGR | Sharpe | Maximum drawdown |
|---|---:|---:|---:|
| Selected blend | 19.95% | 0.98 | -34.37% |
| Unchanged incumbent | 18.95% | 0.96 | -32.90% |

The blend's rolling CAGR exceeded the incumbent in 68.2% of three-year windows and
77.1% of five-year windows. At 50 basis points per trade its CAGR was 19.57%; with a
one-day execution delay and 10 basis points cost it was 19.84%.

## Decision

**Do not promote the blend.** It failed both precommitted safeguards:

- Point-estimate gate: maximum drawdown was 1.47 percentage points worse.
- Bootstrap evidence gate: the 95% interval for annual mean advantage was -0.77% to
  +2.52%, and the Sharpe-advantage interval was -0.07 to +0.09. Both include zero.

The incumbent therefore remains the best defensible live-paper candidate. The blend
is the strongest historical combination in this frozen search, but should only be
tracked prospectively as a challenger.

`all_combinations.csv` contains all candidates, `top_25.csv` contains the ranking,
`robustness.csv` contains bootstrap and rolling-window diagnostics,
`execution_stress.csv` contains cost and delay tests, `selected_weights.csv` contains
the winner's daily targets, and `daily_returns.csv.gz` contains all daily return paths.
