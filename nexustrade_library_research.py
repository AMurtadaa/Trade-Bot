"""Evaluate reproducible tactics from the public NexusTrade strategy library."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from backtest_engine import backtest_portfolio, download_market_data, performance_metrics
from nexustrade_models import (
    constant_weights,
    moving_average_regime_weights,
    scheduled_rebalances,
    trend_filtered_rsi_weights,
)
from portfolio_model import (
    CASH_TICKER,
    CORE_TACTICAL_CONFIGS,
    CORE_TICKERS,
    CORE_WEIGHT,
    TACTICAL_UNIVERSES,
    blend_core_and_tactical_weights,
    build_monthly_weights,
)
from research_models import combine_weight_sets
from research_strategies import paired_block_bootstrap, rolling_advantage_summary


OUTPUT_DIR = Path(__file__).resolve().parent / "research" / "nexustrade"
COST_BPS = 10.0
EVALUATION_START = pd.Timestamp("2010-01-04")
DEVELOPMENT_END = pd.Timestamp("2014-12-31")
VALIDATION_START = pd.Timestamp("2015-01-01")
VALIDATION_END = pd.Timestamp("2019-12-31")
CONFIRMATION_START = pd.Timestamp("2020-01-01")
CONFIRMATION_END = pd.Timestamp("2024-12-31")
QUARANTINE_START = pd.Timestamp("2025-01-01")


def incumbent_weights(closes: pd.DataFrame) -> pd.DataFrame:
    profile = "tech"
    assets = TACTICAL_UNIVERSES[profile]
    sleeve, _ = build_monthly_weights(
        closes.reindex(columns=[*assets, CASH_TICKER]),
        assets,
        CORE_TACTICAL_CONFIGS[profile],
    )
    return blend_core_and_tactical_weights(
        sleeve,
        CORE_TICKERS[profile],
        CORE_WEIGHT,
    )


def sortino_ratio(returns: pd.Series) -> float:
    downside = returns.clip(upper=0.0)
    downside_deviation = np.sqrt((downside.pow(2)).mean()) * np.sqrt(252.0)
    return float(returns.mean() * 252.0 / downside_deviation) if downside_deviation > 0 else 0.0


def extended_metrics(returns: pd.Series) -> dict[str, float]:
    metrics = performance_metrics(returns)
    annual = (1.0 + returns).groupby(returns.index.year).prod().sub(1.0)
    metrics["sortino"] = sortino_ratio(returns)
    metrics["worst_year"] = float(annual.min())
    return metrics


def simulate(
    opens: pd.DataFrame,
    weights: pd.DataFrame,
    rebalance_mask: pd.Series | None = None,
    cost_bps: float = COST_BPS,
    delay: int = 0,
    evaluation_start: pd.Timestamp = EVALUATION_START,
) -> pd.DataFrame:
    aligned_weights = weights.loc[evaluation_start:].copy()
    return backtest_portfolio(
        opens.reindex(index=aligned_weights.index, columns=aligned_weights.columns),
        aligned_weights,
        cost_bps=cost_bps,
        execution_delay_days=delay,
        rebalance_mask=(
            rebalance_mask.reindex(aligned_weights.index).fillna(False)
            if rebalance_mask is not None
            else None
        ),
    )


def main() -> None:
    tickers = [
        CASH_TICKER,
        "SPY",
        "QQQ",
        "SMH",
        "IGV",
        "UPRO",
        "GLD",
        "IWM",
        "AAPL",
        "MSFT",
        "GOOGL",
        "AMZN",
        "NVDA",
        "META",
        "TSLA",
    ]
    print("Downloading data for NexusTrade library tactics...")
    opens, closes = download_market_data(tickers, start="2007-01-01")
    index = closes.index

    incumbent = incumbent_weights(closes)
    annual_upro_gld = constant_weights(index, {"UPRO": 0.50, "GLD": 0.50})
    monthly_balanced = constant_weights(index, {"SPY": 0.60, "QQQ": 0.25, "IWM": 0.15})
    qqq_sma = moving_average_regime_weights(closes, "QQQ")
    qqq_rsi = trend_filtered_rsi_weights(closes, "QQQ")
    mag7 = constant_weights(
        index,
        {ticker: 1.0 / 7.0 for ticker in ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA"]},
    )
    annual_mask = scheduled_rebalances(index, "annual")
    capped_upro_gld_satellite = combine_weight_sets(
        [incumbent, annual_upro_gld],
        [0.75, 0.25],
    )
    satellite_mask = annual_mask | capped_upro_gld_satellite.ne(
        capped_upro_gld_satellite.shift()
    ).any(axis=1)

    candidates: dict[str, tuple[pd.DataFrame, pd.Series | None, bool, pd.Timestamp]] = {
        "incumbent_75_25": (incumbent, None, True, EVALUATION_START),
        "annual_50_upro_50_gld": (
            annual_upro_gld,
            annual_mask,
            True,
            EVALUATION_START,
        ),
        "incumbent_75_plus_25_upro_gld": (
            capped_upro_gld_satellite,
            satellite_mask,
            True,
            EVALUATION_START,
        ),
        "qqq_sma_50_200": (qqq_sma, None, True, EVALUATION_START),
        "qqq_trend_filtered_rsi": (qqq_rsi, None, True, EVALUATION_START),
        "monthly_60_spy_25_qqq_15_iwm": (
            monthly_balanced,
            scheduled_rebalances(index, "monthly"),
            True,
            EVALUATION_START,
        ),
        # Current winners chosen with hindsight; retained only to expose that bias.
        "mag7_equal_14d_hindsight_control": (
            mag7,
            scheduled_rebalances(index, "14_calendar_days"),
            False,
            pd.Timestamp("2013-01-02"),
        ),
    }

    end = opens.index[-1]
    periods = {
        "development": (EVALUATION_START, DEVELOPMENT_END),
        "validation": (VALIDATION_START, VALIDATION_END),
        "confirmation": (CONFIRMATION_START, CONFIRMATION_END),
        "quarantine": (QUARANTINE_START, end),
        "full": (EVALUATION_START, end),
    }
    returns_by_model: dict[str, pd.Series] = {}
    simulations: dict[str, pd.DataFrame] = {}
    rows: list[dict[str, object]] = []

    for name, (weights, mask, promotable, candidate_start) in candidates.items():
        result = simulate(opens, weights, mask, evaluation_start=candidate_start)
        returns = result["strategy_return"]
        returns_by_model[name] = returns
        simulations[name] = result
        for period, (start, period_end) in periods.items():
            subset = returns.loc[max(start, candidate_start):period_end]
            metrics = extended_metrics(subset)
            rows.append(
                {
                    "model": name,
                    "promotable": promotable,
                    "period": period,
                    "start": subset.index[0].date(),
                    "end": subset.index[-1].date(),
                    **metrics,
                    "annual_turnover": result.loc[start:period_end, "turnover"].mean() * 252.0,
                }
            )

    results = pd.DataFrame(rows)
    incumbent_rows = results[results["model"].eq("incumbent_75_25")].set_index("period")
    ranking_rows = []
    for name, (_, _, promotable, _) in candidates.items():
        if name == "incumbent_75_25" or not promotable:
            continue
        model_rows = results[results["model"].eq(name)].set_index("period")
        advantages = []
        for period in ("development", "validation"):
            model = model_rows.loc[period]
            incumbent_row = incumbent_rows.loc[period]
            model_utility = model["cagr"] - 0.5 * model["volatility"] ** 2
            incumbent_utility = incumbent_row["cagr"] - 0.5 * incumbent_row["volatility"] ** 2
            advantages.append(model_utility - incumbent_utility)
        ranking_rows.append({"model": name, "selection_score": min(advantages)})
    ranking = pd.DataFrame(ranking_rows).sort_values("selection_score", ascending=False)
    selected = str(ranking.iloc[0]["model"])
    selected_rows = results[results["model"].eq(selected)].set_index("period")

    def utility(row: pd.Series) -> float:
        return float(row["cagr"] - 0.5 * row["volatility"] ** 2)

    passes = bool(
        selected_rows.loc["full", "cagr"] > incumbent_rows.loc["full", "cagr"]
        and selected_rows.loc["full", "sharpe"] > incumbent_rows.loc["full", "sharpe"]
        and selected_rows.loc["full", "max_drawdown"] >= incumbent_rows.loc["full", "max_drawdown"]
        and utility(selected_rows.loc["confirmation"]) > utility(incumbent_rows.loc["confirmation"])
        and utility(selected_rows.loc["quarantine"]) > utility(incumbent_rows.loc["quarantine"])
    )

    promotion_rows = []
    for name, (_, _, promotable, _) in candidates.items():
        if name == "incumbent_75_25" or not promotable:
            continue
        model_rows = results[results["model"].eq(name)].set_index("period")
        model_passes = bool(
            model_rows.loc["full", "cagr"] > incumbent_rows.loc["full", "cagr"]
            and model_rows.loc["full", "sharpe"] > incumbent_rows.loc["full", "sharpe"]
            and model_rows.loc["full", "max_drawdown"]
            >= incumbent_rows.loc["full", "max_drawdown"]
            and utility(model_rows.loc["confirmation"])
            > utility(incumbent_rows.loc["confirmation"])
            and utility(model_rows.loc["quarantine"])
            > utility(incumbent_rows.loc["quarantine"])
        )
        promotion_rows.append({"model": name, "passes_strict_incumbent_gate": model_passes})

    stress_rows = []
    selected_weights, selected_mask, _, selected_start = candidates[selected]
    for cost in (0.0, 10.0, 25.0, 50.0):
        stress = simulate(
            opens,
            selected_weights,
            selected_mask,
            cost_bps=cost,
            evaluation_start=selected_start,
        )
        metrics = extended_metrics(stress["strategy_return"])
        stress_rows.append({"scenario": f"{cost:.0f} bps", **metrics})
    delayed = simulate(
        opens,
        selected_weights,
        selected_mask,
        cost_bps=10.0,
        delay=1,
        evaluation_start=selected_start,
    )
    stress_rows.append({"scenario": "10 bps + 1-day delay", **extended_metrics(delayed["strategy_return"])})

    bootstrap = paired_block_bootstrap(
        returns_by_model[selected],
        returns_by_model["incumbent_75_25"],
    )
    rolling_three = rolling_advantage_summary(
        returns_by_model[selected],
        returns_by_model["incumbent_75_25"],
        window_days=756,
    )
    rolling_five = rolling_advantage_summary(
        returns_by_model[selected],
        returns_by_model["incumbent_75_25"],
        window_days=1260,
    )
    robustness_rows = [
        {"diagnostic": "bootstrap", "metric": key, "value": value}
        for key, value in bootstrap.items()
    ]
    robustness_rows.extend(
        {"diagnostic": "rolling_3y", "metric": key, "value": value}
        for key, value in rolling_three.items()
    )
    robustness_rows.extend(
        {"diagnostic": "rolling_5y", "metric": key, "value": value}
        for key, value in rolling_five.items()
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results.to_csv(OUTPUT_DIR / "candidate_metrics.csv", index=False)
    ranking.to_csv(OUTPUT_DIR / "selection_ranking.csv", index=False)
    pd.DataFrame(promotion_rows).to_csv(OUTPUT_DIR / "candidate_promotion_gates.csv", index=False)
    pd.DataFrame(returns_by_model).to_csv(OUTPUT_DIR / "candidate_daily_returns.csv", index_label="Date")
    pd.DataFrame(stress_rows).to_csv(OUTPUT_DIR / "selected_execution_stress.csv", index=False)
    pd.DataFrame(robustness_rows).to_csv(
        OUTPUT_DIR / "selected_vs_incumbent_robustness.csv", index=False
    )

    display = results[results["period"].isin(["validation", "confirmation", "quarantine", "full"])].copy()
    display["CAGR"] = display["cagr"].map(lambda value: f"{value * 100:.2f}%")
    display["Sharpe"] = display["sharpe"].map(lambda value: f"{value:.2f}")
    display["Sortino"] = display["sortino"].map(lambda value: f"{value:.2f}")
    display["Max DD"] = display["max_drawdown"].map(lambda value: f"{value * 100:.2f}%")
    display["Worst Year"] = display["worst_year"].map(lambda value: f"{value * 100:.2f}%")
    print("\nNEXUSTRADE LIBRARY TACTIC COMPARISON")
    print(display[["model", "promotable", "period", "CAGR", "Sharpe", "Sortino", "Max DD", "Worst Year"]].to_string(index=False))
    print(f"\nSelected using development + validation only: {selected}")
    print(f"STRICT INCUMBENT PROMOTION GATE: {'PASS' if passes else 'FAIL'}")
    print("\nALL REPRODUCIBLE CANDIDATE GATES")
    print(pd.DataFrame(promotion_rows).to_string(index=False))
    print("\nSELECTED EXECUTION STRESS")
    stress_display = pd.DataFrame(stress_rows)
    stress_display["CAGR"] = stress_display["cagr"].map(lambda value: f"{value * 100:.2f}%")
    stress_display["Sharpe"] = stress_display["sharpe"].map(lambda value: f"{value:.2f}")
    stress_display["Max DD"] = stress_display["max_drawdown"].map(lambda value: f"{value * 100:.2f}%")
    print(stress_display[["scenario", "CAGR", "Sharpe", "Max DD"]].to_string(index=False))
    print("\nSELECTED VS INCUMBENT UNCERTAINTY")
    print(
        "Bootstrap annual mean-return difference 95% interval: "
        f"{bootstrap['annual_mean_diff_p025'] * 100:.2f}% to "
        f"{bootstrap['annual_mean_diff_p975'] * 100:.2f}%"
    )
    print(
        "Bootstrap Sharpe difference 95% interval: "
        f"{bootstrap['sharpe_diff_p025']:.2f} to {bootstrap['sharpe_diff_p975']:.2f}"
    )
    print(
        f"Rolling 3-year windows won: {rolling_three['win_rate'] * 100:.1f}% | "
        f"median CAGR difference {rolling_three['median_cagr_difference'] * 100:.2f}%"
    )
    print(
        f"Rolling 5-year windows won: {rolling_five['win_rate'] * 100:.1f}% | "
        f"median CAGR difference {rolling_five['median_cagr_difference'] * 100:.2f}%"
    )
    print(f"\nArtifacts saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
