import unittest

import numpy as np
import pandas as pd

from backtest_engine import (
    CANONICAL_EVALUATION_START,
    backtest_from_start,
    backtest_portfolio,
    completed_asset_trades,
    equal_weight_buy_hold_returns,
    open_to_open_returns,
    performance_metrics,
    trade_metrics,
)
from portfolio_model import (
    CASH_TICKER,
    blend_core_and_tactical_weights,
    capped_inverse_volatility,
)


class PortfolioMechanicsTests(unittest.TestCase):
    def test_canonical_ordinary_model_start_is_frozen(self):
        self.assertEqual(CANONICAL_EVALUATION_START, pd.Timestamp("2008-06-02"))

    def test_benchmark_starts_at_zero_on_stated_open(self):
        dates = pd.date_range("2025-01-01", periods=4, freq="B")
        prices = pd.Series([100.0, 110.0, 121.0, 133.1], index=dates)
        returns = open_to_open_returns(prices, dates[1])
        self.assertEqual(returns.index[0], dates[1])
        self.assertAlmostEqual(float(returns.iloc[0]), 0.0)
        self.assertAlmostEqual(float(returns.iloc[1]), 0.10)

    def test_strategy_restart_matches_shared_evaluation_window(self):
        dates = pd.date_range("2025-01-01", periods=4, freq="B")
        opens = pd.DataFrame(
            {"QQQ": [100.0, 110.0, 121.0, 133.1], CASH_TICKER: 100.0},
            index=dates,
        )
        weights = pd.DataFrame(
            {"QQQ": 1.0, CASH_TICKER: 0.0}, index=dates
        )
        result = backtest_from_start(opens, weights, dates[1], cost_bps=0.0)
        benchmark = open_to_open_returns(opens["QQQ"], dates[1])
        pd.testing.assert_series_equal(
            result["strategy_return"], benchmark, check_names=False
        )

    def test_capped_inverse_volatility_sums_to_one(self):
        volatility = pd.Series({"LOW": 0.10, "MID": 0.20, "HIGH": 0.30})
        weights = capped_inverse_volatility(volatility, cap=0.40)
        self.assertAlmostEqual(float(weights.sum()), 1.0)
        self.assertLessEqual(float(weights.max()), 0.40 + 1e-12)
        self.assertGreater(weights["LOW"], weights["HIGH"])

    def test_new_weight_only_earns_following_return(self):
        dates = pd.date_range("2025-01-01", periods=3, freq="B")
        opens = pd.DataFrame(
            {"RISK": [100.0, 110.0, 121.0], CASH_TICKER: [100.0, 100.0, 100.0]},
            index=dates,
        )
        weights = pd.DataFrame(
            {"RISK": [0.0, 1.0, 1.0], CASH_TICKER: [1.0, 0.0, 0.0]},
            index=dates,
        )
        result = backtest_portfolio(opens, weights, cost_bps=10.0)
        self.assertAlmostEqual(float(result.loc[dates[1], "gross_return"]), 0.0)
        self.assertAlmostEqual(float(result.loc[dates[2], "gross_return"]), 0.10)
        self.assertAlmostEqual(float(result.loc[dates[1], "cost"]), 0.001)

    def test_extra_execution_delay_postpones_new_position(self):
        dates = pd.date_range("2025-01-01", periods=4, freq="B")
        opens = pd.DataFrame(
            {"RISK": [100.0, 110.0, 121.0, 133.1], CASH_TICKER: 100.0},
            index=dates,
        )
        weights = pd.DataFrame(
            {"RISK": [0.0, 1.0, 1.0, 1.0], CASH_TICKER: [1.0, 0.0, 0.0, 0.0]},
            index=dates,
        )
        delayed = backtest_portfolio(opens, weights, cost_bps=0.0, execution_delay_days=1)
        self.assertAlmostEqual(float(delayed.loc[dates[2], "gross_return"]), 0.0)
        self.assertAlmostEqual(float(delayed.loc[dates[3], "gross_return"]), 0.10)

    def test_core_tactical_blend_is_fully_invested(self):
        dates = pd.date_range("2025-01-01", periods=2, freq="B")
        sleeve = pd.DataFrame(
            {"SMH": [1.0, 0.0], CASH_TICKER: [0.0, 1.0]},
            index=dates,
        )
        blended = blend_core_and_tactical_weights(sleeve, "QQQ", core_weight=0.75)
        self.assertTrue(np.allclose(blended.sum(axis=1), 1.0))
        self.assertTrue(np.allclose(blended["QQQ"], 0.75))
        self.assertAlmostEqual(float(blended.loc[dates[0], "SMH"]), 0.25)
        self.assertAlmostEqual(float(blended.loc[dates[1], CASH_TICKER]), 0.25)

    def test_equal_weight_benchmark_allows_weights_to_drift(self):
        dates = pd.date_range("2025-01-01", periods=2, freq="B")
        opens = pd.DataFrame({"A": [100.0, 200.0], "B": [100.0, 100.0]}, index=dates)
        returns = equal_weight_buy_hold_returns(opens, ["A", "B"], dates[0])
        self.assertAlmostEqual(float(returns.iloc[1]), 0.50)

    def test_performance_metrics_are_finite(self):
        dates = pd.date_range("2024-01-01", periods=300, freq="B")
        metrics = performance_metrics(pd.Series(np.full(len(dates), 0.0002), index=dates))
        self.assertGreater(metrics["total_return"], 0.0)
        self.assertGreater(metrics["cagr"], 0.0)
        self.assertTrue(np.isfinite(metrics["cagr"]))

    def test_completed_trade_statistics_use_round_trips(self):
        dates = pd.date_range("2025-01-01", periods=5, freq="B")
        opens = pd.DataFrame(
            {"RISK": [100.0, 100.0, 105.0, 110.0, 108.0], CASH_TICKER: 100.0},
            index=dates,
        )
        weights = pd.DataFrame(
            {"RISK": [0.0, 1.0, 0.5, 0.0, 0.0], CASH_TICKER: [1.0, 0.0, 0.5, 1.0, 1.0]},
            index=dates,
        )
        trades = completed_asset_trades(opens, weights, cost_bps=0.0)
        stats = trade_metrics(trades)
        self.assertEqual(stats["completed_trades"], 1)
        self.assertAlmostEqual(float(trades.iloc[0]["return"]), 0.10)
        self.assertAlmostEqual(stats["win_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
    open_to_open_returns,
