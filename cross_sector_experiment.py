"""Test frozen cross-sector adaptive beta-riding and a separate ATR stop overlay."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from adaptive_allocation_experiment import (
    apply_tactical_trailing_stop,
    build_adaptive_weights,
    paired_block_bootstrap,
    period_metrics,
    rolling_summary,
)
from backtest_engine import (
    CANONICAL_EVALUATION_START,
    backtest_from_start,
    completed_asset_trades,
    download_adjusted_ohlc,
    equal_weight_buy_hold_returns,
    load_market_data_snapshot,
    open_to_open_returns,
    performance_metrics,
    regime_performance,
    rolling_cagr_comparison,
)
from portfolio_model import (
    CASH_TICKER,
    CORE_TACTICAL_CONFIGS,
    UNIVERSES,
    blend_core_and_tactical_weights,
    build_monthly_weights,
    capped_inverse_volatility,
    compute_signals,
)
from run_backtest import (
    SNAPSHOT_DIR as SHARED_SNAPSHOT_DIR,
    comparison_row,
    print_detailed_results,
    print_execution_stress,
    print_regime_summary,
    print_rolling_summary,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "research" / "cross_sector"
SECTOR_SNAPSHOT_DIR = OUTPUT_DIR / "market_snapshot"
SECTOR_ASSETS = ["SMH", "IGV", "XLI", "XLV", "XLF", "XLE", "ITA"]
BASE_ASSETS = ["QQQ", *SECTOR_ASSETS, CASH_TICKER]
COST_BPS = 10.0
ATR_DAYS = 14
ATR_MULTIPLE = 3.0


def monthly_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    months = index.to_period("M")
    return index[np.r_[True, months[1:] != months[:-1]]]


def load_cross_sector_snapshot(
    refresh: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Preserve shared controls while adding frozen adjusted sector OHLC data."""
    paths = {
        field: SECTOR_SNAPSHOT_DIR / f"adjusted_{field}.csv"
        for field in ("opens", "highs", "lows", "closes")
    }
    if all(path.exists() for path in paths.values()) and not refresh:
        matrices = [
            pd.read_csv(paths[field], index_col="Date", parse_dates=True)
            for field in ("opens", "highs", "lows", "closes")
        ]
        fingerprint = hashlib.sha256(
            b"".join(paths[field].read_bytes() for field in paths)
        ).hexdigest()[:16]
        print(
            f"Using frozen cross-sector snapshot through {matrices[0].index[-1].date()} "
            f"| fingerprint {fingerprint}"
        )
        return tuple(matrices)  # type: ignore[return-value]

    shared_tickers = {CASH_TICKER, "SPY"}
    for universe in UNIVERSES.values():
        shared_tickers.update(universe)
    shared_opens, shared_closes = load_market_data_snapshot(
        sorted(shared_tickers),
        start="2007-01-01",
        snapshot_dir=SHARED_SNAPSHOT_DIR,
        refresh=False,
    )
    sector_opens, sector_highs, sector_lows, sector_closes = download_adjusted_ohlc(
        SECTOR_ASSETS, start="2007-01-01"
    )
    index = shared_opens.index
    opens = shared_opens.copy()
    closes = shared_closes.copy()
    for ticker in SECTOR_ASSETS:
        if ticker not in opens.columns:
            opens[ticker] = sector_opens[ticker].reindex(index)
            closes[ticker] = sector_closes[ticker].reindex(index)
    highs = sector_highs.reindex(index=index, columns=SECTOR_ASSETS)
    lows = sector_lows.reindex(index=index, columns=SECTOR_ASSETS)
    opens = opens.sort_index().sort_index(axis=1)
    closes = closes.sort_index().sort_index(axis=1)

    SECTOR_SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    matrices = {"opens": opens, "highs": highs, "lows": lows, "closes": closes}
    for field, matrix in matrices.items():
        matrix.to_csv(paths[field], index_label="Date")
    fingerprint = hashlib.sha256(
        b"".join(paths[field].read_bytes() for field in paths)
    ).hexdigest()
    metadata = {
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "first_session": index[0].date().isoformat(),
        "last_session": index[-1].date().isoformat(),
        "sector_tickers": SECTOR_ASSETS,
        "sha256": fingerprint,
        "shared_control_snapshot": "399b7917ca61b3a9",
        "source": "Yahoo Finance via yfinance; auto_adjust=True",
    }
    (SECTOR_SNAPSHOT_DIR / "metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Saved frozen cross-sector snapshot through {index[-1].date()} "
        f"| fingerprint {fingerprint[:16]}"
    )
    return opens, highs, lows, closes


