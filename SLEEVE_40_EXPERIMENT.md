# Frozen 40% tactical-sleeve experiment

## Hypothesis

Increasing the technology tactical sleeve from 25% to 40% may capture more of the
sleeve's historical gains while retaining a safer return path than QQQ buy and hold.

## Rules fixed before running

- Compare the unchanged 75% QQQ / 25% tactical model with exactly one challenger:
  60% QQQ / 40% tactical.
- Keep the existing SMH/IGV momentum, 200-day trend filter, monthly schedule, BIL
  fallback, prior-close signal, and next-open execution unchanged.
- Charge 10 basis points one way in the primary comparison.
- Use QQQ buy and hold over the identical evaluation window.
- Report full-period, 2015-2019, 2020-2024, and 2025-present results; rolling three-
  and five-year CAGR win rates; 0/10/25/50-basis-point costs; and a one-day delay.
- Use paired 21-session block bootstrap intervals to show estimation uncertainty.

## Promotion rule

The 40% challenger is promoted only if it has all of the following:

1. Higher full-period CAGR than QQQ and the unchanged 25% sleeve.
2. Higher full-period Sharpe than QQQ.
3. Maximum drawdown no worse than QQQ.
4. Higher CAGR than QQQ in both 2020-2024 and 2025-present.
5. A positive lower bound on the 95% bootstrap interval for annual mean return
   advantage over QQQ.

These rules are committed before the result is generated. Passing a historical test
would justify prospective paper trading, not establish future profitability.

## Completed decision

The experiment was run through 2026-08-11. The 40% sleeve failed the promotion rule:
it reduced full-period CAGR to 16.82%, versus 16.97% for the unchanged 25% sleeve and
17.06% for QQQ. It improved maximum drawdown to -37.92% versus QQQ's -48.02%, but the
bootstrap 95% interval for annual mean advantage over QQQ was -3.83% to +2.58%.

The unchanged 25% sleeve therefore remains selected. Full artifacts and interpretation
are in `research/sleeve_40/README.md`.
