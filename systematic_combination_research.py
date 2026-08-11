"""Exhaustively test a frozen set of simple cross-strategy combinations."""

from __future__ import annotations

from itertools import product
from pathlib import Path

import pandas as pd

from backtest_engine import backtest_portfolio, download_market_data
from nexustrade_library_research import extended_metrics, incumbent_weights
from nexustrade_models import constant_weights, moving_average_regime_weights, scheduled_rebalances
from portfolio_model import CASH_TICKER
from research_models import combine_weight_sets
from research_strategies import (
    PROFILES,
    build_candidates,
    paired_block_bootstrap,
    rolling_advantage_summary,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "research" / "systematic_combinations"
EVALUATION_START = pd.Timestamp("2010-01-04")
COST_BPS = 10.0
COMPONENT_NAMES = (
    "incumbent_signal",
    "expanded_absolute_sleeve",
    "trend_momentum_ensemble",
    "defensive_core_rotation",
    "dual_momentum_vol_target",
    "qqq_sma_regime",
    "balanced_static",
    "upro_gld",
)


def generate_allocations() -> list[dict[str, float]]:
    """Enumerate every allowed allocation in fixed 25-percentage-point units."""
    allocations: list[dict[str, float]] = []
    for units in product(range(5), repeat=len(COMPONENT_NAMES)):
        if sum(units) != 4 or sum(value > 0 for value in units) > 3:
            continue
        allocation = {
            name: units[index] / 4.0
            for index, name in enumerate(COMPONENT_NAMES)
            if units[index] > 0
        }
        # The UPRO/GLD component is half UPRO, so this caps UPRO at 12.5%.
        if allocation.get("upro_gld", 0.0) > 0.25:
            continue
        allocations.append(allocation)
    return allocations


def allocation_name(allocation: dict[str, float]) -> str:
    return "__".join(
        f"{name}_{int(weight * 100)}" for name, weight in allocation.items()
    )


def align_and_combine(
    components: dict[str, pd.DataFrame],
    allocation: dict[str, float],
) -> pd.DataFrame:
    frames = [components[name] for name in allocation]
    weights = [allocation[name] for name in allocation]
    return combine_weight_sets(frames, weights)


def period_metrics(
    returns: pd.Series,
    periods: dict[str, tuple[pd.Timestamp, pd.Timestamp]],
) -> dict[str, dict[str, float]]:
    return {
        name: extended_metrics(returns.loc[start:end])
        for name, (start, end) in periods.items()
    }


def utility(metrics: dict[str, float]) -> float:
    return metrics["cagr"] - 0.5 * metrics["volatility"] ** 2


def main() -> None:
    profile = PROFILES["growth"]
    tickers = {
        CASH_TICKER,
        "SPY",
        "QQQ",
        "XLK",
        "SMH",
        "IGV",
        "IEF",
        "GLD",
        "UPRO",
        "IWM",
    }
    tickers.update(profile.assets)
    print("Downloading data for systematic strategy combinations...")
    opens, closes = download_market_data(sorted(tickers), start="2007-01-01")
    research_candidates, _ = build_candidates("growth", closes)
    index = closes.index

    components = {
        "incumbent_signal": research_candidates["baseline_75_25"],
        "expanded_absolute_sleeve": research_candidates["expanded_sleeve_absolute_top1"],
        "trend_momentum_ensemble": research_candidates["trend_momentum_ensemble"],
        "defensive_core_rotation": research_candidates["dynamic_core_defensive_rotation"],
        "dual_momentum_vol_target": research_candidates["dual_momentum_vol_target"],
        "qqq_sma_regime": moving_average_regime_weights(closes, "QQQ"),
        "balanced_static": constant_weights(index, {"SPY": 0.60, "QQQ": 0.25, "IWM": 0.15}),
        "upro_gld": constant_weights(index, {"UPRO": 0.50, "GLD": 0.50}),
    }
    allocations = generate_allocations()
    monthly_mask = scheduled_rebalances(index, "monthly").loc[EVALUATION_START:]
    end = opens.index[-1]
    periods = {
        "development": (EVALUATION_START, pd.Timestamp("2014-12-31")),
        "validation": (pd.Timestamp("2015-01-01"), pd.Timestamp("2019-12-31")),
        "confirmation": (pd.Timestamp("2020-01-01"), pd.Timestamp("2024-12-31")),
        "quarantine": (pd.Timestamp("2025-01-01"), end),
        "full": (EVALUATION_START, end),
    }

    original_weights = incumbent_weights(closes).loc[EVALUATION_START:]
    original_result = backtest_portfolio(
        opens.reindex(index=original_weights.index, columns=original_weights.columns),
        original_weights,
        cost_bps=COST_BPS,
    )
    incumbent_returns = original_result["strategy_return"]
    incumbent_metrics = period_metrics(incumbent_returns, periods)

    summaries: list[dict[str, object]] = []
    candidate_returns: dict[str, pd.Series] = {}
    candidate_allocations: dict[str, dict[str, float]] = {}

    print(f"Evaluating {len(allocations)} complete combinations...")
    for number, allocation in enumerate(allocations, start=1):
        name = allocation_name(allocation)
        weights = align_and_combine(components, allocation).loc[EVALUATION_START:]
        result = backtest_portfolio(
            opens.reindex(index=weights.index, columns=weights.columns),
            weights,
            cost_bps=COST_BPS,
            rebalance_mask=monthly_mask,
        )
        returns = result["strategy_return"]
        metrics = period_metrics(returns, periods)
        development_advantage = utility(metrics["development"]) - utility(
            incumbent_metrics["development"]
        )
        validation_advantage = utility(metrics["validation"]) - utility(
            incumbent_metrics["validation"]
        )
        summaries.append(
            {
                "model": name,
                "components": len(allocation),
                "allocation": ";".join(
                    f"{component}={weight:.2f}" for component, weight in allocation.items()
                ),
                "selection_score": min(development_advantage, validation_advantage),
                "average_pre2020_utility_advantage": (
                    development_advantage + validation_advantage
                )
                / 2.0,
                **{
                    f"{period}_{metric}": value
                    for period, values in metrics.items()
                    for metric, value in values.items()
                },
                "annual_turnover": result["turnover"].mean() * 252.0,
            }
        )
        candidate_returns[name] = returns
        candidate_allocations[name] = allocation
        if number % 50 == 0:
            print(f"  completed {number}/{len(allocations)}")

    summary = pd.DataFrame(summaries).sort_values(
        ["selection_score", "average_pre2020_utility_advantage", "components"],
        ascending=[False, False, True],
    )
    selected = str(summary.iloc[0]["model"])
    selected_row = summary.iloc[0]
    selected_returns = candidate_returns[selected]
    selected_weights = align_and_combine(
        components, candidate_allocations[selected]
    ).loc[EVALUATION_START:]

    point_estimate_passes = bool(
        selected_row["full_cagr"] > incumbent_metrics["full"]["cagr"]
        and selected_row["full_sharpe"] > incumbent_metrics["full"]["sharpe"]
        and selected_row["full_max_drawdown"] >= incumbent_metrics["full"]["max_drawdown"]
        and (
            selected_row["confirmation_cagr"]
            - 0.5 * selected_row["confirmation_volatility"] ** 2
        )
        > utility(incumbent_metrics["confirmation"])
        and (
            selected_row["quarantine_cagr"]
            - 0.5 * selected_row["quarantine_volatility"] ** 2
        )
        > utility(incumbent_metrics["quarantine"])
    )

    bootstrap = paired_block_bootstrap(selected_returns, incumbent_returns)
    statistical_passes = bool(
        bootstrap["annual_mean_diff_p025"] > 0.0
        and bootstrap["sharpe_diff_p025"] >= 0.0
    )
    passes = point_estimate_passes and statistical_passes
    rolling_three = rolling_advantage_summary(selected_returns, incumbent_returns, 756)
    rolling_five = rolling_advantage_summary(selected_returns, incumbent_returns, 1260)

    stress_rows = []
    for cost in (0.0, 10.0, 25.0, 50.0):
        result = backtest_portfolio(
            opens.reindex(index=selected_weights.index, columns=selected_weights.columns),
            selected_weights,
            cost_bps=cost,
            rebalance_mask=monthly_mask,
        )
        stress_rows.append({"scenario": f"{cost:.0f} bps", **extended_metrics(result["strategy_return"])})
    delayed = backtest_portfolio(
        opens.reindex(index=selected_weights.index, columns=selected_weights.columns),
        selected_weights,
        cost_bps=10.0,
        execution_delay_days=1,
        rebalance_mask=monthly_mask,
    )
    stress_rows.append(
        {"scenario": "10 bps + 1-day delay", **extended_metrics(delayed["strategy_return"])}
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUTPUT_DIR / "all_combinations.csv", index=False)
    summary.head(25).to_csv(OUTPUT_DIR / "top_25.csv", index=False)
    pd.DataFrame(candidate_returns).to_csv(
        OUTPUT_DIR / "daily_returns.csv.gz", index_label="Date", compression="gzip"
    )
    selected_weights.to_csv(OUTPUT_DIR / "selected_weights.csv", index_label="Date")
    pd.DataFrame(stress_rows).to_csv(OUTPUT_DIR / "execution_stress.csv", index=False)
    pd.DataFrame(
        [
            {"diagnostic": "bootstrap", "metric": key, "value": value}
            for key, value in bootstrap.items()
        ]
        + [
            {"diagnostic": "rolling_3y", "metric": key, "value": value}
            for key, value in rolling_three.items()
        ]
        + [
            {"diagnostic": "rolling_5y", "metric": key, "value": value}
            for key, value in rolling_five.items()
        ]
    ).to_csv(OUTPUT_DIR / "robustness.csv", index=False)

    print("\nSYSTEMATIC COMBINATION WINNER")
    print(f"Model: {selected}")
    print(f"Allocation: {selected_row['allocation']}")
    print(f"Selection score: {selected_row['selection_score'] * 100:.2f}%")
    print(f"Point-estimate gate: {'PASS' if point_estimate_passes else 'FAIL'}")
    print(f"Bootstrap evidence gate: {'PASS' if statistical_passes else 'FAIL'}")
    print(f"Strict promotion gate: {'PASS' if passes else 'FAIL'}")
    print("\nCOMMON-WINDOW FULL RESULTS")
    print(
        f"Selected  CAGR {selected_row['full_cagr'] * 100:.2f}% | "
        f"Sharpe {selected_row['full_sharpe']:.2f} | "
        f"Max DD {selected_row['full_max_drawdown'] * 100:.2f}%"
    )
    print(
        f"Incumbent CAGR {incumbent_metrics['full']['cagr'] * 100:.2f}% | "
        f"Sharpe {incumbent_metrics['full']['sharpe']:.2f} | "
        f"Max DD {incumbent_metrics['full']['max_drawdown'] * 100:.2f}%"
    )
    print("\nUNCERTAINTY")
    print(
        f"Annual mean advantage 95% interval: {bootstrap['annual_mean_diff_p025'] * 100:.2f}% "
        f"to {bootstrap['annual_mean_diff_p975'] * 100:.2f}%"
    )
    print(
        f"Sharpe advantage 95% interval: {bootstrap['sharpe_diff_p025']:.2f} "
        f"to {bootstrap['sharpe_diff_p975']:.2f}"
    )
    print(
        f"Rolling 3y wins {rolling_three['win_rate'] * 100:.1f}% | "
        f"rolling 5y wins {rolling_five['win_rate'] * 100:.1f}%"
    )
    print("\nLATEST TARGET")
    latest = selected_weights.iloc[-1]
    for ticker, weight in latest[latest.gt(0.0001)].sort_values(ascending=False).items():
        print(f"  {ticker:>4}: {weight * 100:5.1f}%")
    print(f"\nArtifacts saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
