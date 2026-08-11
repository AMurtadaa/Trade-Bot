# Frozen cross-sector adaptive experiment

## Primary hypothesis

The existing adaptive beta-rider may improve by sourcing its tactical exposure from
several economically distinct sectors instead of only semiconductors and software.

## Frozen rules

- Canonical evaluation window begins 2008-06-02 with zero return on the first date.
- Permanent benchmark is QQQ.
- Tactical candidates are fixed before the run: SMH, IGV, XLI, XLV, XLF, XLE, ITA.
- Signals remain the existing composite 3/6/12-month momentum, newest month skipped,
  200-day trend filter, and BIL momentum hurdle.
- Monthly beta-riding states remain 0%, 15%, or 40% tactical.
- When tactical exposure is allowed, select at most the strongest two eligible ETFs.
- Size selected ETFs by inverse 63-day volatility, with an absolute 25% cap per ETF.
- Any unused tactical budget returns to QQQ.
- If no sector qualifies and QQQ is healthy, hold 100% QQQ.
- If neither sectors nor QQQ are healthy, hold 60% QQQ and 40% BIL.
- Signals use the prior close and targets execute at the next available open.
- Primary cost is 10 basis points one way; also test 0/25/50 bps and one-day delay.

## Separate ATR control

The secondary candidate adds a 14-session, 3x ATR trailing stop only to tactical sector
positions. The stop is based on the previous close and previous ATR and executes at the
next open. A stopped allocation moves to QQQ if QQQ is above its 200-day average,
otherwise BIL. Re-entry is allowed only at the next monthly review.

ATR is calculated from adjusted high, low, and previous close. Gap execution occurs at
the observed next open, not the theoretical stop price.

## Comparisons and promotion

Compare both candidates on identical dates with QQQ, fixed 75/25, fixed 60/40, the
two-asset adaptive model, and the two-asset adaptive model with its rejected fixed stop.

A replacement must beat QQQ, fixed 75/25, and the existing adaptive challenger on
full-period CAGR and Sharpe; have maximum drawdown no worse than the adaptive challenger;
beat QQQ in 2020-2024 and 2025-present CAGR; and have a positive paired block-bootstrap
95% lower bound for annual mean advantage over QQQ. If both candidates pass, higher
full-period Sharpe wins.

Development, validation, confirmation, quarantine, rolling three/five-year, bootstrap,
turnover, trade, cost, and delay diagnostics are all retained. This experiment expands
the already-viewed search history and therefore cannot create a pristine holdout.

## Completed result

Run through 2026-08-11, neither candidate passed. Cross-sector adaptive returned
15.09% CAGR with 0.82 Sharpe and -33.99% maximum drawdown, versus 17.55%, 0.90,
and -29.62% for the two-asset adaptive challenger and 16.80%, 0.82, and -48.02%
for QQQ. It completed 106 sleeve trades but beat QQQ in only 9.3% of rolling
five-year windows.

The 3xATR version fell further to 14.38% CAGR and 0.81 Sharpe. It generated 104
distinct stop episodes and beat QQQ in only 0.6% of rolling five-year windows.
Both are rejected. Detailed evidence is in `research/cross_sector/README.md`.
