import unittest

import numpy as np
import pandas as pd

from backtest_engine import backtest_portfolio
from nexustrade_models import (
    constant_weights,
    moving_average_regime_weights,
    scheduled_rebalances,
    trend_filtered_rsi_weights,
)
from portfolio_model import CASH_TICKER


class NexusTradeModelTests(unittest.TestCase):
    def test_annual_schedule_uses_first_available_session(self):
        dates = pd.to_datetime(["2024-01-02", "2024-12-31", "2025-01-02", "2025-01-03"])
        mask = scheduled_rebalances(dates, "annual")
        self.assertEqual(mask[mask].index.tolist(), [dates[0], dates[2]])

    def test_constant_weights_include_cash_and_sum_to_one(self):
        dates = pd.date_range("2025-01-01", periods=2, freq="B")
        weights = constant_weights(dates, {"UPRO": 0.50, "GLD": 0.50})
        self.assertTrue(np.allclose(weights.sum(axis=1), 1.0))
        self.assertTrue(np.allclose(weights[CASH_TICKER], 0.0))

    def test_explicit_schedule_rebalances_unchanged_targets(self):
        dates = pd.date_range("2025-01-01", periods=3, freq="B")
        opens = pd.DataFrame(
            {"A": [100.0, 200.0, 200.0], "B": [100.0, 100.0, 100.0], CASH_TICKER: 100.0},
            index=dates,
        )
        weights = constant_weights(dates, {"A": 0.50, "B": 0.50})
        mask = pd.Series([False, False, True], index=dates)
        result = backtest_portfolio(opens, weights, 0.0, rebalance_mask=mask)
        self.assertGreater(float(result.loc[dates[2], "turnover"]), 0.0)

    def test_moving_average_signal_is_delayed_to_next_open(self):
        dates = pd.date_range("2024-01-01", periods=8, freq="B")
        prices = pd.DataFrame({"RISK": [1, 1, 1, 1, 1, 2, 3, 4]}, index=dates)
        weights = moving_average_regime_weights(prices, "RISK", short_days=2, long_days=4)
        first_signal = prices["RISK"].rolling(2).mean().gt(prices["RISK"].rolling(4).mean())
        expected = first_signal.shift(1).fillna(False).astype(float)
        self.assertTrue(np.allclose(weights["RISK"], expected))

    def test_trend_filtered_rsi_is_fully_invested(self):
        dates = pd.date_range("2020-01-01", periods=300, freq="B")
        prices = pd.DataFrame({"QQQ": 100.0 * np.cumprod(np.full(len(dates), 1.001))}, index=dates)
        weights = trend_filtered_rsi_weights(prices, "QQQ")
        self.assertTrue(np.allclose(weights.sum(axis=1), 1.0))


if __name__ == "__main__":
    unittest.main()

