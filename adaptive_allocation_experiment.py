"""Evaluate a frozen dynamic tech allocation and a tactical trailing-stop overlay."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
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
)
from portfolio_model import (
    CASH_TICKER,
    CONFIGS,
    CORE_TACTICAL_CONFIGS,
    UNIVERSES,
    blend_core_and_tactical_weights,
    build_monthly_weights,
    compute_signals,
)
from run_backtest import (
    SNAPSHOT_DIR,
    comparison_row,
    print_detailed_results,
    print_execution_stress,
    print_regime_summary,
    print_rolling_summary,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "research" / "adaptive_allocation"
TACTICAL_ASSETS = ["SMH", "IGV"]
ALL_ASSETS = ["QQQ", *TACTICAL_ASSETS, CASH_TICKER]
COST_BPS = 10.0
TRAILING_STOP = 0.10


def monthly_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    months = index.to_period("M")
    return index[np.r_[True, months[1:] != months[:-1]]]


def build_adaptive_weights(closes: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Build the predeclared 0/15/40 percent tactical state machine."""
    prices = closes.reindex(columns=ALL_ASSETS)
    config = CORE_TACTICAL_CONFIGS["tech"]
    momentum, trend, _ = compute_signals(prices, ALL_ASSETS, config)
    weights = pd.DataFrame(np.nan, index=prices.index, columns=ALL_ASSETS)
    rebalances = monthly_dates(prices.index)

    valid = momentum[ALL_ASSETS].notna().all(axis=1)
    valid_dates = valid[valid].index
    if valid_dates.empty:
        raise RuntimeError("Not enough history for adaptive allocation signals.")
    first_signal = valid_dates[0]

    for date in rebalances:
        location = prices.index.get_loc(date)
        row = pd.Series(0.0, index=ALL_ASSETS)
        if location == 0:
            row[CASH_TICKER] = 1.0
            weights.loc[date] = row
            continue
        signal_date = prices.index[location - 1]
        scores = momentum.loc[signal_date]
        cash_score = scores[CASH_TICKER]
        eligible = [
            ticker
            for ticker in TACTICAL_ASSETS
            if bool(trend.loc[signal_date, ticker])
            and pd.notna(scores[ticker])
            and pd.notna(cash_score)
            and scores[ticker] > cash_score
        ]
        winner = max(eligible, key=lambda ticker: scores[ticker]) if eligible else None
        qqq_healthy = bool(trend.loc[signal_date, "QQQ"]) and (
            pd.notna(scores["QQQ"])
            and pd.notna(cash_score)
            and scores["QQQ"] > cash_score
        )

        if winner is not None:
            tactical_weight = 0.40 if scores[winner] > scores["QQQ"] else 0.15
            row["QQQ"] = 1.0 - tactical_weight
            row[winner] = tactical_weight
        elif qqq_healthy:
            row["QQQ"] = 1.0
        else:
            row["QQQ"] = 0.60
            row[CASH_TICKER] = 0.40
        weights.loc[date] = row

    weights = weights.ffill().fillna(0.0)
    evaluation_dates = rebalances[rebalances > first_signal]
    if evaluation_dates.empty:
        raise RuntimeError("Not enough post-warmup history for adaptive allocation.")
    return weights, evaluation_dates[0]


