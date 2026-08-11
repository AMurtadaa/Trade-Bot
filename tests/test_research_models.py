import unittest

import numpy as np
import pandas as pd

from portfolio_model import CASH_TICKER
from research_models import (
    RotationConfig,
    apply_volatility_target,
    build_rotation_weights,
    combine_weight_sets,
    permanent_asset_weights,
)
from research_strategies import paired_block_bootstrap, rolling_advantage_summary


class ResearchModelTests(unittest.TestCase):
    def _prices(self) -> pd.DataFrame:
        dates = pd.date_range("2020-01-01", periods=420, freq="B")
        return pd.DataFrame(
            {
                "UP": 100.0 * np.power(1.001, np.arange(len(dates))),
                "DOWN": 100.0 * np.power(0.999, np.arange(len(dates))),
                CASH_TICKER: 100.0 * np.power(1.00005, np.arange(len(dates))),
            },
            index=dates,
        )

    def test_rotation_uses_prior_close_and_is_fully_invested(self):
        prices = self._prices()
        weights, evaluation_start = build_rotation_weights(
            prices,
            ["UP", "DOWN"],
            RotationConfig(top_n=1, sizing="equal"),
        )
        self.assertTrue(np.allclose(weights.sum(axis=1), 1.0))
        self.assertGreater(weights.loc[evaluation_start:, "UP"].max(), 0.99)
        self.assertAlmostEqual(float(weights.loc[evaluation_start:, "DOWN"].max()), 0.0)

    def test_ensemble_aligns_columns_and_sums_to_one(self):
        dates = pd.date_range("2025-01-01", periods=2, freq="B")
        left = pd.DataFrame({"A": [1.0, 0.5], CASH_TICKER: [0.0, 0.5]}, index=dates)
        right = pd.DataFrame({"B": [1.0, 1.0], CASH_TICKER: [0.0, 0.0]}, index=dates)
        result = combine_weight_sets([left, right], [0.25, 0.75])
        self.assertTrue(np.allclose(result.sum(axis=1), 1.0))
        self.assertAlmostEqual(float(result.iloc[0]["A"]), 0.25)
        self.assertAlmostEqual(float(result.iloc[0]["B"]), 0.75)

    def test_permanent_asset_weights_are_fully_invested(self):
        dates = pd.date_range("2025-01-01", periods=3, freq="B")
        weights = permanent_asset_weights(dates, "QQQ")
        self.assertTrue(np.allclose(weights.sum(axis=1), 1.0))
        self.assertTrue(np.allclose(weights["QQQ"], 1.0))
        self.assertTrue(np.allclose(weights[CASH_TICKER], 0.0))

    def test_volatility_target_never_adds_leverage(self):
        dates = pd.date_range("2022-01-03", periods=180, freq="B")
        alternating = np.where(np.arange(len(dates)) % 2 == 0, 1.10, 0.90)
        prices = pd.DataFrame(
            {
                "RISK": 100.0 * np.cumprod(alternating),
                CASH_TICKER: 100.0,
            },
            index=dates,
        )
        weights = pd.DataFrame({"RISK": 1.0, CASH_TICKER: 0.0}, index=dates)
        weights.loc[dates[:65], "RISK"] = 0.0
        weights.loc[dates[:65], CASH_TICKER] = 1.0
        adjusted = apply_volatility_target(weights, prices, target_volatility=0.10)
        self.assertTrue(np.allclose(adjusted.sum(axis=1), 1.0))
        self.assertTrue((adjusted["RISK"] <= weights["RISK"] + 1e-12).all())
        self.assertLess(float(adjusted.loc[dates[65], "RISK"]), 1.0)

    def test_paired_bootstrap_detects_identical_returns(self):
        dates = pd.date_range("2020-01-01", periods=300, freq="B")
        returns = pd.Series(np.linspace(-0.01, 0.01, len(dates)), index=dates)
        result = paired_block_bootstrap(returns, returns, simulations=50)
        self.assertAlmostEqual(result["annual_mean_diff_median"], 0.0)
        self.assertAlmostEqual(result["sharpe_diff_median"], 0.0)

    def test_rolling_summary_reports_consistent_winner(self):
        dates = pd.date_range("2020-01-01", periods=320, freq="B")
        challenger = pd.Series(0.001, index=dates)
        incumbent = pd.Series(0.0005, index=dates)
        result = rolling_advantage_summary(challenger, incumbent, window_days=252)
        self.assertAlmostEqual(result["win_rate"], 1.0)
        self.assertGreater(result["median_cagr_difference"], 0.0)


if __name__ == "__main__":
    unittest.main()
