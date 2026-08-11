"""Faithful, pre-specified implementations of reproducible NexusTrade tactics."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_model import CASH_TICKER


def scheduled_rebalances(index: pd.DatetimeIndex, frequency: str) -> pd.Series:
    """Mark the first available session in each requested schedule period."""
    mask = pd.Series(False, index=index)
    if frequency == "annual":
        periods = index.to_period("Y")
        mask.iloc[np.r_[True, periods[1:] != periods[:-1]]] = True
    elif frequency == "monthly":
        periods = index.to_period("M")
        mask.iloc[np.r_[True, periods[1:] != periods[:-1]]] = True
    elif frequency == "14_calendar_days":
        last_rebalance: pd.Timestamp | None = None
        for date in index:
            if last_rebalance is None or (date - last_rebalance).days >= 14:
                mask.loc[date] = True
                last_rebalance = date
    else:
        raise ValueError(f"Unknown rebalance frequency: {frequency}")
    return mask


def constant_weights(
    index: pd.DatetimeIndex,
    allocations: dict[str, float],
) -> pd.DataFrame:
    """Create a constant target allocation, including zero cash when fully invested."""
    if any(weight < 0.0 for weight in allocations.values()):
        raise ValueError("Allocations cannot be negative.")
    if sum(allocations.values()) > 1.0 + 1e-12:
        raise ValueError("Allocations cannot exceed 100%.")
    data = {ticker: np.full(len(index), weight) for ticker, weight in allocations.items()}
    data[CASH_TICKER] = np.full(len(index), 1.0 - sum(allocations.values()))
    return pd.DataFrame(data, index=index)


def moving_average_regime_weights(
    closes: pd.DataFrame,
    ticker: str,
    short_days: int = 50,
    long_days: int = 200,
) -> pd.DataFrame:
    """Hold an asset when its prior-close short average is above its long average."""
    short_average = closes[ticker].rolling(short_days).mean()
    long_average = closes[ticker].rolling(long_days).mean()
    invested = short_average.gt(long_average).shift(1).fillna(False).astype(float)
    return pd.DataFrame(
        {ticker: invested, CASH_TICKER: 1.0 - invested},
        index=closes.index,
    )


def relative_strength_index(prices: pd.Series, days: int = 14) -> pd.Series:
    """Calculate Wilder-style RSI without future information."""
    changes = prices.diff()
    gains = changes.clip(lower=0.0)
    losses = -changes.clip(upper=0.0)
    average_gain = gains.ewm(alpha=1.0 / days, adjust=False, min_periods=days).mean()
    average_loss = losses.ewm(alpha=1.0 / days, adjust=False, min_periods=days).mean()
    relative_strength = average_gain.div(average_loss.replace(0.0, np.nan))
    rsi = 100.0 - 100.0 / (1.0 + relative_strength)
    rsi = rsi.where(average_loss.ne(0.0), 100.0)
    return rsi


def trend_filtered_rsi_weights(
    closes: pd.DataFrame,
    ticker: str,
    rsi_days: int = 14,
    entry_rsi: float = 30.0,
    exit_rsi: float = 70.0,
    short_days: int = 50,
    long_days: int = 200,
) -> pd.DataFrame:
    """Enter an oversold uptrend; exit when overbought or the trend breaks."""
    prices = closes[ticker]
    rsi = relative_strength_index(prices, rsi_days)
    uptrend = prices.rolling(short_days).mean().gt(prices.rolling(long_days).mean())
    invested = pd.Series(0.0, index=closes.index)
    holding = False

    for location in range(1, len(closes.index)):
        signal_date = closes.index[location - 1]
        if holding and (rsi.loc[signal_date] > exit_rsi or not bool(uptrend.loc[signal_date])):
            holding = False
        elif (
            not holding
            and rsi.loc[signal_date] < entry_rsi
            and bool(uptrend.loc[signal_date])
        ):
            holding = True
        invested.iloc[location] = float(holding)

    return pd.DataFrame(
        {ticker: invested, CASH_TICKER: 1.0 - invested},
        index=closes.index,
    )

