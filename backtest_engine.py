"""Market-data, simulation, performance, and output utilities."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yfinance as yf

from portfolio_model import CASH_TICKER


CANONICAL_EVALUATION_START = pd.Timestamp("2008-06-02")
UNIVERSAL_LEVERAGED_START = pd.Timestamp("2010-01-04")


def download_market_data(tickers: list[str], start: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Download complete adjusted Open and Close matrices with targeted retries."""
    requested = sorted(set(tickers))

    def fetch(symbols: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
        raw = yf.download(
            symbols,
            start=start,
            auto_adjust=True,
            actions=False,
            progress=False,
            group_by="column",
            threads=False,
            timeout=30,
        )
        if raw.empty:
            return pd.DataFrame(), pd.DataFrame()
        if not isinstance(raw.columns, pd.MultiIndex):
            ticker = symbols[0]
            batch_opens = raw[["Open"]].rename(columns={"Open": ticker})
            batch_closes = raw[["Close"]].rename(columns={"Close": ticker})
        else:
            batch_opens = raw["Open"].copy()
            batch_closes = raw["Close"].copy()
        return batch_opens, batch_closes

    opens, closes = fetch(requested)
    missing = [
        ticker
        for ticker in requested
        if ticker not in opens
        or ticker not in closes
        or opens[ticker].dropna().empty
        or closes[ticker].dropna().empty
    ]
    for ticker in missing:
        retry_open = pd.DataFrame()
        retry_close = pd.DataFrame()
        for _ in range(3):
            retry_open, retry_close = fetch([ticker])
            if not retry_open.empty and not retry_close.empty:
                break
        if not retry_open.empty and not retry_close.empty:
            opens[ticker] = retry_open[ticker]
            closes[ticker] = retry_close[ticker]

    still_missing = [
        ticker
        for ticker in requested
        if ticker not in opens
        or ticker not in closes
        or opens[ticker].dropna().empty
        or closes[ticker].dropna().empty
    ]
    if still_missing:
        raise RuntimeError(
            "Market data remained incomplete after three retries: "
            + ", ".join(still_missing)
        )

    opens.index = pd.to_datetime(opens.index).tz_localize(None)
    closes.index = pd.to_datetime(closes.index).tz_localize(None)
    return (
        opens.reindex(columns=requested).sort_index(),
        closes.reindex(columns=requested).sort_index(),
    )


def download_adjusted_ohlc(
    tickers: list[str], start: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Download adjusted open, high, low, and close matrices with retries."""
    requested = sorted(set(tickers))
    fields = ("Open", "High", "Low", "Close")

    def fetch(symbols: list[str]) -> dict[str, pd.DataFrame]:
        raw = yf.download(
            symbols,
            start=start,
            auto_adjust=True,
            actions=False,
            progress=False,
            group_by="column",
            threads=False,
            timeout=30,
        )
        if raw.empty:
            return {field: pd.DataFrame() for field in fields}
        if not isinstance(raw.columns, pd.MultiIndex):
            ticker = symbols[0]
            return {
                field: raw[[field]].rename(columns={field: ticker})
                for field in fields
            }
        return {field: raw[field].copy() for field in fields}

    matrices = fetch(requested)
    missing = [
        ticker
        for ticker in requested
        if any(
            ticker not in matrices[field]
            or matrices[field][ticker].dropna().empty
            for field in fields
        )
    ]
    for ticker in missing:
        retry = {field: pd.DataFrame() for field in fields}
        for _ in range(3):
            retry = fetch([ticker])
            if all(not retry[field].empty for field in fields):
                break
        if all(not retry[field].empty for field in fields):
            for field in fields:
                matrices[field][ticker] = retry[field][ticker]

    still_missing = [
        ticker
        for ticker in requested
        if any(
            ticker not in matrices[field]
            or matrices[field][ticker].dropna().empty
            for field in fields
        )
    ]
    if still_missing:
        raise RuntimeError(
            "Adjusted OHLC data remained incomplete after three retries: "
            + ", ".join(still_missing)
        )

    ordered = []
    for field in fields:
        matrix = matrices[field]
        matrix.index = pd.to_datetime(matrix.index).tz_localize(None)
        ordered.append(matrix.reindex(columns=requested).sort_index())
    return tuple(ordered)  # type: ignore[return-value]


def load_market_data_snapshot(
    tickers: list[str],
    start: str,
    snapshot_dir: Path,
    refresh: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load one reproducible adjusted-price snapshot, downloading only when needed."""
    requested = sorted(set(tickers))
    opens_path = snapshot_dir / "adjusted_opens.csv"
    closes_path = snapshot_dir / "adjusted_closes.csv"
    metadata_path = snapshot_dir / "metadata.json"

    if opens_path.exists() and closes_path.exists() and not refresh:
        opens = pd.read_csv(opens_path, index_col="Date", parse_dates=True)
        closes = pd.read_csv(closes_path, index_col="Date", parse_dates=True)
        missing = [
            ticker
            for ticker in requested
            if ticker not in opens.columns
            or ticker not in closes.columns
            or opens[ticker].dropna().empty
            or closes[ticker].dropna().empty
        ]
        if not missing:
            fingerprint = hashlib.sha256(
                opens_path.read_bytes() + closes_path.read_bytes()
            ).hexdigest()[:16]
            print(
                f"Using frozen market snapshot through {opens.index[-1].date()} "
                f"| fingerprint {fingerprint}"
            )
            return (
                opens.reindex(columns=requested).sort_index(),
                closes.reindex(columns=requested).sort_index(),
            )

    opens, closes = download_market_data(requested, start=start)
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    opens.to_csv(opens_path, index_label="Date")
    closes.to_csv(closes_path, index_label="Date")
    fingerprint = hashlib.sha256(
        opens_path.read_bytes() + closes_path.read_bytes()
    ).hexdigest()
    metadata = {
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "requested_start": start,
        "first_session": opens.index[0].date().isoformat(),
        "last_session": opens.index[-1].date().isoformat(),
        "tickers": requested,
        "sha256": fingerprint,
        "source": "Yahoo Finance via yfinance; auto_adjust=True",
    }
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(
        f"Saved frozen market snapshot through {opens.index[-1].date()} "
        f"| fingerprint {fingerprint[:16]}"
    )
    return opens, closes


def open_to_open_returns(
    open_prices: pd.Series,
    start: pd.Timestamp,
    end: pd.Timestamp | None = None,
) -> pd.Series:
    """Create buy-and-hold returns initialized at zero on the stated start date."""
    evaluated = open_prices.loc[start:end].dropna()
    if evaluated.empty:
        raise ValueError("No open prices are available in the evaluation window.")
    returns = evaluated.pct_change(fill_method=None).fillna(0.0)
    returns.iloc[0] = 0.0
    return returns


def backtest_from_start(
    opens: pd.DataFrame,
    weights: pd.DataFrame,
    start: pd.Timestamp,
    cost_bps: float,
    execution_delay_days: int = 0,
) -> pd.DataFrame:
    """Restart a strategy at the stated open so its first reported return is zero."""
    evaluated_weights = weights.loc[start:].copy()
    if evaluated_weights.empty:
        raise ValueError("No strategy weights are available on or after the start date.")
    evaluated_opens = opens.reindex(
        index=evaluated_weights.index, columns=evaluated_weights.columns
    )
    result = backtest_portfolio(
        evaluated_opens,
        evaluated_weights,
        cost_bps=cost_bps,
        execution_delay_days=execution_delay_days,
    )
    result.iloc[0, result.columns.get_loc("gross_return")] = 0.0
    result.iloc[0, result.columns.get_loc("strategy_return")] = 0.0
    return result


def backtest_portfolio(
    opens: pd.DataFrame,
    weights: pd.DataFrame,
    cost_bps: float,
    execution_delay_days: int = 0,
) -> pd.DataFrame:
    """Simulate holdings that drift between target-weight rebalance dates."""
    if execution_delay_days < 0:
        raise ValueError("execution_delay_days cannot be negative.")

    aligned_open = opens.reindex(index=weights.index, columns=weights.columns)
    effective_weights = weights.shift(execution_delay_days).ffill().fillna(0.0)
    effective_weights[CASH_TICKER] = effective_weights[CASH_TICKER].where(
        effective_weights.sum(axis=1).gt(0), 1.0
    )
    effective_weights = effective_weights.div(effective_weights.sum(axis=1), axis=0)

    gross_returns = np.zeros(len(weights), dtype=float)
    net_returns = np.zeros(len(weights), dtype=float)
    turnovers = np.zeros(len(weights), dtype=float)
    cost_returns = np.zeros(len(weights), dtype=float)

    portfolio_value = 1.0
    holdings = effective_weights.iloc[0].to_numpy(dtype=float) * portfolio_value
    previous_prices = aligned_open.iloc[0].to_numpy(dtype=float)

    for index in range(1, len(weights)):
        current_prices = aligned_open.iloc[index].to_numpy(dtype=float)
        relatives = np.divide(
            current_prices,
            previous_prices,
            out=np.ones_like(current_prices),
            where=np.isfinite(current_prices) & np.isfinite(previous_prices) & (previous_prices != 0),
        )
        holdings *= relatives
        pretrade_value = float(holdings.sum())
        gross_returns[index] = pretrade_value / portfolio_value - 1.0

        target = effective_weights.iloc[index].to_numpy(dtype=float)
        previous_target = effective_weights.iloc[index - 1].to_numpy(dtype=float)
        if not np.allclose(target, previous_target, atol=1e-12, rtol=0.0):
            current_weights = holdings / pretrade_value
            turnover = 0.5 * float(np.abs(target - current_weights).sum())
            cost_dollars = pretrade_value * turnover * (cost_bps / 10_000.0)
            posttrade_value = pretrade_value - cost_dollars
            holdings = target * posttrade_value
            turnovers[index] = turnover
            cost_returns[index] = cost_dollars / portfolio_value
        else:
            posttrade_value = pretrade_value

        net_returns[index] = posttrade_value / portfolio_value - 1.0
        portfolio_value = posttrade_value
        previous_prices = current_prices

    return pd.DataFrame(
        {
            "gross_return": gross_returns,
            "turnover": turnovers,
            "cost": cost_returns,
            "strategy_return": net_returns,
        },
        index=weights.index,
    )


def performance_metrics(returns: pd.Series) -> dict[str, float]:
    """Calculate portfolio-level return and risk statistics."""
    returns = returns.dropna()
    if returns.empty:
        raise ValueError("Cannot calculate metrics for an empty return series.")

    equity = (1.0 + returns).cumprod()
    years = max((returns.index[-1] - returns.index[0]).days / 365.25, 1.0 / 252.0)
    cagr = equity.iloc[-1] ** (1.0 / years) - 1.0
    daily_std = returns.std(ddof=1)
    volatility = daily_std * np.sqrt(252.0)
    sharpe = returns.mean() / daily_std * np.sqrt(252.0) if daily_std > 0 else 0.0
    drawdown = equity.div(equity.cummax()).sub(1.0)
    max_drawdown = drawdown.min()
    calmar = cagr / abs(max_drawdown) if max_drawdown < 0 else np.nan
    return {
        "total_return": equity.iloc[-1] - 1.0,
        "cagr": cagr,
        "volatility": volatility,
        "sharpe": sharpe,
        "max_drawdown": max_drawdown,
        "calmar": calmar,
    }


def equal_weight_buy_hold_returns(
    opens: pd.DataFrame,
    tickers: list[str],
    start: pd.Timestamp,
) -> pd.Series:
    """Return a true equal-dollar buy-and-hold basket whose weights may drift."""
    prices = opens[tickers].loc[start:].dropna()
    if prices.empty:
        raise ValueError("No common price history for the equal-weight benchmark.")
    equity = prices.div(prices.iloc[0]).mean(axis=1)
    return equity.pct_change(fill_method=None).fillna(0.0)


def rolling_cagr_comparison(
    strategy_returns: pd.Series,
    benchmark_returns: pd.Series,
    window_days: int = 1260,
) -> pd.DataFrame:
    """Calculate rolling annualized five-year strategy and benchmark returns."""
    aligned = pd.concat(
        [strategy_returns.rename("strategy"), benchmark_returns.rename("benchmark")],
        axis=1,
    ).dropna()
    equity = (1.0 + aligned).cumprod()
    years = window_days / 252.0
    rolling = equity.div(equity.shift(window_days)).pow(1.0 / years).sub(1.0)
    rolling = rolling.dropna()
    rolling["excess"] = rolling["strategy"] - rolling["benchmark"]
    return rolling


def regime_performance(
    strategy_returns: pd.Series,
    benchmark_returns: pd.Series,
    benchmark_closes: pd.Series,
    trend_days: int = 200,
) -> pd.DataFrame:
    """Compare returns when the benchmark was above or below its prior 200-day MA."""
    moving_average = benchmark_closes.rolling(trend_days).mean()
    bull = benchmark_closes.shift(1).gt(moving_average.shift(1))
    aligned = pd.concat(
        [strategy_returns.rename("strategy"), benchmark_returns.rename("benchmark"), bull.rename("bull")],
        axis=1,
    ).dropna()

    rows = []
    for label, mask in (("Bull", aligned["bull"]), ("Bear", ~aligned["bull"])):
        subset = aligned.loc[mask, ["strategy", "benchmark"]]
        row = {"Regime": label, "Days": len(subset)}
        for column in ("strategy", "benchmark"):
            annual_return = (1.0 + subset[column]).prod() ** (252.0 / len(subset)) - 1.0
            annual_volatility = subset[column].std(ddof=1) * np.sqrt(252.0)
            row[f"{column}_return"] = annual_return
            row[f"{column}_volatility"] = annual_volatility
        rows.append(row)
    return pd.DataFrame(rows)


def completed_asset_trades(
    opens: pd.DataFrame,
    weights: pd.DataFrame,
    cost_bps: float,
) -> pd.DataFrame:
    """Extract completed ETF holding episodes for trade-level statistics."""
    records = []
    one_way_cost = cost_bps / 10_000.0

    for ticker in [column for column in weights.columns if column != CASH_TICKER]:
        position = weights[ticker].fillna(0.0).gt(1e-8)
        previous_position = position.shift(1, fill_value=False)
        entry_date = None
        entry_price = None

        for date in weights.index:
            is_held = bool(position.loc[date])
            was_held = bool(previous_position.loc[date])
            if is_held and not was_held:
                price = opens.at[date, ticker]
                if pd.notna(price):
                    entry_date = date
                    entry_price = float(price)
            elif not is_held and was_held and entry_date is not None:
                exit_price = opens.at[date, ticker]
                if pd.notna(exit_price):
                    net_return = (
                        (float(exit_price) / entry_price)
                        * (1.0 - one_way_cost)
                        * (1.0 - one_way_cost)
                        - 1.0
                    )
                    records.append(
                        {
                            "ticker": ticker,
                            "entry_date": entry_date,
                            "exit_date": date,
                            "return": net_return,
                        }
                    )
                entry_date = None
                entry_price = None

    return pd.DataFrame(records, columns=["ticker", "entry_date", "exit_date", "return"])


def trade_metrics(trades: pd.DataFrame) -> dict[str, float | int]:
    """Calculate win rate and profit factor from completed ETF trades."""
    if trades.empty:
        return {"win_rate": 0.0, "profit_factor": 0.0, "completed_trades": 0}
    returns = trades["return"]
    winners = returns[returns > 0.0]
    losers = returns[returns <= 0.0]
    gross_profit = float(winners.sum())
    gross_loss = abs(float(losers.sum()))
    return {
        "win_rate": float((returns > 0.0).mean()),
        "profit_factor": gross_profit / gross_loss if gross_loss > 0 else float("inf"),
        "completed_trades": int(len(trades)),
    }


def save_outputs(
    output_dir: Path,
    profile: str,
    results: pd.DataFrame,
    weights: pd.DataFrame,
    benchmark_returns: dict[str, pd.Series],
    evaluation_start: pd.Timestamp,
) -> None:
    """Save daily results, weights, and an equity chart."""
    output_dir.mkdir(parents=True, exist_ok=True)
    evaluated = results.loc[evaluation_start:].copy()
    evaluated["strategy_equity"] = (1.0 + evaluated["strategy_return"]).cumprod()
    for name, returns in benchmark_returns.items():
        safe_name = name.lower().replace(" ", "_")
        return_column = f"{safe_name}_return"
        equity_column = f"{safe_name}_equity"
        evaluated[return_column] = returns.reindex(evaluated.index).fillna(0.0)
        evaluated[equity_column] = (1.0 + evaluated[return_column]).cumprod()
    evaluated.to_csv(output_dir / f"{profile}_portfolio_backtest.csv", index_label="Date")
    weights.loc[evaluation_start:].to_csv(
        output_dir / f"{profile}_portfolio_weights.csv", index_label="Date"
    )

    plt.figure(figsize=(10, 5))
    plt.plot(evaluated.index, evaluated["strategy_equity"], label=f"{profile.title()} strategy")
    for name in benchmark_returns:
        safe_name = name.lower().replace(" ", "_")
        plt.plot(
            evaluated.index,
            evaluated[f"{safe_name}_equity"],
            "--",
            label=name,
            alpha=0.75,
        )
    plt.yscale("log")
    plt.title(f"{profile.title()} portfolio: point-in-time signal backtest")
    plt.ylabel("Growth of $1 (log scale)")
    plt.grid(True, alpha=0.25)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / f"{profile}_portfolio_equity.png", dpi=150)
    plt.close()
