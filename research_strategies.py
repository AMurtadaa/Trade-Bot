"""Compare frozen strategy families without selecting on the final holdout."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from backtest_engine import backtest_portfolio, download_market_data, performance_metrics
from portfolio_model import (
    CASH_TICKER,
    CORE_TACTICAL_CONFIGS,
    CORE_TICKERS,
    CORE_WEIGHT,
    TACTICAL_UNIVERSES,
    blend_core_and_tactical_weights,
    build_monthly_weights,
)
from research_models import (
    RotationConfig,
    apply_volatility_target,
    blend_with_core,
    build_rotation_weights,
    combine_weight_sets,
    permanent_asset_weights,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "research"
COST_BPS = 10.0
DEVELOPMENT_END = pd.Timestamp("2014-12-31")
VALIDATION_START = pd.Timestamp("2015-01-01")
VALIDATION_END = pd.Timestamp("2019-12-31")
HOLDOUT_START = pd.Timestamp("2020-01-01")
CONFIRMATION_END = pd.Timestamp("2024-12-31")
QUARANTINE_START = pd.Timestamp("2025-01-01")


@dataclass(frozen=True)
class ResearchProfile:
    benchmark: str
    assets: tuple[str, ...]
    top_n: int
    max_weight: float
    target_volatility: float


PROFILES = {
    "balanced": ResearchProfile(
        benchmark="SPY",
        assets=("SPY", "QQQ", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ"),
        top_n=3,
        max_weight=0.40,
        target_volatility=0.12,
    ),
    "growth": ResearchProfile(
        benchmark="QQQ",
        assets=("QQQ", "XLK", "SMH", "IGV", "IEF", "GLD"),
        top_n=2,
        max_weight=0.60,
        target_volatility=0.18,
    ),
}


def paired_block_bootstrap(
    challenger: pd.Series,
    incumbent: pd.Series,
    block_days: int = 21,
    simulations: int = 2000,
    seed: int = 20260810,
) -> dict[str, float]:
    """Estimate uncertainty in paired return and Sharpe differences.

    Monthly blocks preserve some serial dependence.  This diagnostic does not
    correct for the fact that multiple models were tried, so its confidence
    interval is optimistic rather than a promotion rule.
    """
    aligned = pd.concat(
        [challenger.rename("challenger"), incumbent.rename("incumbent")], axis=1
    ).dropna()
    values = aligned.to_numpy(dtype=float)
    observations = len(values)
    if observations < block_days * 2:
        raise ValueError("Not enough paired observations for block bootstrap.")
    rng = np.random.default_rng(seed)
    starts = np.arange(observations - block_days + 1)
    mean_differences = np.empty(simulations)
    sharpe_differences = np.empty(simulations)
    blocks_needed = int(np.ceil(observations / block_days))

    for simulation in range(simulations):
        sampled_starts = rng.choice(starts, size=blocks_needed, replace=True)
        sampled_indices = np.concatenate(
            [np.arange(start, start + block_days) for start in sampled_starts]
        )[:observations]
        sample = values[sampled_indices]
        mean_differences[simulation] = (sample[:, 0].mean() - sample[:, 1].mean()) * 252.0
        standard_deviations = sample.std(axis=0, ddof=1)
        sharpes = np.divide(
            sample.mean(axis=0),
            standard_deviations,
            out=np.zeros(2),
            where=standard_deviations > 0.0,
        ) * np.sqrt(252.0)
        sharpe_differences[simulation] = sharpes[0] - sharpes[1]

    return {
        "annual_mean_diff_p025": float(np.quantile(mean_differences, 0.025)),
        "annual_mean_diff_median": float(np.quantile(mean_differences, 0.50)),
        "annual_mean_diff_p975": float(np.quantile(mean_differences, 0.975)),
        "sharpe_diff_p025": float(np.quantile(sharpe_differences, 0.025)),
        "sharpe_diff_median": float(np.quantile(sharpe_differences, 0.50)),
        "sharpe_diff_p975": float(np.quantile(sharpe_differences, 0.975)),
    }


def rolling_advantage_summary(
    challenger: pd.Series,
    incumbent: pd.Series,
    window_days: int,
) -> dict[str, float]:
    aligned = pd.concat(
        [challenger.rename("challenger"), incumbent.rename("incumbent")], axis=1
    ).dropna()
    equity = (1.0 + aligned).cumprod()
    years = window_days / 252.0
    annualized = equity.div(equity.shift(window_days)).pow(1.0 / years).sub(1.0).dropna()
    difference = annualized["challenger"] - annualized["incumbent"]
    return {
        "windows": float(len(difference)),
        "win_rate": float(difference.gt(0.0).mean()),
        "median_cagr_difference": float(difference.median()),
        "worst_cagr_difference": float(difference.min()),
    }


def _baseline_weights(
    profile_name: str,
    closes: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    old_profile = "diversified" if profile_name == "balanced" else "tech"
    sleeve_assets = TACTICAL_UNIVERSES[old_profile]
    sleeve, evaluation_start = build_monthly_weights(
        closes.reindex(columns=[*sleeve_assets, CASH_TICKER]),
        sleeve_assets,
        CORE_TACTICAL_CONFIGS[old_profile],
    )
    return (
        blend_core_and_tactical_weights(
            sleeve,
            CORE_TICKERS[old_profile],
            CORE_WEIGHT,
        ),
        evaluation_start,
    )


def _baseline_sleeve(
    profile_name: str,
    closes: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    old_profile = "diversified" if profile_name == "balanced" else "tech"
    sleeve_assets = TACTICAL_UNIVERSES[old_profile]
    return build_monthly_weights(
        closes.reindex(columns=[*sleeve_assets, CASH_TICKER]),
        sleeve_assets,
        CORE_TACTICAL_CONFIGS[old_profile],
    )


def build_candidates(
    profile_name: str,
    closes: pd.DataFrame,
) -> tuple[dict[str, pd.DataFrame], pd.Timestamp]:
    """Build the complete challenger set exactly as registered in the README."""
    profile = PROFILES[profile_name]
    assets = list(profile.assets)
    trend_equal, trend_start = build_rotation_weights(
        closes,
        assets,
        RotationConfig(top_n=None, sizing="equal", max_weight=1.0),
    )
    trend_risk_parity, risk_start = build_rotation_weights(
        closes,
        assets,
        RotationConfig(
            top_n=None,
            sizing="inverse_volatility",
            max_weight=profile.max_weight,
        ),
    )
    dual_momentum, momentum_start = build_rotation_weights(
        closes,
        assets,
        RotationConfig(
            top_n=profile.top_n,
            sizing="inverse_volatility",
            max_weight=profile.max_weight,
        ),
    )
    volatility_targeted = apply_volatility_target(
        dual_momentum,
        closes,
        target_volatility=profile.target_volatility,
    )
    ensemble = combine_weight_sets([trend_risk_parity, dual_momentum])
    core_ensemble = blend_with_core(ensemble, profile.benchmark, core_weight=0.50)
    baseline, baseline_start = _baseline_weights(profile_name, closes)

    # Second frozen family: manage the 75% core directly while preserving the
    # original 25% sleeve as an independent component.
    original_sleeve, sleeve_start = _baseline_sleeve(profile_name, closes)
    permanent_core = permanent_asset_weights(closes.index, profile.benchmark)
    core_trend, core_trend_start = build_rotation_weights(
        closes,
        [profile.benchmark],
        RotationConfig(top_n=1, sizing="equal"),
    )
    half_dynamic_core = combine_weight_sets(
        [permanent_core, core_trend],
        [0.50, 0.50],
    )
    defensive_core, defensive_start = build_rotation_weights(
        closes,
        [profile.benchmark, "IEF", "GLD"],
        RotationConfig(top_n=1, sizing="equal"),
    )
    relative_assets = (
        ["SPY", "QQQ", "EFA", "EEM"]
        if profile_name == "balanced"
        else ["QQQ", "XLK", "SMH", "IGV"]
    )
    relative_core_top_one, relative_one_start = build_rotation_weights(
        closes,
        relative_assets,
        RotationConfig(top_n=1, sizing="equal"),
    )
    relative_core_top_two, relative_two_start = build_rotation_weights(
        closes,
        relative_assets,
        RotationConfig(
            top_n=2,
            sizing="inverse_volatility",
            max_weight=0.60,
        ),
    )

    dynamic_core_candidates = {
        "dynamic_core_full_trend": combine_weight_sets(
            [core_trend, original_sleeve], [0.75, 0.25]
        ),
        "dynamic_core_half_trend": combine_weight_sets(
            [half_dynamic_core, original_sleeve], [0.75, 0.25]
        ),
        "dynamic_core_defensive_rotation": combine_weight_sets(
            [defensive_core, original_sleeve], [0.75, 0.25]
        ),
        "dynamic_core_relative_top1": combine_weight_sets(
            [relative_core_top_one, original_sleeve], [0.75, 0.25]
        ),
        "dynamic_core_relative_top2": combine_weight_sets(
            [relative_core_top_two, original_sleeve], [0.75, 0.25]
        ),
        "baseline_volatility_target": apply_volatility_target(
            baseline,
            closes,
            target_volatility=profile.target_volatility,
        ),
    }

    expanded_sleeve_candidates: dict[str, pd.DataFrame] = {}
    expanded_starts: list[pd.Timestamp] = []
    if profile_name == "growth":
        technology_assets = ["QQQ", "XLK", "SMH", "IGV"]
        expanded_absolute, expanded_absolute_start = build_rotation_weights(
            closes,
            technology_assets,
            RotationConfig(top_n=1, sizing="equal"),
        )
        expanded_relative_one, expanded_relative_one_start = build_rotation_weights(
            closes,
            technology_assets,
            RotationConfig(
                top_n=1,
                sizing="equal",
                require_trend=False,
                require_cash_hurdle=False,
            ),
        )
        expanded_relative_two, expanded_relative_two_start = build_rotation_weights(
            closes,
            technology_assets,
            RotationConfig(
                top_n=2,
                sizing="inverse_volatility",
                max_weight=0.60,
                require_trend=False,
                require_cash_hurdle=False,
            ),
        )
        sleeve_signal_ensemble = combine_weight_sets(
            [expanded_absolute, expanded_relative_one]
        )
        fixed_smh = permanent_asset_weights(closes.index, "SMH")
        expanded_sleeve_candidates = {
            "expanded_sleeve_absolute_top1": combine_weight_sets(
                [permanent_core, expanded_absolute], [0.75, 0.25]
            ),
            "expanded_sleeve_relative_top1": combine_weight_sets(
                [permanent_core, expanded_relative_one], [0.75, 0.25]
            ),
            "expanded_sleeve_relative_top2": combine_weight_sets(
                [permanent_core, expanded_relative_two], [0.75, 0.25]
            ),
            "expanded_sleeve_signal_ensemble": combine_weight_sets(
                [permanent_core, sleeve_signal_ensemble], [0.75, 0.25]
            ),
            "fixed_smh_25_tilt_control": combine_weight_sets(
                [permanent_core, fixed_smh], [0.75, 0.25]
            ),
        }
        expanded_starts = [
            expanded_absolute_start,
            expanded_relative_one_start,
            expanded_relative_two_start,
        ]

    candidates = {
        "baseline_75_25": baseline,
        "trend_equal": trend_equal,
        "trend_risk_parity": trend_risk_parity,
        "dual_momentum": dual_momentum,
        "dual_momentum_vol_target": volatility_targeted,
        "trend_momentum_ensemble": ensemble,
        "core_50_ensemble_50": core_ensemble,
        **dynamic_core_candidates,
        **expanded_sleeve_candidates,
    }
    evaluation_start = max(
        baseline_start,
        trend_start,
        risk_start,
        momentum_start,
        sleeve_start,
        core_trend_start,
        defensive_start,
        relative_one_start,
        relative_two_start,
        *expanded_starts,
        pd.Timestamp("2008-01-01"),
    )
    return candidates, evaluation_start


def _period_metrics(returns: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> dict[str, float]:
    subset = returns.loc[start:end]
    if len(subset) < 252:
        raise RuntimeError(f"Evaluation period {start.date()} to {end.date()} is too short.")
    return performance_metrics(subset)


def evaluate_profile(
    profile_name: str,
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    cost_bps: float = COST_BPS,
) -> tuple[pd.DataFrame, str, bool]:
    profile = PROFILES[profile_name]
    candidates, evaluation_start = build_candidates(profile_name, closes)
    evaluation_end = opens.index[-1]
    periods = {
        "development": (evaluation_start, DEVELOPMENT_END),
        "validation": (VALIDATION_START, VALIDATION_END),
        "holdout": (HOLDOUT_START, evaluation_end),
        "confirmation": (HOLDOUT_START, CONFIRMATION_END),
        "quarantine": (QUARANTINE_START, evaluation_end),
        "full": (evaluation_start, evaluation_end),
    }

    benchmark_returns = opens[profile.benchmark].pct_change(fill_method=None).fillna(0.0)
    returns_by_candidate: dict[str, pd.Series] = {}
    result_rows: list[dict[str, object]] = []

    all_models = {"benchmark_buy_hold": None, **candidates}
    for name, weights in all_models.items():
        if weights is None:
            returns = benchmark_returns.loc[evaluation_start:]
            turnover = 0.0
        else:
            model_opens = opens.reindex(columns=weights.columns)
            simulation = backtest_portfolio(model_opens, weights, cost_bps=cost_bps)
            returns = simulation.loc[evaluation_start:, "strategy_return"]
            turnover = simulation.loc[evaluation_start:, "turnover"].mean() * 252.0
        returns_by_candidate[name] = returns

        for period_name, (start, end) in periods.items():
            metrics = _period_metrics(returns, start, end)
            result_rows.append(
                {
                    "profile": profile_name,
                    "model": name,
                    "period": period_name,
                    "start": max(start, returns.index[0]).date(),
                    "end": min(end, returns.index[-1]).date(),
                    **metrics,
                    "annual_turnover": turnover,
                }
            )

    results = pd.DataFrame(result_rows)
    selection_periods = results[results["period"].isin(["development", "validation"])]
    benchmark_selection = selection_periods[
        selection_periods["model"].eq("benchmark_buy_hold")
    ].set_index("period")

    ranking_rows = []
    for name in candidates:
        model_selection = selection_periods[selection_periods["model"].eq(name)].set_index("period")
        utility_advantages = []
        cagr_advantages = []
        sharpe_advantages = []
        for period in ("development", "validation"):
            model_row = model_selection.loc[period]
            benchmark_row = benchmark_selection.loc[period]
            model_utility = model_row["cagr"] - 0.5 * model_row["volatility"] ** 2
            benchmark_utility = benchmark_row["cagr"] - 0.5 * benchmark_row["volatility"] ** 2
            utility_advantages.append(model_utility - benchmark_utility)
            cagr_advantages.append(model_row["cagr"] - benchmark_row["cagr"])
            sharpe_advantages.append(model_row["sharpe"] - benchmark_row["sharpe"])
        ranking_rows.append(
            {
                "model": name,
                "selection_score": min(utility_advantages),
                "minimum_cagr_advantage": min(cagr_advantages),
                "minimum_sharpe_advantage": min(sharpe_advantages),
            }
        )

    ranking = pd.DataFrame(ranking_rows).sort_values(
        ["selection_score", "minimum_cagr_advantage", "minimum_sharpe_advantage"],
        ascending=False,
    )
    selected = str(ranking.iloc[0]["model"])

    selected_full = results[(results["model"].eq(selected)) & (results["period"].eq("full"))].iloc[0]
    benchmark_full = results[
        results["model"].eq("benchmark_buy_hold") & results["period"].eq("full")
    ].iloc[0]
    selected_holdout = results[
        results["model"].eq(selected) & results["period"].eq("holdout")
    ].iloc[0]
    benchmark_holdout = results[
        results["model"].eq("benchmark_buy_hold") & results["period"].eq("holdout")
    ].iloc[0]
    selected_confirmation = results[
        results["model"].eq(selected) & results["period"].eq("confirmation")
    ].iloc[0]
    benchmark_confirmation = results[
        results["model"].eq("benchmark_buy_hold") & results["period"].eq("confirmation")
    ].iloc[0]
    selected_quarantine = results[
        results["model"].eq(selected) & results["period"].eq("quarantine")
    ].iloc[0]
    benchmark_quarantine = results[
        results["model"].eq("benchmark_buy_hold") & results["period"].eq("quarantine")
    ].iloc[0]
    incumbent_full = results[
        results["model"].eq("baseline_75_25") & results["period"].eq("full")
    ].iloc[0]
    incumbent_confirmation = results[
        results["model"].eq("baseline_75_25") & results["period"].eq("confirmation")
    ].iloc[0]
    incumbent_quarantine = results[
        results["model"].eq("baseline_75_25") & results["period"].eq("quarantine")
    ].iloc[0]

    def utility(row: pd.Series) -> float:
        return float(row["cagr"] - 0.5 * row["volatility"] ** 2)

    beats_incumbent = bool(
        selected != "baseline_75_25"
        and selected_full["cagr"] > incumbent_full["cagr"]
        and selected_full["sharpe"] > incumbent_full["sharpe"]
        and selected_full["max_drawdown"] >= incumbent_full["max_drawdown"]
        and utility(selected_confirmation) > utility(incumbent_confirmation)
        and utility(selected_quarantine) > utility(incumbent_quarantine)
    )

    # A selected backtest is promoted only if the untouched period confirms both
    # return and risk-adjusted improvement and full-history drawdown is smaller.
    passed_holdout = bool(
        selected_holdout["cagr"] > benchmark_holdout["cagr"]
        and selected_holdout["sharpe"] > benchmark_holdout["sharpe"]
        and selected_confirmation["cagr"] > benchmark_confirmation["cagr"]
        and selected_confirmation["sharpe"] > benchmark_confirmation["sharpe"]
        and selected_quarantine["cagr"] > benchmark_quarantine["cagr"]
        and selected_quarantine["sharpe"] > benchmark_quarantine["sharpe"]
        and selected_full["max_drawdown"] > benchmark_full["max_drawdown"]
        and beats_incumbent
    )

    if selected != "baseline_75_25":
        challenger_returns = returns_by_candidate[selected]
        incumbent_returns = returns_by_candidate["baseline_75_25"]
        bootstrap = paired_block_bootstrap(challenger_returns, incumbent_returns)
        rolling_three = rolling_advantage_summary(
            challenger_returns, incumbent_returns, window_days=756
        )
        rolling_five = rolling_advantage_summary(
            challenger_returns, incumbent_returns, window_days=1260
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
        pd.DataFrame(robustness_rows).to_csv(
            OUTPUT_DIR / f"{profile_name}_selected_vs_incumbent_robustness.csv",
            index=False,
        )
    else:
        bootstrap = None
        rolling_three = None
        rolling_five = None

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results.to_csv(OUTPUT_DIR / f"{profile_name}_candidate_metrics.csv", index=False)
    ranking.to_csv(OUTPUT_DIR / f"{profile_name}_selection_ranking.csv", index=False)
    pd.DataFrame(returns_by_candidate).to_csv(
        OUTPUT_DIR / f"{profile_name}_candidate_daily_returns.csv",
        index_label="Date",
    )
    candidates[selected].loc[evaluation_start:].to_csv(
        OUTPUT_DIR / f"{profile_name}_selected_weights.csv",
        index_label="Date",
    )

    print(f"\n{'=' * 96}")
    print(f"{profile_name.upper()} RESEARCH | benchmark {profile.benchmark} | selected through 2019: {selected}")
    print(f"{'=' * 96}")
    display = results[
        results["period"].isin(["validation", "confirmation", "quarantine", "full"])
    ].copy()
    display["CAGR"] = display["cagr"].map(lambda value: f"{value * 100:.2f}%")
    display["Sharpe"] = display["sharpe"].map(lambda value: f"{value:.2f}")
    display["Max DD"] = display["max_drawdown"].map(lambda value: f"{value * 100:.2f}%")
    print(display[["model", "period", "CAGR", "Sharpe", "Max DD"]].to_string(index=False))
    print(f"\nPROMOTION GATE: {'PASS' if passed_holdout else 'FAIL'}")
    print(f"STRICTLY BETTER THAN 75/25 INCUMBENT: {'YES' if beats_incumbent else 'NO'}")
    if bootstrap is not None and rolling_three is not None and rolling_five is not None:
        print("\nSELECTED MODEL VS INCUMBENT ROBUSTNESS")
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
    latest = candidates[selected].iloc[-1]
    print("Latest selected-model allocation:")
    for ticker, weight in latest[latest.gt(0.0001)].sort_values(ascending=False).items():
        print(f"  {ticker:>4}: {weight * 100:5.1f}%")
    return results, selected, passed_holdout


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["all", *PROFILES], default="all")
    parser.add_argument("--start", default="2007-01-01")
    parser.add_argument("--cost-bps", type=float, default=COST_BPS)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    selected_profiles = list(PROFILES) if args.profile == "all" else [args.profile]
    tickers = {CASH_TICKER, "SPY"}
    for name in selected_profiles:
        tickers.update(PROFILES[name].assets)
        old_profile = "diversified" if name == "balanced" else "tech"
        tickers.update(TACTICAL_UNIVERSES[old_profile])

    print("Downloading adjusted daily data for frozen challengers...")
    opens, closes = download_market_data(sorted(tickers), args.start)
    summary = []
    for name in selected_profiles:
        _, selected, passed = evaluate_profile(name, opens, closes, args.cost_bps)
        summary.append({"profile": name, "selected": selected, "holdout_gate": passed})
    print("\nSELECTION SUMMARY")
    print(pd.DataFrame(summary).to_string(index=False))
    print(f"\nResearch artifacts saved under: {OUTPUT_DIR}")
    print("A failed holdout gate means no model should be promoted, regardless of its backtest chart.")


if __name__ == "__main__":
    main()
