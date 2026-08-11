"""Test a predeclared 40% tactical sleeve against 25% and QQQ buy-and-hold."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from backtest_engine import backtest_portfolio, download_market_data, performance_metrics
from portfolio_model import (
    CASH_TICKER,
    CORE_TACTICAL_CONFIGS,
    TACTICAL_UNIVERSES,
    blend_core_and_tactical_weights,
    build_monthly_weights,
)


OUTPUT_DIR = Path(__file__).resolve().parent / "research" / "sleeve_40"
PRIMARY_COST_BPS = 10.0
BOOTSTRAP_SAMPLES = 2_000
BLOCK_DAYS = 21


def paired_block_bootstrap(
    strategy: pd.Series,
    benchmark: pd.Series,
    samples: int = BOOTSTRAP_SAMPLES,
    block_days: int = BLOCK_DAYS,
    seed: int = 40,
) -> dict[str, float]:
    """Bootstrap paired daily paths in blocks and return advantage intervals."""
    aligned = pd.concat(
        [strategy.rename("strategy"), benchmark.rename("benchmark")], axis=1
    ).dropna()
    values = aligned.to_numpy()
    length = len(values)
    if length < block_days:
        raise ValueError("Not enough aligned returns for block bootstrap.")
    generator = np.random.default_rng(seed)
    blocks_needed = int(np.ceil(length / block_days))
    starts = np.arange(length - block_days + 1)
    mean_diffs = np.empty(samples)

    for sample in range(samples):
        chosen = generator.choice(starts, size=blocks_needed, replace=True)
        indices = np.concatenate(
            [np.arange(start, start + block_days) for start in chosen]
        )[:length]
        draw = values[indices]
        mean_diffs[sample] = (draw[:, 0].mean() - draw[:, 1].mean()) * 252.0

    lower, median, upper = np.quantile(mean_diffs, [0.025, 0.5, 0.975])
    return {
        "annual_mean_diff_p025": float(lower),
        "annual_mean_diff_median": float(median),
        "annual_mean_diff_p975": float(upper),
    }


def rolling_summary(
    strategy: pd.Series, benchmark: pd.Series, window_days: int
) -> dict[str, float]:
    """Summarize rolling CAGR advantages for an identical return window."""
    aligned = pd.concat(
        [strategy.rename("strategy"), benchmark.rename("benchmark")], axis=1
    ).dropna()
    equity = (1.0 + aligned).cumprod()
    years = window_days / 252.0
    cagr = equity.div(equity.shift(window_days)).pow(1.0 / years).sub(1.0).dropna()
    difference = cagr["strategy"] - cagr["benchmark"]
    return {
        "windows": float(len(difference)),
        "win_rate": float(difference.gt(0.0).mean()),
        "median_cagr_difference": float(difference.median()),
        "worst_cagr_difference": float(difference.min()),
    }


def promotion_gate(
    challenger: dict[str, dict[str, float]],
    incumbent: dict[str, dict[str, float]],
    benchmark: dict[str, dict[str, float]],
    bootstrap: dict[str, float],
) -> dict[str, bool]:
    """Apply the frozen promotion conditions without subjective overrides."""
    checks = {
        "full_cagr_above_qqq": challenger["full"]["cagr"] > benchmark["full"]["cagr"],
        "full_cagr_above_25pct": challenger["full"]["cagr"] > incumbent["full"]["cagr"],
        "full_sharpe_above_qqq": challenger["full"]["sharpe"] > benchmark["full"]["sharpe"],
        "full_drawdown_no_worse_than_qqq": (
            challenger["full"]["max_drawdown"] >= benchmark["full"]["max_drawdown"]
        ),
        "2020_2024_cagr_above_qqq": (
            challenger["2020_2024"]["cagr"] > benchmark["2020_2024"]["cagr"]
        ),
        "2025_present_cagr_above_qqq": (
            challenger["2025_present"]["cagr"] > benchmark["2025_present"]["cagr"]
        ),
        "bootstrap_lower_bound_positive": bootstrap["annual_mean_diff_p025"] > 0.0,
    }
    checks["promote"] = all(checks.values())
    return checks


def metrics_by_period(
    returns: pd.Series, periods: dict[str, tuple[pd.Timestamp, pd.Timestamp]]
) -> dict[str, dict[str, float]]:
    return {
        name: performance_metrics(returns.loc[start:end])
        for name, (start, end) in periods.items()
    }


def main() -> None:
    assets = TACTICAL_UNIVERSES["tech"]
    tickers = [CASH_TICKER, "QQQ", *assets]
    print("Downloading adjusted daily data for the 40% sleeve experiment...")
    opens, closes = download_market_data(tickers, start="2007-01-01")
    sleeve, evaluation_start = build_monthly_weights(
        closes.reindex(columns=[*assets, CASH_TICKER]),
        assets,
        CORE_TACTICAL_CONFIGS["tech"],
    )
    sleeve = sleeve.loc[evaluation_start:]
    aligned_opens = opens.loc[evaluation_start:]

    weight_sets = {
        "incumbent_25pct_sleeve": blend_core_and_tactical_weights(sleeve, "QQQ", 0.75),
        "challenger_40pct_sleeve": blend_core_and_tactical_weights(sleeve, "QQQ", 0.60),
    }
    results = {
        name: backtest_portfolio(
            aligned_opens.reindex(columns=weights.columns), weights, PRIMARY_COST_BPS
        )
        for name, weights in weight_sets.items()
    }
    qqq_returns = aligned_opens["QQQ"].pct_change(fill_method=None).fillna(0.0)
    end = aligned_opens.index[-1]
    periods = {
        "full": (evaluation_start, end),
        "2015_2019": (pd.Timestamp("2015-01-01"), pd.Timestamp("2019-12-31")),
        "2020_2024": (pd.Timestamp("2020-01-01"), pd.Timestamp("2024-12-31")),
        "2025_present": (pd.Timestamp("2025-01-01"), end),
    }
    all_metrics = {
        name: metrics_by_period(result["strategy_return"], periods)
        for name, result in results.items()
    }
    all_metrics["qqq_buy_hold"] = metrics_by_period(qqq_returns, periods)
    challenger_returns = results["challenger_40pct_sleeve"]["strategy_return"]
    bootstrap = paired_block_bootstrap(challenger_returns, qqq_returns)
    gate = promotion_gate(
        all_metrics["challenger_40pct_sleeve"],
        all_metrics["incumbent_25pct_sleeve"],
        all_metrics["qqq_buy_hold"],
        bootstrap,
    )

    metric_rows = []
    for model, period_metrics in all_metrics.items():
        for period, values in period_metrics.items():
            metric_rows.append({"model": model, "period": period, **values})

    stress_rows = []
    challenger_weights = weight_sets["challenger_40pct_sleeve"]
    for cost in (0.0, 10.0, 25.0, 50.0):
        stressed = backtest_portfolio(
            aligned_opens.reindex(columns=challenger_weights.columns),
            challenger_weights,
            cost,
        )
        stress_rows.append(
            {"scenario": f"{cost:.0f} bps", **performance_metrics(stressed["strategy_return"])}
        )
    delayed = backtest_portfolio(
        aligned_opens.reindex(columns=challenger_weights.columns),
        challenger_weights,
        PRIMARY_COST_BPS,
        execution_delay_days=1,
    )
    stress_rows.append(
        {"scenario": "10 bps + 1-day delay", **performance_metrics(delayed["strategy_return"])}
    )
    rolling = {
        "rolling_3y": rolling_summary(challenger_returns, qqq_returns, 756),
        "rolling_5y": rolling_summary(challenger_returns, qqq_returns, 1260),
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(metric_rows).to_csv(OUTPUT_DIR / "metrics.csv", index=False)
    pd.DataFrame(stress_rows).to_csv(OUTPUT_DIR / "execution_stress.csv", index=False)
    pd.DataFrame(
        [{"check": check, "passes": value} for check, value in gate.items()]
    ).to_csv(OUTPUT_DIR / "promotion_gate.csv", index=False)
    pd.DataFrame(
        [{"diagnostic": "bootstrap", "metric": key, "value": value} for key, value in bootstrap.items()]
        + [
            {"diagnostic": diagnostic, "metric": key, "value": value}
            for diagnostic, values in rolling.items()
            for key, value in values.items()
        ]
    ).to_csv(OUTPUT_DIR / "robustness.csv", index=False)
    pd.DataFrame(
        {
            "incumbent_25pct_sleeve": results["incumbent_25pct_sleeve"]["strategy_return"],
            "challenger_40pct_sleeve": challenger_returns,
            "qqq_buy_hold": qqq_returns,
        }
    ).to_csv(OUTPUT_DIR / "daily_returns.csv", index_label="Date")
    challenger_weights.to_csv(OUTPUT_DIR / "challenger_weights.csv", index_label="Date")

    print("\n================ 40% SLEEVE EXPERIMENT ================")
    for model in ("incumbent_25pct_sleeve", "challenger_40pct_sleeve", "qqq_buy_hold"):
        values = all_metrics[model]["full"]
        print(
            f"{model:27} CAGR {values['cagr'] * 100:6.2f}% | "
            f"Sharpe {values['sharpe']:5.2f} | DD {values['max_drawdown'] * 100:7.2f}%"
        )
    print("\nPROMOTION CHECKS")
    for check, passed in gate.items():
        print(f"  {check:38} {'PASS' if passed else 'FAIL'}")
    print(
        "\nAnnual mean advantage vs QQQ, bootstrap 95% interval: "
        f"{bootstrap['annual_mean_diff_p025'] * 100:.2f}% to "
        f"{bootstrap['annual_mean_diff_p975'] * 100:.2f}%"
    )
    print(
        f"Rolling wins vs QQQ: 3y {rolling['rolling_3y']['win_rate'] * 100:.1f}% | "
        f"5y {rolling['rolling_5y']['win_rate'] * 100:.1f}%"
    )
    print("\nLatest 40% sleeve target:")
    latest = challenger_weights.iloc[-1]
    for ticker, weight in latest[latest.gt(0.0001)].sort_values(ascending=False).items():
        print(f"  {ticker:>4}: {weight * 100:5.1f}%")
    print(f"\nArtifacts saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
