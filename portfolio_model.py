"""Portfolio model: universe definitions, signals, and target allocations."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


CASH_TICKER = "BIL"

# ETF-only universes reduce company-specific risk compared with individual stocks.
UNIVERSES = {
    "diversified": ["SPY", "EFA", "EEM", "IEF", "GLD", "DBC"],
    "tech": ["QQQ", "XLK", "SMH", "IGV"],
}

# Frozen benchmark-aware experiment: keep 75% permanently invested in the
# profile's core and let only 25% follow the tactical rules.
CORE_WEIGHT = 0.75
CORE_TICKERS = {"diversified": "SPY", "tech": "QQQ"}
TACTICAL_UNIVERSES = {
    "diversified": ["EFA", "EEM", "IEF", "GLD", "DBC"],
    "tech": ["SMH", "IGV"],
}


@dataclass(frozen=True)
class StrategyConfig:
    """All adjustable rules for one portfolio profile."""

    top_n: int
    max_weight: float
    cost_bps: float = 10.0
    trend_days: int = 200
    volatility_days: int = 63
    skip_recent_days: int = 21
    momentum_days: tuple[int, ...] = (63, 126, 252)


CONFIGS = {
    "diversified": StrategyConfig(top_n=3, max_weight=0.40),
    "tech": StrategyConfig(top_n=2, max_weight=0.50),
}

CORE_TACTICAL_CONFIGS = {
    "diversified": StrategyConfig(top_n=2, max_weight=0.50),
    "tech": StrategyConfig(top_n=1, max_weight=1.00),
}


def compute_signals(
    closes: pd.DataFrame,
    assets: list[str],
    config: StrategyConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Calculate composite momentum, trend state, and realized volatility."""
    asset_close = closes[assets]
    momentum_parts = [
        asset_close.shift(config.skip_recent_days).div(asset_close.shift(lookback)).sub(1.0)
        for lookback in config.momentum_days
    ]
    momentum = sum(momentum_parts) / len(momentum_parts)
    trend = asset_close.gt(asset_close.rolling(config.trend_days).mean())
    volatility = (
        asset_close.pct_change(fill_method=None)
        .rolling(config.volatility_days)
        .std()
        .mul(np.sqrt(252.0))
    )
    return momentum, trend, volatility


def capped_inverse_volatility(volatility: pd.Series, cap: float) -> pd.Series:
    """Give less weight to volatile assets while enforcing a position cap."""
    inverse = 1.0 / volatility.replace(0.0, np.nan)
    inverse = inverse.replace([np.inf, -np.inf], np.nan).dropna()
    if inverse.empty:
        return pd.Series(dtype=float)

    weights = pd.Series(0.0, index=inverse.index)
    remaining = list(inverse.index)
    remaining_capital = 1.0

    while remaining:
        proposed = inverse[remaining] / inverse[remaining].sum() * remaining_capital
        over_cap = proposed[proposed > cap].index.tolist()
        if not over_cap:
            weights.loc[remaining] = proposed
            break
        for ticker in over_cap:
            weights.loc[ticker] = cap
            remaining_capital -= cap
            remaining.remove(ticker)

    return weights


def build_monthly_weights(
    closes: pd.DataFrame,
    assets: list[str],
    config: StrategyConfig,
) -> tuple[pd.DataFrame, pd.Timestamp]:
    """Create monthly target weights using only information from the prior close."""
    momentum, trend, volatility = compute_signals(closes, assets, config)
    columns = assets + [CASH_TICKER]
    weights = pd.DataFrame(np.nan, index=closes.index, columns=columns)

    month = closes.index.to_period("M")
    rebalance_dates = closes.index[np.r_[True, month[1:] != month[:-1]]]

    valid_history = momentum.notna().sum(axis=1).ge(config.top_n)
    valid_dates = valid_history[valid_history].index
    if valid_dates.empty:
        raise RuntimeError("Not enough price history to calculate momentum signals.")
    first_signal_date = valid_dates[0]

    for date in rebalance_dates:
        location = closes.index.get_loc(date)
        row = pd.Series(0.0, index=columns)
        if location == 0:
            row[CASH_TICKER] = 1.0
            weights.loc[date] = row
            continue

        signal_date = closes.index[location - 1]
        scores = momentum.loc[signal_date]
        eligible = trend.loc[signal_date] & scores.notna() & volatility.loc[signal_date].notna()
        selected = scores[eligible].nlargest(config.top_n).index.tolist()

        if selected:
            risk_weights = capped_inverse_volatility(
                volatility.loc[signal_date, selected], config.max_weight
            )
            row.loc[risk_weights.index] = risk_weights
        row[CASH_TICKER] = max(0.0, 1.0 - row[assets].sum())
        weights.loc[date] = row

    weights = weights.ffill()
    weights[CASH_TICKER] = weights[CASH_TICKER].fillna(1.0)
    weights[assets] = weights[assets].fillna(0.0)

    evaluation_dates = rebalance_dates[rebalance_dates > first_signal_date]
    if evaluation_dates.empty:
        raise RuntimeError("Not enough post-warmup data to evaluate the strategy.")
    return weights, evaluation_dates[0]


def blend_core_and_tactical_weights(
    tactical_weights: pd.DataFrame,
    core_ticker: str,
    core_weight: float = CORE_WEIGHT,
) -> pd.DataFrame:
    """Combine a permanent benchmark core with a smaller tactical sleeve."""
    if not 0.0 <= core_weight <= 1.0:
        raise ValueError("core_weight must be between 0 and 1.")

    blended = tactical_weights.mul(1.0 - core_weight)
    if core_ticker not in blended.columns:
        blended[core_ticker] = 0.0
    blended[core_ticker] = blended[core_ticker].add(core_weight)
    return blended.reindex(sorted(blended.columns), axis=1)