def apply_tactical_trailing_stop(
    base_weights: pd.DataFrame,
    closes: pd.DataFrame,
    stop_fraction: float = TRAILING_STOP,
) -> pd.DataFrame:
    """Exit the tactical portion next open after a close breaches its trailing stop."""
    if not 0.0 < stop_fraction < 1.0:
        raise ValueError("stop_fraction must be between zero and one.")
    prices = closes.reindex(index=base_weights.index, columns=base_weights.columns)
    rebalance_set = set(monthly_dates(base_weights.index))
    output = pd.DataFrame(0.0, index=base_weights.index, columns=base_weights.columns)
    current = base_weights.iloc[0].copy()
    held_ticker: str | None = None
    peak = np.nan

    for position, date in enumerate(base_weights.index):
        if date in rebalance_set:
            current = base_weights.loc[date].copy()
            held = [ticker for ticker in TACTICAL_ASSETS if current.get(ticker, 0.0) > 0.0]
            held_ticker = held[0] if held else None
            peak = np.nan
        elif held_ticker is not None and position > 0 and np.isfinite(peak):
            previous_close = prices.iloc[position - 1][held_ticker]
            if np.isfinite(previous_close) and previous_close <= peak * (1.0 - stop_fraction):
                exited_weight = float(current[held_ticker])
                current[held_ticker] = 0.0
                current[CASH_TICKER] += exited_weight
                held_ticker = None
                peak = np.nan

        output.loc[date] = current
        if held_ticker is not None:
            close = prices.loc[date, held_ticker]
            if np.isfinite(close):
                peak = close if not np.isfinite(peak) else max(peak, close)

    return output


def paired_block_bootstrap(
    strategy: pd.Series,
    benchmark: pd.Series,
    samples: int = 2_000,
    block_days: int = 21,
    seed: int = 20260811,
) -> dict[str, float]:
    aligned = pd.concat(
        [strategy.rename("strategy"), benchmark.rename("benchmark")], axis=1
    ).dropna()
    values = aligned.to_numpy()
    length = len(values)
    starts = np.arange(length - block_days + 1)
    blocks = int(np.ceil(length / block_days))
    rng = np.random.default_rng(seed)
    differences = np.empty(samples)
    for sample in range(samples):
        chosen = rng.choice(starts, size=blocks, replace=True)
        indices = np.concatenate([np.arange(start, start + block_days) for start in chosen])[:length]
        draw = values[indices]
        differences[sample] = (draw[:, 0].mean() - draw[:, 1].mean()) * 252.0
    lower, median, upper = np.quantile(differences, [0.025, 0.5, 0.975])
    return {
        "annual_mean_diff_p025": float(lower),
        "annual_mean_diff_median": float(median),
        "annual_mean_diff_p975": float(upper),
    }


def rolling_summary(
    strategy: pd.Series, benchmark: pd.Series, window_days: int
) -> dict[str, float]:
    aligned = pd.concat(
        [strategy.rename("strategy"), benchmark.rename("benchmark")], axis=1
    ).dropna()
    equity = (1.0 + aligned).cumprod()
    differences = (
        equity.div(equity.shift(window_days))
        .pow(252.0 / window_days)
        .sub(1.0)
        .dropna()
    )
    excess = differences["strategy"] - differences["benchmark"]
    return {
        "windows": float(len(excess)),
        "win_rate": float(excess.gt(0.0).mean()),
        "median_cagr_difference": float(excess.median()),
        "worst_cagr_difference": float(excess.min()),
    }


def period_metrics(
    returns: pd.Series, periods: dict[str, tuple[pd.Timestamp, pd.Timestamp]]
) -> dict[str, dict[str, float]]:
    return {
        period: performance_metrics(returns.loc[start:end])
        for period, (start, end) in periods.items()
    }