def build_cross_sector_weights(closes: pd.DataFrame) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Build the frozen cross-sector 0/15/40 beta-riding allocation."""
    prices = closes.reindex(columns=BASE_ASSETS)
    config = CORE_TACTICAL_CONFIGS["tech"]
    momentum, trend, volatility = compute_signals(prices, BASE_ASSETS, config)
    weights = pd.DataFrame(np.nan, index=prices.index, columns=BASE_ASSETS)
    rebalances = monthly_dates(prices.index)
    valid = momentum[BASE_ASSETS].notna().all(axis=1)
    valid_dates = valid[valid].index
    if valid_dates.empty:
        raise RuntimeError("Not enough history for cross-sector signals.")
    first_signal = valid_dates[0]

    for date in rebalances:
        location = prices.index.get_loc(date)
        row = pd.Series(0.0, index=BASE_ASSETS)
        if location == 0:
            row[CASH_TICKER] = 1.0
            weights.loc[date] = row
            continue
        signal_date = prices.index[location - 1]
        scores = momentum.loc[signal_date]
        cash_score = scores[CASH_TICKER]
        eligible = [
            ticker
            for ticker in SECTOR_ASSETS
            if bool(trend.loc[signal_date, ticker])
            and pd.notna(scores[ticker])
            and pd.notna(cash_score)
            and pd.notna(volatility.loc[signal_date, ticker])
            and scores[ticker] > cash_score
        ]
        ranked = sorted(eligible, key=lambda ticker: scores[ticker], reverse=True)[:2]
        qqq_healthy = bool(trend.loc[signal_date, "QQQ"]) and (
            pd.notna(scores["QQQ"])
            and pd.notna(cash_score)
            and scores["QQQ"] > cash_score
        )
        if ranked:
            budget = 0.40 if scores[ranked[0]] > scores["QQQ"] else 0.15
            sleeve_cap = min(1.0, 0.25 / budget)
            sleeve = capped_inverse_volatility(
                volatility.loc[signal_date, ranked], cap=sleeve_cap
            ).mul(budget)
            row.loc[sleeve.index] = sleeve
            row["QQQ"] = 1.0 - sleeve.sum()
        elif qqq_healthy:
            row["QQQ"] = 1.0
        else:
            row["QQQ"] = 0.60
            row[CASH_TICKER] = 0.40
        weights.loc[date] = row

    weights = weights.ffill().fillna(0.0)
    evaluation_dates = rebalances[rebalances > first_signal]
    if evaluation_dates.empty:
        raise RuntimeError("Not enough post-warmup history for cross-sector evaluation.")
    return weights, max(evaluation_dates[0], CANONICAL_EVALUATION_START)


def average_true_range(
    highs: pd.DataFrame,
    lows: pd.DataFrame,
    closes: pd.DataFrame,
    days: int = ATR_DAYS,
) -> pd.DataFrame:
    """Calculate simple rolling ATR from adjusted OHLC data."""
    previous_close = closes.shift(1)
    candidates = [
        highs.sub(lows).to_numpy(dtype=float),
        highs.sub(previous_close).abs().to_numpy(dtype=float),
        lows.sub(previous_close).abs().to_numpy(dtype=float),
    ]
    true_range = pd.DataFrame(
        np.maximum.reduce(candidates), index=highs.index, columns=highs.columns
    )
    return true_range.rolling(days).mean()


def apply_atr_stop(
    base_weights: pd.DataFrame,
    highs: pd.DataFrame,
    lows: pd.DataFrame,
    closes: pd.DataFrame,
    atr_days: int = ATR_DAYS,
    atr_multiple: float = ATR_MULTIPLE,
) -> pd.DataFrame:
    """Exit tactical positions next open after a prior-close 3xATR breach."""
    if atr_days <= 0 or atr_multiple <= 0.0:
        raise ValueError("ATR days and multiple must be positive.")
    sector_closes = closes.reindex(index=base_weights.index, columns=SECTOR_ASSETS)
    atr = average_true_range(
        highs.reindex(index=base_weights.index, columns=SECTOR_ASSETS),
        lows.reindex(index=base_weights.index, columns=SECTOR_ASSETS),
        sector_closes,
        atr_days,
    )
    qqq = closes["QQQ"].reindex(base_weights.index)
    qqq_average = qqq.rolling(200).mean()
    rebalance_set = set(monthly_dates(base_weights.index))
    output = pd.DataFrame(0.0, index=base_weights.index, columns=base_weights.columns)
    current = base_weights.iloc[0].copy()
    peaks: dict[str, float] = {}

    for position, date in enumerate(base_weights.index):
        if date in rebalance_set:
            current = base_weights.loc[date].copy()
            peaks = {}
        elif position > 0:
            previous_date = base_weights.index[position - 1]
            stopped: list[str] = []
            for ticker in SECTOR_ASSETS:
                if current.get(ticker, 0.0) <= 0.0 or ticker not in peaks:
                    continue
                previous_close = sector_closes.loc[previous_date, ticker]
                previous_atr = atr.loc[previous_date, ticker]
                threshold = peaks[ticker] - atr_multiple * previous_atr
                if (
                    np.isfinite(previous_close)
                    and np.isfinite(previous_atr)
                    and previous_close <= threshold
                ):
                    stopped.append(ticker)
            for ticker in stopped:
                exited = float(current[ticker])
                current[ticker] = 0.0
                qqq_healthy = qqq.loc[previous_date] > qqq_average.loc[previous_date]
                destination = "QQQ" if bool(qqq_healthy) else CASH_TICKER
                current[destination] += exited
                peaks.pop(ticker, None)

        output.loc[date] = current
        for ticker in SECTOR_ASSETS:
            if current.get(ticker, 0.0) > 0.0:
                close = sector_closes.loc[date, ticker]
                if np.isfinite(close):
                    peaks[ticker] = max(peaks.get(ticker, float("-inf")), float(close))
    return output


def promotion_checks(
    candidate: dict[str, dict[str, float]],
    fixed: dict[str, dict[str, float]],
    adaptive: dict[str, dict[str, float]],
    benchmark: dict[str, dict[str, float]],
    bootstrap: dict[str, float],
) -> dict[str, bool]:
    checks = {
        "full_cagr_above_qqq": candidate["full"]["cagr"] > benchmark["full"]["cagr"],
        "full_cagr_above_fixed": candidate["full"]["cagr"] > fixed["full"]["cagr"],
        "full_cagr_above_adaptive": candidate["full"]["cagr"] > adaptive["full"]["cagr"],
        "full_sharpe_above_qqq": candidate["full"]["sharpe"] > benchmark["full"]["sharpe"],
        "full_sharpe_above_fixed": candidate["full"]["sharpe"] > fixed["full"]["sharpe"],
        "full_sharpe_above_adaptive": candidate["full"]["sharpe"] > adaptive["full"]["sharpe"],
        "drawdown_no_worse_than_adaptive": (
            candidate["full"]["max_drawdown"] >= adaptive["full"]["max_drawdown"]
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
        help="Replace only the frozen cross-sector OHLC snapshot.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    opens, highs, lows, closes = load_cross_sector_snapshot(args.refresh_data)
    cross_weights, cross_start = build_cross_sector_weights(closes)
    evaluation_start = max(cross_start, CANONICAL_EVALUATION_START)
    cross_atr = apply_atr_stop(cross_weights, highs, lows, closes)

    adaptive_weights, adaptive_start = build_adaptive_weights(closes)
    sleeve, fixed_start = build_monthly_weights(
        closes.reindex(columns=["SMH", "IGV", CASH_TICKER]),
        ["SMH", "IGV"],
        CORE_TACTICAL_CONFIGS["tech"],
    )
    evaluation_start = max(evaluation_start, adaptive_start, fixed_start)
    targets = {
        "fixed_75_25": blend_core_and_tactical_weights(sleeve, "QQQ", 0.75),
        "fixed_60_40": blend_core_and_tactical_weights(sleeve, "QQQ", 0.60),
        "adaptive_two_asset": adaptive_weights,
        "adaptive_two_asset_stop": apply_tactical_trailing_stop(adaptive_weights, closes),
        "cross_sector": cross_weights,
        "cross_sector_atr": cross_atr,
    }
    targets = {name: target.loc[evaluation_start:] for name, target in targets.items()}
    results = {
        name: backtest_from_start(
            opens.reindex(index=target.index, columns=target.columns),
            target,
            evaluation_start,
            COST_BPS,
        )
        for name, target in targets.items()
    }
    qqq_returns = open_to_open_returns(opens["QQQ"], evaluation_start)
    end = qqq_returns.index[-1]
    periods = {
        "development": (evaluation_start, pd.Timestamp("2014-12-31")),
        "validation": (pd.Timestamp("2015-01-01"), pd.Timestamp("2019-12-31")),
        "2020_2024": (pd.Timestamp("2020-01-01"), pd.Timestamp("2024-12-31")),
        "2025_present": (pd.Timestamp("2025-01-01"), end),
        "full": (evaluation_start, end),
    }
    metrics = {
        name: period_metrics(result["strategy_return"], periods)
        for name, result in results.items()
    }
    metrics["qqq_buy_hold"] = period_metrics(qqq_returns, periods)
    diagnostics: dict[str, dict[str, dict[str, float]]] = {}
    gates: dict[str, dict[str, bool]] = {}
    for name in ("cross_sector", "cross_sector_atr"):
        returns = results[name]["strategy_return"]
        bootstrap = paired_block_bootstrap(returns, qqq_returns)
        diagnostics[name] = {
            "bootstrap": bootstrap,
            "rolling_3y": rolling_summary(returns, qqq_returns, 756),
            "rolling_5y": rolling_summary(returns, qqq_returns, 1260),
        }
        gates[name] = promotion_checks(
            metrics[name],
            metrics["fixed_75_25"],
            metrics["adaptive_two_asset"],
            metrics["qqq_buy_hold"],
            bootstrap,
        )
    passed = [name for name in gates if gates[name]["promote"]]
    selected = max(passed, key=lambda name: metrics[name]["full"]["sharpe"]) if passed else None

    metric_rows = [
        {"model": model, "period": period, **values}
        for model, period_values in metrics.items()
        for period, values in period_values.items()
    ]
    gate_rows = [
        {"model": model, "check": check, "passes": value}
        for model, checks in gates.items()
        for check, value in checks.items()
    ]
    diagnostic_rows = [
        {"model": model, "diagnostic": diagnostic, "metric": key, "value": value}
        for model, model_diagnostics in diagnostics.items()
        for diagnostic, values in model_diagnostics.items()
        for key, value in values.items()
    ]
    stress_rows = []
    for model in ("cross_sector", "cross_sector_atr"):
        target = targets[model]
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
        {**{name: result["strategy_return"] for name, result in results.items()}, "qqq_buy_hold": qqq_returns}
    ).to_csv(OUTPUT_DIR / "daily_returns.csv", index_label="Date")
    for name, target in targets.items():
        target.to_csv(OUTPUT_DIR / f"{name}_weights.csv", index_label="Date")

    comparisons = [
        comparison_row("Cross-sector adaptive", results["cross_sector"]["strategy_return"]),
        comparison_row("Cross-sector + 3xATR", results["cross_sector_atr"]["strategy_return"]),
        comparison_row("Two-asset adaptive", results["adaptive_two_asset"]["strategy_return"]),
        comparison_row("Two-asset + fixed stop", results["adaptive_two_asset_stop"]["strategy_return"]),
        comparison_row("Fixed 75/25", results["fixed_75_25"]["strategy_return"]),
        comparison_row("Fixed 60/40", results["fixed_60_40"]["strategy_return"]),
        comparison_row("QQQ buy & hold", qqq_returns),
        comparison_row(
            "Equal-weight sector buy & hold",
            equal_weight_buy_hold_returns(opens, SECTOR_ASSETS, evaluation_start),
        ),
    ]
    print(f"\n{'=' * 92}")
    print(f"CROSS-SECTOR ADAPTIVE | standardized window begins {evaluation_start.date()}")
    print(f"{'=' * 92}")
    print("\nLIKE-FOR-LIKE COMPARISON")
    print(pd.DataFrame(comparisons).to_string(index=False))

    trade_weights = targets["cross_sector"][[*SECTOR_ASSETS, CASH_TICKER]]
    trades = completed_asset_trades(
        opens.reindex(index=trade_weights.index, columns=trade_weights.columns),
        trade_weights,
        COST_BPS,
    )
    print_detailed_results(
        "FULL-PERIOD CROSS-SECTOR",
        results["cross_sector"]["strategy_return"],
        qqq_returns,
        "QQQ",
        trades,
        results["cross_sector"]["turnover"].mean() * 252.0,
    )
    rolling = rolling_cagr_comparison(results["cross_sector"]["strategy_return"], qqq_returns)
    regimes = regime_performance(
        results["cross_sector"]["strategy_return"], qqq_returns, closes["QQQ"]
    )
    print_rolling_summary(rolling)
    print_regime_summary(regimes, "QQQ")
    print_execution_stress(
        opens.reindex(index=targets["cross_sector"].index, columns=targets["cross_sector"].columns),
        targets["cross_sector"],
        evaluation_start,
        COST_BPS,
    )
    print("\nPROMOTION AND UNCERTAINTY")
    for model in ("cross_sector", "cross_sector_atr"):
        print(f"  {model:20} {'PASS' if gates[model]['promote'] else 'FAIL'}")
        for check, passed_check in gates[model].items():
            if check != "promote":
                print(f"    {check:40} {'PASS' if passed_check else 'FAIL'}")
        interval = diagnostics[model]["bootstrap"]
        print(
            f"    annual mean advantage 95% interval: {interval['annual_mean_diff_p025'] * 100:.2f}% "
            f"to {interval['annual_mean_diff_p975'] * 100:.2f}%"
        )
    print(f"  Selected replacement: {selected or 'NONE'}")
    print("\nLATEST TARGETS")
    for model in ("cross_sector", "cross_sector_atr"):
        latest = targets[model].iloc[-1]
        holdings = ", ".join(
            f"{ticker} {weight * 100:.1f}%"
            for ticker, weight in latest[latest.gt(0.0001)].sort_values(ascending=False).items()
        )
        print(f"  {model:20}: {holdings}")
    print(f"\nArtifacts saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
