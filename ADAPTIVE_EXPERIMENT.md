# Frozen adaptive-allocation experiment

Run the complete detailed comparison from PowerShell with:

```powershell
.\.venv\Scripts\python.exe .\adaptive_allocation_experiment.py
```

The report prints like-for-like, full-period, recent three-year, subperiod, rolling,
market-regime, execution-stress, trade, promotion-gate, uncertainty, and latest-target
sections. It regenerates the CSV artifacts under `research/adaptive_allocation/`.

## Purpose

Test whether a small, price-only state machine can vary technology concentration,
improve profit and Sharpe, and remain safer than QQQ without discretionary forecasts.

## Rules fixed before running

Signals use the existing 3/6/12-month composite momentum with the newest month skipped,
the existing 200-day trend filter, prior-close data, and next-open execution.

At the first trading session of each month:

- Allocate 40% to the strongest eligible SMH/IGV candidate when its momentum exceeds
  QQQ momentum; keep 60% in QQQ.
- Allocate 15% to the strongest eligible candidate when it does not exceed QQQ;
  keep 85% in QQQ.
- Hold 100% QQQ when QQQ passes trend and the BIL momentum hurdle but neither sleeve
  asset qualifies.
- Hold 60% QQQ and 40% BIL when neither QQQ nor a sleeve asset qualifies.

An eligible asset must be above its 200-day average and have composite momentum above
BIL. Exactly two challengers are tested:

1. Adaptive monthly allocation.
2. The same allocation with a 10% tactical trailing stop, checked using each close and
   executed at the next open. After a stop, the tactical portion remains in BIL until
   the next monthly review, when re-entry is allowed.

The current 75/25 model and QQQ buy-and-hold are unchanged controls. Primary tests use
10 basis points of one-way cost. Results include 2010-2014 development, 2015-2019
validation, 2020-2024 confirmation, 2025-present quarantine, full history, rolling
three/five-year comparisons, paired 21-session block bootstrap, costs through 50 basis
points, and one-day execution delay.

## Promotion rule

A challenger must have higher full-period CAGR and Sharpe than both QQQ and the current
model, a maximum drawdown no worse than QQQ, higher CAGR than QQQ in 2020-2024 and
2025-present, and a positive 95% bootstrap lower bound for annual mean advantage over
QQQ. If both pass, prefer the one with higher full-period Sharpe.

These rules are committed before results are generated. Previously viewed history and
the small ETF universe mean even a pass would require unchanged prospective paper
trading.

## News, earnings, and account stops

News and earnings are excluded from this experiment because a valid historical test
requires point-in-time articles, release timestamps, analyst expectations, revisions,
and membership histories. SEC EDGAR provides authoritative filing/XBRL history but not
historical analyst-consensus surprises.

An automatic total-account stop is also excluded. It is an operational risk limit, not
a forecast, and requires arbitrary loss and re-entry thresholds. Maximum drawdown and
an external paper-trading loss limit will still be monitored; no extra threshold is
tuned after seeing these results.

## Completed result

Run through 2026-08-11, the adaptive model produced 17.55% full-period CAGR, 0.90
Sharpe, and -29.62% maximum drawdown, versus QQQ's 16.80%, 0.82, and -48.02% and the
incumbent's 16.85%, 0.85, and -41.67%. It passed every point-estimate condition.

It did not pass the bootstrap evidence condition: the 95% interval for annual mean
advantage over QQQ was -3.26% to +3.52%. It also beat QQQ in only 38.0% of rolling
three-year and 23.8% of rolling five-year windows. The dynamic model is therefore the
leading prospective paper-trading challenger, but it does not replace the incumbent.

The 10% trailing stop reduced CAGR to 15.76% and failed multiple gates. It is rejected.
Full interpretation and artifacts are under `research/adaptive_allocation/`.