def promotion_checks(
    candidate: dict[str, dict[str, float]],
    incumbent: dict[str, dict[str, float]],
    benchmark: dict[str, dict[str, float]],
    bootstrap: dict[str, float],
) -> dict[str, bool]:
    checks = {
        "full_cagr_above_qqq": candidate["full"]["cagr"] > benchmark["full"]["cagr"],
        "full_cagr_above_incumbent": candidate["full"]["cagr"] > incumbent["full"]["cagr"],
        "full_sharpe_above_qqq": candidate["full"]["sharpe"] > benchmark["full"]["sharpe"],
        "full_sharpe_above_incumbent": candidate["full"]["sharpe"] > incumbent["full"]["sharpe"],
        "drawdown_no_worse_than_qqq": (
            candidate["full"]["max_drawdown"] >= benchmark["full"]["max_drawdown"]
        ),
        "2020_2024_cagr_above_qqq": (
            candidate["2020_2024"]["cagr"] > benchmark["2020_2024"]["cagr"]
        ),
        "2025_present_cagr_above_qqq": (
            candidate["2025_present"]["cagr"] > benchmark["2025_present"]["cagr"]
        ),
        "bootstrap_lower_bound_positive": bootstrap["annual_mean_diff_p025"] > 0.0,
    }
    checks["promote"] = all(checks.values())
    return checks


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh-data",
        action="store_true",
        help="Replace the shared frozen market snapshot before running.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    download_assets = {CASH_TICKER, "SPY"}
    for universe in UNIVERSES.values():
        download_assets.update(universe)
    opens, closes = load_market_data_snapshot(
        sorted(download_assets),
        start="2007-01-01",
        snapshot_dir=SNAPSHOT_DIR,
        refresh=args.refresh_data,
    )
    adaptive, adaptive_start = build_adaptive_weights(closes)
    incumbent_sleeve, incumbent_start = build_monthly_weights(
        closes.reindex(columns=[*TACTICAL_ASSETS, CASH_TICKER]),
        TACTICAL_ASSETS,
        CORE_TACTICAL_CONFIGS["tech"],
    )
    evaluation_start = max(
        adaptive_start, incumbent_start, CANONICAL_EVALUATION_START
    )
    weights = {
        "incumbent_75_25": blend_core_and_tactical_weights(
            incumbent_sleeve, "QQQ", 0.75
        ).loc[evaluation_start:],
        "fixed_60_40": blend_core_and_tactical_weights(
            incumbent_sleeve, "QQQ", 0.60
        ).loc[evaluation_start:],
        "adaptive": adaptive.loc[evaluation_start:],
        "adaptive_stop": apply_tactical_trailing_stop(adaptive, closes).loc[evaluation_start:],
    }
    results = {
        model: backtest_from_start(
            opens.reindex(index=target.index, columns=target.columns),
            target,
            evaluation_start,
            COST_BPS,
        )
        for model, target in weights.items()
    }
    qqq_returns = open_to_open_returns(opens["QQQ"], evaluation_start)
    spy_returns = open_to_open_returns(opens["SPY"], evaluation_start)
    original_weights, _ = build_monthly_weights(
        closes.reindex(columns=[*UNIVERSES["tech"], CASH_TICKER]),
        UNIVERSES["tech"],
        CONFIGS["tech"],
    )
    original_weights = original_weights.loc[evaluation_start:]
    original_result = backtest_from_start(
        opens.reindex(index=original_weights.index, columns=original_weights.columns),
        original_weights,
        evaluation_start,
        COST_BPS,
    )
    equal_weight_returns = equal_weight_buy_hold_returns(
        opens, UNIVERSES["tech"], evaluation_start
    )
    end = qqq_returns.index[-1]
    periods = {
        "development": (evaluation_start, pd.Timestamp("2014-12-31")),
        "validation": (pd.Timestamp("2015-01-01"), pd.Timestamp("2019-12-31")),
        "2020_2024": (pd.Timestamp("2020-01-01"), pd.Timestamp("2024-12-31")),
        "2025_present": (pd.Timestamp("2025-01-01"), end),
        "full": (evaluation_start, end),
    }
    metrics = {
        model: period_metrics(result["strategy_return"], periods)
        for model, result in results.items()
    }
    metrics["original_tactical_only"] = period_metrics(
        original_result["strategy_return"], periods
    )
    metrics["equal_weight_tech"] = period_metrics(equal_weight_returns, periods)
    metrics["qqq_buy_hold"] = period_metrics(qqq_returns, periods)
    metrics["spy_buy_hold"] = period_metrics(spy_returns, periods)
    diagnostics: dict[str, dict[str, dict[str, float]]] = {}
    gates: dict[str, dict[str, bool]] = {}
    for model in ("adaptive", "adaptive_stop"):
        returns = results[model]["strategy_return"]
        bootstrap = paired_block_bootstrap(returns, qqq_returns)
        diagnostics[model] = {
            "bootstrap": bootstrap,
            "rolling_3y": rolling_summary(returns, qqq_returns, 756),
            "rolling_5y": rolling_summary(returns, qqq_returns, 1260),
        }
        gates[model] = promotion_checks(
            metrics[model], metrics["incumbent_75_25"], metrics["qqq_buy_hold"], bootstrap
        )

    passed = [model for model in ("adaptive", "adaptive_stop") if gates[model]["promote"]]
    selected = max(passed, key=lambda model: metrics[model]["full"]["sharpe"]) if passed else None

    metric_rows = [
        {"model": model, "period": period, **values}
        for model, period_values in metrics.items()
        for period, values in period_values.items()
    ]
    gate_rows = [
        {"model": model, "check": check, "passes": passes}
        for model, checks in gates.items()
        for check, passes in checks.items()
    ]
    diagnostic_rows = [
        {"model": model, "diagnostic": diagnostic, "metric": key, "value": value}
        for model, model_diagnostics in diagnostics.items()
        for diagnostic, values in model_diagnostics.items()
        for key, value in values.items()
    ]
    stress_rows = []
    for model in ("adaptive", "adaptive_stop"):
        target = weights[model]
        for cost in (0.0, 10.0, 25.0, 50.0):
            stressed = backtest_from_start(
                opens.reindex(index=target.index, columns=target.columns),
                target,
                evaluation_start,
                cost,
            )
            stress_rows.append(
                {"model": model, "scenario": f"{cost:.0f} bps", **performance_metrics(stressed["strategy_return"])}
            )
        delayed = backtest_from_start(
            opens.reindex(index=target.index, columns=target.columns),
            target,
            evaluation_start,
            COST_BPS,
            execution_delay_days=1,
        )
        stress_rows.append(
            {"model": model, "scenario": "10 bps + 1-day delay", **performance_metrics(delayed["strategy_return"])}
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(metric_rows).to_csv(OUTPUT_DIR / "metrics.csv", index=False)
    pd.DataFrame(gate_rows).to_csv(OUTPUT_DIR / "promotion_gates.csv", index=False)
    pd.DataFrame(diagnostic_rows).to_csv(OUTPUT_DIR / "robustness.csv", index=False)
    pd.DataFrame(stress_rows).to_csv(OUTPUT_DIR / "execution_stress.csv", index=False)
    pd.DataFrame(
        {
            **{model: result["strategy_return"] for model, result in results.items()},
            "qqq_buy_hold": qqq_returns,
        }
    ).to_csv(OUTPUT_DIR / "daily_returns.csv", index_label="Date")
    for model, target in weights.items():
        target.to_csv(OUTPUT_DIR / f"{model}_weights.csv", index_label="Date")

    adaptive_returns = results["adaptive"]["strategy_return"]
    recent_start = max(evaluation_start, end - pd.DateOffset(years=3))
    tactical_trade_weights = weights["adaptive"][[*TACTICAL_ASSETS, CASH_TICKER]]
    tactical_trades = completed_asset_trades(
        opens.reindex(
            index=tactical_trade_weights.index,
            columns=tactical_trade_weights.columns,
        ),
        tactical_trade_weights,
        COST_BPS,
    )
    full_trades = tactical_trades[
        tactical_trades["entry_date"].ge(evaluation_start)
        & tactical_trades["exit_date"].le(end)
    ]
    recent_trades = tactical_trades[
        tactical_trades["entry_date"].ge(recent_start)
        & tactical_trades["exit_date"].le(end)
    ]
    rolling = rolling_cagr_comparison(adaptive_returns, qqq_returns)
    regimes = regime_performance(adaptive_returns, qqq_returns, closes["QQQ"])

    print(f"\n{'=' * 86}")
    print(
        "ADAPTIVE TECH ALLOCATION | 0% / 15% / 40% tactical sleeve | "
        f"begins {evaluation_start.date()}"
    )
    print(f"{'=' * 86}")

    comparisons = [
        comparison_row("Adaptive allocation (primary)", adaptive_returns),
        comparison_row(
            "Current fixed 75/25",
            results["incumbent_75_25"]["strategy_return"],
        ),
        comparison_row(
            "Fixed 60/40 sleeve experiment",
            results["fixed_60_40"]["strategy_return"],
        ),
        comparison_row(
            "Adaptive + 10% trailing stop",
            results["adaptive_stop"]["strategy_return"],
        ),
        comparison_row("Original tactical-only", original_result["strategy_return"]),
        comparison_row("QQQ buy & hold", qqq_returns),
        comparison_row("Equal-weight tech buy & hold", equal_weight_returns),
        comparison_row("SPY buy & hold", spy_returns),
    ]
    print("\nLIKE-FOR-LIKE COMPARISON")
    print(pd.DataFrame(comparisons).to_string(index=False))

    print_detailed_results(
        "FULL-PERIOD ADAPTIVE",
        adaptive_returns,
        qqq_returns,
        "QQQ",
        full_trades,
        results["adaptive"]["turnover"].mean() * 252.0,
    )
    print_detailed_results(
        "RECENT 3-YEAR ADAPTIVE",
        adaptive_returns.loc[recent_start:],
        qqq_returns.loc[recent_start:],
        "QQQ",
        recent_trades,
        results["adaptive"].loc[recent_start:, "turnover"].mean() * 252.0,
    )

    period_rows = []
    display_periods = ("development", "validation", "2020_2024", "2025_present")
    for period in display_periods:
        for model, label in (
            ("adaptive", "Adaptive"),
            ("incumbent_75_25", "Fixed 75/25"),
            ("fixed_60_40", "Fixed 60/40"),
            ("adaptive_stop", "Adaptive + stop"),
            ("qqq_buy_hold", "QQQ"),
        ):
            values = metrics[model][period]
            period_rows.append(
                {
                    "Period": period.replace("_", "-"),
                    "Portfolio": label,
                    "CAGR": f"{values['cagr'] * 100:.2f}%",
                    "Sharpe": f"{values['sharpe']:.2f}",
                    "Max DD": f"{values['max_drawdown'] * 100:.2f}%",
                }
            )
    print("\nPERIOD-BY-PERIOD COMPARISON")
    print(pd.DataFrame(period_rows).to_string(index=False))

    print_rolling_summary(rolling)
    print_regime_summary(regimes, "QQQ")
    print_execution_stress(
        opens.reindex(index=weights["adaptive"].index, columns=weights["adaptive"].columns),
        weights["adaptive"],
        evaluation_start,
        COST_BPS,
    )

    print("\nPRECOMMITTED PROMOTION AND UNCERTAINTY")
    for model in ("adaptive", "adaptive_stop"):
        print(f"  {model:18} {'PASS' if gates[model]['promote'] else 'FAIL'}")
        for check, passed_check in gates[model].items():
            if check != "promote":
                print(f"    {check:38} {'PASS' if passed_check else 'FAIL'}")
        interval = diagnostics[model]["bootstrap"]
        print(
            f"    annual mean advantage 95% interval: {interval['annual_mean_diff_p025'] * 100:.2f}% "
            f"to {interval['annual_mean_diff_p975'] * 100:.2f}%"
        )
    print(f"  Selected replacement: {selected or 'NONE (paper-track adaptive)'}")

    print("\nLATEST TARGET ALLOCATIONS")
    for model in ("adaptive", "adaptive_stop"):
        latest = weights[model].iloc[-1]
        holdings = ", ".join(
            f"{ticker} {value * 100:.1f}%"
            for ticker, value in latest[latest.gt(0.0001)].sort_values(ascending=False).items()
        )
        print(f"  {model:18}: {holdings}")
    print(f"\nArtifacts saved under: {OUTPUT_DIR}")
    print("Research only: paper trade before considering real money.")


if __name__ == "__main__":
    main()
