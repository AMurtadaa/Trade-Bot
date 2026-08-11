"""Pre-specified strategy challengers used by the research harness.

The rules in this module intentionally stay simple.  They combine only effects
with broad published evidence: absolute trend, relative momentum,
diversification, inverse-volatility sizing, and optional volatility control.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from portfolio_model import CASH_TICKER, capped_inverse_volatility


@dataclass(frozen=True)
class RotationConfig:
    """Frozen rules for one monthly rotation model."""

    top_n: int | None
    sizing: str
    max_weight: float = 1.0
    trend_days: int = 200
    volatility_days: int = 63
    skip_recent_days: int = 21
    momentum_days: tuple[int, ...] = (63, 126, 252)
    require_trend: bool = True
    require_cash_hurdle: bool = True


def _monthly_rebalance_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    months = index.to_period("M")
    return index[np.r_[True, months[1:] != months[:-1]]]


def _composite_momentum(
    closes: pd.DataFrame,
    lookbacks: tuple[int, ...],
    skip_recent_days: int,
) -> pd.DataFrame:
    components = [
        closes.shift(skip_recent_days).div(closes.shift(lookback)).sub(1.0)
        for lookback in lookbacks
    ]
    return sum(components) / len(components)


def build_rotation_weights(
    closes: pd.DataFrame,
    assets: list[str],
    config: RotationConfig,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Build monthly cross-asset targets from information at the prior close."""
    required = list(dict.fromkeys([*assets, CASH_TICKER]))
    prices = closes.reindex(columns=required)
    asset_prices = prices[assets]
    momentum = _composite_momentum(
        asset_prices,
        config.momentum_days,
        config.skip_recent_days,
    )
    cash_momentum = _composite_momentum(
        prices[[CASH_TICKER]],
        config.momentum_days,
        config.skip_recent_days,
    )[CASH_TICKER]
    trend = asset_prices.gt(asset_prices.rolling(config.trend_days).mean())
    volatility = (
        asset_prices.pct_change(fill_method=None)
        .rolling(config.volatility_days)
        .std()
        .mul(np.sqrt(252.0))
    )

    weights = pd.DataFrame(np.nan, index=prices.index, columns=required)
    rebalance_dates = _monthly_rebalance_dates(prices.index)
    history_ready = momentum.notna().all(axis=1) & cash_momentum.notna()
    ready_dates = history_ready[history_ready].index
    if ready_dates.empty:
        raise RuntimeError("Not enough data for the research momentum signals.")
    first_signal_date = ready_dates[0]

    for date in rebalance_dates:
        location = prices.index.get_loc(date)
        target = pd.Series(0.0, index=required)
        if location == 0:
            target[CASH_TICKER] = 1.0
            weights.loc[date] = target
            continue

        signal_date = prices.index[location - 1]
        scores = momentum.loc[signal_date]
        eligible = scores.notna() & volatility.loc[signal_date].notna()
        if config.require_trend:
            eligible &= trend.loc[signal_date]
        if config.require_cash_hurdle:
            eligible &= scores.gt(cash_momentum.loc[signal_date])

        ranked = scores[eligible].sort_values(ascending=False)
        if config.top_n is not None:
            ranked = ranked.head(config.top_n)
        selected = ranked.index.tolist()

        if selected:
            if config.sizing == "equal":
                selected_weights = pd.Series(1.0 / len(selected), index=selected)
            elif config.sizing == "inverse_volatility":
                selected_weights = capped_inverse_volatility(
                    volatility.loc[signal_date, selected],
                    cap=config.max_weight,
                )
            else:
                raise ValueError(f"Unknown sizing method: {config.sizing}")
            target.loc[selected_weights.index] = selected_weights

        target[CASH_TICKER] = max(0.0, 1.0 - target[assets].sum())
        weights.loc[date] = target

    weights = weights.ffill().fillna(0.0)
    empty = weights.sum(axis=1).eq(0.0)
    weights.loc[empty, CASH_TICKER] = 1.0
    weights = weights.div(weights.sum(axis=1), axis=0)

    evaluation_dates = rebalance_dates[rebalance_dates > first_signal_date]
    if evaluation_dates.empty:
        raise RuntimeError("Not enough post-warmup history for research evaluation.")
    return weights, evaluation_dates[0]


