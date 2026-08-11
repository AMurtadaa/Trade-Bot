import unittest

import numpy as np
import pandas as pd

from cross_sector_experiment import (
    BASE_ASSETS,
    SECTOR_ASSETS,
    apply_atr_stop,
    build_cross_sector_weights,
    promotion_checks,
)


class CrossSectorExperimentTests(unittest.TestCase):
    def test_cross_sector_weights_respect_budget_and_caps(self):
        dates = pd.bdate_range("2020-01-02", periods=420)
        closes = pd.DataFrame(index=dates)
        closes["QQQ"] = 100.0 * np.exp(np.arange(len(dates)) * 0.0005)
        closes["BIL"] = 100.0 * np.exp(np.arange(len(dates)) * 0.00002)
        for number, ticker in enumerate(SECTOR_ASSETS, start=1):
            closes[ticker] = 100.0 * np.exp(
                np.arange(len(dates)) * (0.0003 + number * 0.00005)
            )
        weights, start = build_cross_sector_weights(closes[BASE_ASSETS])
        evaluated = weights.loc[start:]
        self.assertTrue(np.allclose(evaluated.sum(axis=1), 1.0))
        self.assertLessEqual(float(evaluated[SECTOR_ASSETS].max().max()), 0.25 + 1e-12)
        self.assertLessEqual(
            float(evaluated[SECTOR_ASSETS].sum(axis=1).max()), 0.40 + 1e-12
        )

    def test_atr_stop_moves_tactical_weight_to_cash_when_qqq_average_unavailable(self):
        dates = pd.bdate_range("2024-01-02", periods=25)
        weights = pd.DataFrame(0.0, index=dates, columns=BASE_ASSETS)
        weights["QQQ"] = 0.60
        weights["SMH"] = 0.40
        closes = pd.DataFrame(100.0, index=dates, columns=["QQQ", *SECTOR_ASSETS])
        closes.loc[dates[16]:, "SMH"] = 90.0
        highs = closes[SECTOR_ASSETS] + 1.0
        lows = closes[SECTOR_ASSETS] - 1.0
        stopped = apply_atr_stop(weights, highs, lows, closes, atr_days=14, atr_multiple=3.0)
        self.assertAlmostEqual(float(stopped.loc[dates[17], "SMH"]), 0.0)
        self.assertAlmostEqual(float(stopped.loc[dates[17], "BIL"]), 0.40)
        self.assertTrue(np.allclose(stopped.sum(axis=1), 1.0))

    def test_promotion_gate_requires_adaptive_dominance(self):
        candidate = {
            "full": {"cagr": 0.22, "sharpe": 1.05, "max_drawdown": -0.25},
            "2020_2024": {"cagr": 0.24},
            "2025_present": {"cagr": 0.30},
        }
        fixed = {"full": {"cagr": 0.17, "sharpe": 0.85}}
        adaptive = {"full": {"cagr": 0.18, "sharpe": 0.90, "max_drawdown": -0.30}}
        benchmark = {
            "full": {"cagr": 0.17, "sharpe": 0.82},
            "2020_2024": {"cagr": 0.20},
            "2025_present": {"cagr": 0.25},
        }
        checks = promotion_checks(
            candidate,
            fixed,
            adaptive,
            benchmark,
            {"annual_mean_diff_p025": 0.001},
        )
        self.assertTrue(checks["promote"])
        candidate["full"]["sharpe"] = 0.89
        checks = promotion_checks(
            candidate,
            fixed,
            adaptive,
            benchmark,
            {"annual_mean_diff_p025": 0.001},
        )
        self.assertFalse(checks["full_sharpe_above_adaptive"])
        self.assertFalse(checks["promote"])


if __name__ == "__main__":
    unittest.main()
