"""Run the frozen core-plus-tactical portfolio research experiment."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from backtest_engine import (
    CANONICAL_EVALUATION_START,
    backtest_from_start,
    completed_asset_trades,
    equal_weight_buy_hold_returns,
    load_market_data_snapshot,
    open_to_open_returns,
    performance_metrics,
    regime_performance,
    rolling_cagr_comparison,
    save_outputs,
    trade_metrics,
)
from portfolio_model import (
    CASH_TICKER,
    CONFIGS,
    CORE_TACTICAL_CONFIGS,
    CORE_TICKERS,
    CORE_WEIGHT,
    TACTICAL_UNIVERSES,
    UNIVERSES,
    blend_core_and_tactical_weights,
    build_monthly_weights,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "data"
SNAPSHOT_DIR = OUTPUT_DIR / "market_snapshot"
COST_STRESS_BPS = (0.0, 10.0, 25.0, 50.0)


def print_detailed_results(
    title: str,
    strategy_returns: pd.Series,
    benchmark_returns: pd.Series,
    benchmark_name: str,
    trades: pd.DataFrame,
    annual_turnover: float,
) -> None:
    strategy = performance_metrics(strategy_returns)
    benchmark = performance_metrics(benchmark_returns)
    trade_stats = trade_metrics(trades)

    print(f"\n================ {title} BACKTEST RESULTS ================")
    print(f"Strategy Return       : {strategy['total_return'] * 100:.2f}%")
    print(f"{benchmark_name + ' Return':<22}: {benchmark['total_return'] * 100:.2f}%")
    print(f"Strategy CAGR         : {strategy['cagr'] * 100:.2f}%")
    print(f"{benchmark_name + ' CAGR':<22}: {benchmark['cagr'] * 100:.2f}%")
    print(f"Annual Volatility     : {strategy['volatility'] * 100:.2f}%")
    print(f"Sharpe Ratio          : {strategy['sharpe']:.2f}")
    print(f"Max Drawdown          : {strategy['max_drawdown'] * 100:.2f}%")
    print(f"Calmar Ratio          : {strategy['calmar']:.2f}")
    print(f"Sleeve Trade Win Rate : {trade_stats['win_rate'] * 100:.2f}%")
    print(f"Sleeve Profit Factor  : {trade_stats['profit_factor']:.2f}")
    print(f"Completed Sleeve Trades: {trade_stats['completed_trades']}")
    print(f"Annual Turnover       : {annual_turnover:.2f}x")
    print("==========================================================")


def comparison_row(name: str, returns: pd.Series) -> dict[str, str]:
    metrics = performance_metrics(returns)
    return {
        "Portfolio": name,
        "CAGR": f"{metrics['cagr'] * 100:.2f}%",
        "Sharpe": f"{metrics['sharpe']:.2f}",
        "Max DD": f"{metrics['max_drawdown'] * 100:.2f}%",
        "Total Return": f"{metrics['total_return'] * 100:.2f}%",
    }


def print_rolling_summary(rolling: pd.DataFrame) -> None:
    if rolling.empty:
        print("Not enough history for rolling five-year analysis.")
        return
    print("\nROLLING 5-YEAR RESULTS VS CORE BENCHMARK")
    print(f"Windows beating benchmark : {(rolling['excess'] > 0).mean() * 100:.1f}%")
    print(f"Worst annualized excess   : {rolling['excess'].min() * 100:.2f}%")
    print(f"Median annualized excess  : {rolling['excess'].median() * 100:.2f}%")
    print(f"Best annualized excess    : {rolling['excess'].max() * 100:.2f}%")


def print_regime_summary(regimes: pd.DataFrame, benchmark_name: str) -> None:
    display = regimes.copy()
    display["Strategy Return"] = display["strategy_return"].map(lambda value: f"{value * 100:.2f}%")
    display[f"{benchmark_name} Return"] = display["benchmark_return"].map(
        lambda value: f"{value * 100:.2f}%"
    )
    display["Strategy Vol"] = display["strategy_volatility"].map(lambda value: f"{value * 100:.2f}%")
    display[f"{benchmark_name} Vol"] = display["benchmark_volatility"].map(
        lambda value: f"{value * 100:.2f}%"
    )
    columns = [
        "Regime",
        "Days",
        "Strategy Return",
        f"{benchmark_name} Return",
        "Strategy Vol",
        f"{benchmark_name} Vol",
    ]
    print("\nPOINT-IN-TIME MARKET REGIMES (prior close vs 200-day average)")
    print(display[columns].to_string(index=False))


def print_execution_stress(
    opens: pd.DataFrame,
    weights: pd.DataFrame,
    evaluation_start: pd.Timestamp,
    default_cost_bps: float,
) -> None:
    rows = []
    for cost_bps in COST_STRESS_BPS:
        result = backtest_from_start(
            opens, weights, evaluation_start, cost_bps=cost_bps
        )
        metrics = performance_metrics(result.loc[evaluation_start:, "strategy_return"])
        rows.append(
            {
                "Scenario": f"{cost_bps:.0f} bps cost",
                "CAGR": f"{metrics['cagr'] * 100:.2f}%",
                "Sharpe": f"{metrics['sharpe']:.2f}",
                "Max DD": f"{metrics['max_drawdown'] * 100:.2f}%",
            }
        )

    delayed = backtest_from_start(
        opens,
        weights,
        evaluation_start,
        cost_bps=default_cost_bps,
        execution_delay_days=1,
    )
    delayed_metrics = performance_metrics(delayed.loc[evaluation_start:, "strategy_return"])
    rows.append(
        {
            "Scenario": f"{default_cost_bps:.0f} bps + 1-day delay",
            "CAGR": f"{delayed_metrics['cagr'] * 100:.2f}%",
            "Sharpe": f"{delayed_metrics['sharpe']:.2f}",
            "Max DD": f"{delayed_metrics['max_drawdown'] * 100:.2f}%",
        }
    )
    print("\nEXECUTION ROBUSTNESS")
    print(pd.DataFrame(rows).to_string(index=False))


def run_profile(
    profile: str,
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    cost_bps: float | None,
) -> None:
    core_ticker = CORE_TICKERS[profile]
    default_config = CORE_TACTICAL_CONFIGS[profile]
    config = type(default_config)(
        top_n=default_config.top_n,
        max_weight=default_config.max_weight,
        cost_bps=default_config.cost_bps if cost_bps is None else cost_bps,
    )

    sleeve_assets = TACTICAL_UNIVERSES[profile]
    sleeve_required = sleeve_assets + [CASH_TICKER]
    sleeve_weights, signal_start = build_monthly_weights(
        closes.reindex(columns=sleeve_required), sleeve_assets, config
    )
    evaluation_start = max(signal_start, CANONICAL_EVALUATION_START)
    core_tactical_weights = blend_core_and_tactical_weights(
        sleeve_weights, core_ticker, CORE_WEIGHT
    )
    primary_opens = opens.reindex(columns=core_tactical_weights.columns)
    primary_results = backtest_from_start(
        primary_opens, core_tactical_weights, evaluation_start, config.cost_bps
    )

    # Preserve the original all-tactical model as a transparent comparison.
    old_assets = UNIVERSES[profile]
    old_config = CONFIGS[profile]
    tactical_weights, _ = build_monthly_weights(
        closes.reindex(columns=old_assets + [CASH_TICKER]), old_assets, old_config
    )
    tactical_results = backtest_from_start(
        opens.reindex(columns=tactical_weights.columns),
        tactical_weights,
        evaluation_start,
        config.cost_bps,
    )

    core_returns = open_to_open_returns(opens[core_ticker], evaluation_start)
    spy_returns = open_to_open_returns(opens["SPY"], evaluation_start)
    static_returns = equal_weight_buy_hold_returns(opens, UNIVERSES[profile], evaluation_start)
    strategy_returns = primary_results["strategy_return"]
    recent_start = max(evaluation_start, primary_results.index[-1] - pd.DateOffset(years=3))

    sleeve_trades = completed_asset_trades(
        opens.reindex(
            index=sleeve_weights.loc[evaluation_start:].index,
            columns=sleeve_weights.columns,
        ),
        sleeve_weights.loc[evaluation_start:],
        config.cost_bps,
    )
    full_trades = sleeve_trades[
        sleeve_trades["entry_date"].ge(evaluation_start)
        & sleeve_trades["exit_date"].le(primary_results.index[-1])
    ]
    recent_trades = sleeve_trades[
        sleeve_trades["entry_date"].ge(recent_start)
        & sleeve_trades["exit_date"].le(primary_results.index[-1])
    ]

    print(f"\n{'=' * 86}")
    print(
        f"{profile.upper()} CORE + TACTICAL | {CORE_WEIGHT * 100:.0f}% {core_ticker} core "
        f"+ {(1 - CORE_WEIGHT) * 100:.0f}% sleeve | begins {evaluation_start.date()}"
    )
    print(f"{'=' * 86}")

    comparisons = [
        comparison_row("Core + tactical (primary)", strategy_returns),
        comparison_row(
            "Original tactical-only",
            tactical_results["strategy_return"],
        ),
        comparison_row(f"{core_ticker} buy & hold", core_returns),
        comparison_row("Equal-weight universe buy & hold", static_returns),
    ]
    if core_ticker != "SPY":
        comparisons.append(comparison_row("SPY buy & hold", spy_returns))
    print("\nLIKE-FOR-LIKE COMPARISON")
    print(pd.DataFrame(comparisons).to_string(index=False))

    print_detailed_results(
        "FULL-PERIOD",
        strategy_returns,
        core_returns,
        core_ticker,
        full_trades,
        primary_results["turnover"].mean() * 252.0,
    )
    print_detailed_results(
        "RECENT 3-YEAR",
        primary_results.loc[recent_start:, "strategy_return"],
        core_returns.loc[recent_start:],
        core_ticker,
        recent_trades,
        primary_results.loc[recent_start:, "turnover"].mean() * 252.0,
    )

    rolling = rolling_cagr_comparison(strategy_returns, core_returns)
    regimes = regime_performance(
        strategy_returns,
        core_returns,
        closes[core_ticker],
    )
    print_rolling_summary(rolling)
    print_regime_summary(regimes, core_ticker)
    print_execution_stress(primary_opens, core_tactical_weights, evaluation_start, config.cost_bps)

    latest = core_tactical_weights.iloc[-1]
    latest = latest[latest > 0.0001].sort_values(ascending=False)
    print("\nLatest target allocation:")
    for ticker, weight in latest.items():
        print(f"  {ticker:>4}: {weight * 100:5.1f}%")

    benchmarks = {f"{core_ticker} buy hold": core_returns, "Equal weight universe": static_returns}
    if core_ticker != "SPY":
        benchmarks["SPY buy hold"] = spy_returns
    save_outputs(
        OUTPUT_DIR,
        profile,
        primary_results,
        core_tactical_weights,
        benchmarks,
        evaluation_start,
    )
    tactical_results.to_csv(
        OUTPUT_DIR / f"{profile}_tactical_only_backtest.csv", index_label="Date"
    )
    rolling.to_csv(OUTPUT_DIR / f"{profile}_rolling_5y.csv", index_label="Date")
    regimes.to_csv(OUTPUT_DIR / f"{profile}_regime_analysis.csv", index=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["all", *UNIVERSES], default="all")
    parser.add_argument("--start", default="2007-01-01", help="Download start date (YYYY-MM-DD).")
    parser.add_argument("--cost-bps", type=float, default=None, help="Primary one-way cost in bps.")
    parser.add_argument(
        "--refresh-data",
        action="store_true",
        help="Replace the frozen market snapshot with a fresh Yahoo Finance download.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    profiles = list(UNIVERSES) if args.profile == "all" else [args.profile]
    tickers = [CASH_TICKER, "SPY"]
    # Always snapshot the complete ordinary ETF universe so every runner uses the
    # same price file even when only one profile is requested.
    for profile in UNIVERSES:
        tickers.extend(UNIVERSES[profile])
        tickers.extend(TACTICAL_UNIVERSES[profile])
        tickers.append(CORE_TICKERS[profile])

    opens, closes = load_market_data_snapshot(
        tickers,
        args.start,
        SNAPSHOT_DIR,
        refresh=args.refresh_data,
    )
    for profile in profiles:
        run_profile(profile, opens, closes, args.cost_bps)

    print(f"\nCharts, diagnostics, daily results, and weights saved under: {OUTPUT_DIR}")
    print("Research only: paper trade and monitor before considering real money.")


if __name__ == "__main__":
    main()