def combine_weight_sets(
    weight_sets: list[pd.DataFrame],
    allocations: list[float] | None = None,
) -> pd.DataFrame:
    """Combine independent models into a fully invested ensemble."""
    if not weight_sets:
        raise ValueError("At least one weight set is required.")
    if allocations is None:
        allocations = [1.0 / len(weight_sets)] * len(weight_sets)
    if len(allocations) != len(weight_sets) or not np.isclose(sum(allocations), 1.0):
        raise ValueError("Ensemble allocations must match models and sum to one.")

    index = weight_sets[0].index
    columns = sorted(set().union(*(frame.columns for frame in weight_sets)))
    combined = pd.DataFrame(0.0, index=index, columns=columns)
    for frame, allocation in zip(weight_sets, allocations):
        combined = combined.add(
            frame.reindex(index=index, columns=columns, fill_value=0.0).mul(allocation),
            fill_value=0.0,
        )
    return combined.div(combined.sum(axis=1), axis=0)


def permanent_asset_weights(index: pd.DatetimeIndex, ticker: str) -> pd.DataFrame:
    """Create a fully invested permanent holding for use as an ensemble component."""
    return pd.DataFrame({ticker: 1.0, CASH_TICKER: 0.0}, index=index)


def blend_with_core(
    tactical_weights: pd.DataFrame,
    core_ticker: str,
    core_weight: float,
) -> pd.DataFrame:
    """Keep a strategic core while an ensemble manages the remaining capital."""
    if not 0.0 <= core_weight <= 1.0:
        raise ValueError("core_weight must be between zero and one.")
    result = tactical_weights.mul(1.0 - core_weight)
    if core_ticker not in result:
        result[core_ticker] = 0.0
    result[core_ticker] += core_weight
    return result.reindex(sorted(result.columns), axis=1)


def apply_volatility_target(
    weights: pd.DataFrame,
    closes: pd.DataFrame,
    target_volatility: float,
    lookback_days: int = 63,
) -> pd.DataFrame:
    """Scale monthly risky exposure down when trailing portfolio risk is high.

    Leverage is deliberately forbidden: exposure may fall toward BIL but may
    never exceed the unscaled model target.
    """
    if target_volatility <= 0.0:
        raise ValueError("target_volatility must be positive.")
    columns = list(weights.columns)
    prices = closes.reindex(index=weights.index, columns=columns)
    returns = prices.pct_change(fill_method=None)
    adjusted = weights.copy()
    rebalance = weights.ne(weights.shift()).any(axis=1)

    for date in weights.index[rebalance]:
        location = weights.index.get_loc(date)
        if location == 0:
            continue
        signal_date = weights.index[location - 1]
        target = weights.loc[date].fillna(0.0)
        history = returns.loc[:signal_date].tail(lookback_days)
        if len(history) < lookback_days:
            continue
        portfolio_history = history.fillna(0.0).dot(target.reindex(columns).fillna(0.0))
        forecast_volatility = portfolio_history.std(ddof=1) * np.sqrt(252.0)
        if not np.isfinite(forecast_volatility) or forecast_volatility <= 0.0:
            continue
        scale = min(1.0, target_volatility / forecast_volatility)
        risky_columns = [column for column in columns if column != CASH_TICKER]
        adjusted.loc[date, risky_columns] = target[risky_columns] * scale
        adjusted.loc[date, CASH_TICKER] = 1.0 - adjusted.loc[date, risky_columns].sum()

    return adjusted.where(rebalance).ffill().fillna(0.0)
