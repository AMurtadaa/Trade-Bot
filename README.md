# Trading Bot research project

This is a research and paper-trading project. It does not connect to Robinhood or
place real orders. The primary experiment is frozen at a 75% benchmark core and a
25% tactical sleeve; those percentages were chosen before evaluating this version.

This branch contains the best currently defended profile: the growth portfolio.
Run it directly with:

```powershell
.\.venv\Scripts\python.exe .\run_best_model.py
```

Runs reuse the frozen adjusted-price snapshot under `data/market_snapshot/`. To
explicitly replace it with newly downloaded data, run:

```powershell
.\.venv\Scripts\python.exe .\run_best_model.py --refresh-data
```

All active comparisons use the common dates and initialization rules documented in
[`BACKTEST_STANDARD.md`](BACKTEST_STANDARD.md).
The current authoritative cross-model headline table is in
[`STANDARDIZED_RESULTS.md`](STANDARDIZED_RESULTS.md); archived experiment headline
numbers should not be mixed with it.

See [`BEST_MODEL.md`](BEST_MODEL.md) for its selection evidence and limitations.

## Project structure

## First-time setup

From PowerShell in the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

The program downloads market data when a backtest runs, so an internet connection
is required.

### `portfolio_model.py` - the actual model

This is where the trading decisions are made. It contains:

- The diversified and technology ETF universes
- Permanent SPY and QQQ core allocations
- Momentum calculations over approximately 3, 6, and 12 months
- The 200-day trend filter
- Monthly asset selection
- Inverse-volatility position sizing
- Maximum position limits
- The `BIL` cash fallback

Change strategy rules here only after defining a proper new experiment.

### `backtest_engine.py` - the simulation engine

This file:

- Downloads adjusted historical prices
- Applies model weights to subsequent market returns
- Charges estimated trading costs
- Calculates return, CAGR, volatility, Sharpe, drawdown, and Calmar
- Identifies completed ETF trades
- Calculates win rate and profit factor
- Writes result CSVs and equity charts
- Lets holdings drift naturally between monthly rebalances
- Tests higher costs and a one-session execution delay

It evaluates decisions; it does not decide which ETFs to select.

### `run_backtest.py` - the program you run

This is the small command-line entry point that connects the model and backtest
engine, prints the report, and saves outputs.

Run both portfolios:

```powershell
.\.venv\Scripts\python.exe .\run_backtest.py
```

Run one portfolio:

```powershell
.\.venv\Scripts\python.exe .\run_backtest.py --profile diversified
.\.venv\Scripts\python.exe .\run_backtest.py --profile tech
```

Use a harsher transaction-cost assumption:

```powershell
.\.venv\Scripts\python.exe .\run_backtest.py --cost-bps 25
```

### `tests/test_portfolio.py` - automated correctness checks

The tests verify position caps, inverse-volatility weights, execution timing,
performance metrics, and completed-trade counting.

Run them with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s .\tests
```

### `data/` - generated results

For each portfolio, the program generates:

- `<profile>_portfolio_backtest.csv`: daily returns, costs, and equity values
- `<profile>_portfolio_weights.csv`: daily target allocations
- `<profile>_portfolio_equity.png`: strategy-versus-SPY chart
- `<profile>_tactical_only_backtest.csv`: the original tactical model control
- `<profile>_rolling_5y.csv`: rolling five-year performance versus the core
- `<profile>_regime_analysis.csv`: point-in-time bull/bear results

These files are regenerated whenever `run_backtest.py` runs.

## How the model works

The primary portfolios are:

- `diversified`: 75% permanently in SPY and 25% in a tactical sleeve selected
  from EFA, EEM, IEF, GLD, and DBC.
- `tech`: 75% permanently in QQQ and 25% in a tactical sleeve selected from SMH
  and IGV.

Once each month, the tactical sleeve:

1. Measures medium-term momentum, skipping the most recent month.
2. Removes assets trading below their 200-day moving average.
3. Selects the strongest eligible ETFs.
4. Gives less weight to more volatile ETFs when holding multiple candidates.
5. Enforces a maximum allocation per ETF.
6. Places unused sleeve allocation in the Treasury-bill ETF `BIL`.
7. Uses the previous close for the signal and the next monthly open for execution.

The program also displays the original tactical-only model, the proper core
benchmark, SPY where applicable, and an equal-weight buy-and-hold universe. It
reports rolling five-year outcomes, regimes defined using the prior close versus
the benchmark's 200-day average, four cost assumptions, and a one-session delay.

## Current interpretation

- The diversified primary model historically reduced volatility and drawdown but
  did not beat SPY's return. It is a defensive allocation, not demonstrated alpha.
- The technology primary model approximately matched QQQ's long-run CAGR with a
  somewhat better Sharpe ratio and drawdown, but beat QQQ in fewer than half of
  rolling five-year windows. It is not a proven edge.
- Recent three-year technology results contain very few completed sleeve trades
  and must not be treated as reliable evidence by themselves.

## What the project does not do

- It does not guarantee future profit.
- It does not place brokerage orders.
- It does not model taxes.
- It does not eliminate market losses.
- It does not prove a strategy is reliable from one backtest.

Paper trade and monitor the model for 6-12 months before considering any real-money
use. Do not add leverage, options, short selling, or automatic execution while the
system is still being validated.
