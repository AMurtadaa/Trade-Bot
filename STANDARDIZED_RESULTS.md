# Standardized results

Snapshot through 2026-08-11, fingerprint `399b7917ca61b3a9`, ordinary-model window
2008-06-02 through 2026-08-11, and 10 basis points of one-way cost.

Every row below starts with zero return on 2008-06-02 and uses the same adjusted-open
price files.

| Portfolio | CAGR | Sharpe | Maximum drawdown | Total return |
|---|---:|---:|---:|---:|
| Adaptive allocation | 17.55% | 0.90 | -29.62% | 1,794.33% |
| Current fixed 75/25 | 16.85% | 0.85 | -41.67% | 1,599.61% |
| Fixed 60/40 sleeve | 16.79% | 0.85 | -37.86% | 1,583.08% |
| Adaptive plus 10% stop | 15.76% | 0.86 | -32.01% | 1,332.05% |
| Original tactical-only | 14.70% | 0.78 | -31.59% | 1,111.51% |
| QQQ buy and hold | 16.80% | 0.82 | -48.02% | 1,585.16% |
| Equal-weight technology buy and hold | 18.50% | 0.82 | -49.15% | 2,094.19% |
| SPY buy and hold | 11.91% | 0.69 | -50.48% | 673.83% |

The fixed report and adaptive report contain identical QQQ and fixed-75/25 daily
controls within `1e-14`; an automated regression test enforces this.

The adaptive model remains a paper-tracked challenger because its paired block-
bootstrap 95% interval for annual mean advantage over QQQ is -3.26% to +3.52% and it
beats QQQ in only 23.8% of rolling five-year windows. Point estimates alone do not
override that uncertainty gate.

Archived branches remain immutable evidence of what was originally run. Their old
headline values must not be mixed with this table. Strategies requiring UPRO must be
regenerated on the separate universal `2010-01-04` window before comparison.
