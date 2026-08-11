# Backtest comparison standard

Every active report follows this contract:

- Ordinary ETF models use the canonical evaluation start `2008-06-02`.
- Comparisons that require UPRO use the universal start `2010-01-04`.
- A portfolio is initialized at the stated start-date open. Its first reported return
  is exactly zero; the first earned return is from that open to the next session's open.
- Every strategy and benchmark in one comparison uses the identical start and end.
- QQQ, SPY, and other buy-and-hold returns are constructed by the shared
  `open_to_open_returns` function.
- Strategy simulations are restarted by the shared `backtest_from_start` function.
- Active runners use the same adjusted-price files under `data/market_snapshot/`.
- Snapshot metadata records download time, covered dates, tickers, source, and SHA-256
  fingerprint. A run reuses the snapshot unless `--refresh-data` is supplied.
- Sharpe is annualized arithmetic mean daily return divided by daily standard deviation,
  using a zero risk-free rate. Reports must not compare it with a differently defined
  Sharpe without relabeling.

Archived experiment commits retain their original outputs for auditability. New summary
claims must be regenerated under this standard rather than copied from those archives.
