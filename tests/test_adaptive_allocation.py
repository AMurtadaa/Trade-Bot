import unittest

import numpy as np
import pandas as pd

from adaptive_allocation_experiment import apply_tactical_trailing_stop, promotion_checks


class AdaptiveAllocationTests(unittest.TestCase):
    def test_tactical_stop_moves_only_sleeve_to_cash(self):
        dates = pd.bdate_range("2024-01-02", periods=25)
        weights = pd.DataFrame(
            {"QQQ": 0.60, "SMH": 0.40, "IGV": 0.0, "BIL": 0.0}, index=dates
        )
        closes = pd.DataFrame(
            {
                "QQQ": np.full(len(dates), 100.0),
                "SMH": [100.0] * 10 + [89.0] * 15,
                "IGV": np.full(len(dates), 100.0),
                "BIL": np.full(len(dates), 100.0),
            },
            index=dates,
        )
        stopped = apply_tactical_trailing_stop(weights, closes, 0.10)
        self.assertAlmostEqual(float(stopped.iloc[11]["QQQ"]), 0.60)
        self.assertAlmostEqual(float(stopped.iloc[11]["SMH"]), 0.0)
        self.assertAlmostEqual(float(stopped.iloc[11]["BIL"]), 0.40)
        self.assertTrue(np.allclose(stopped.sum(axis=1), 1.0))

    def test_promotion_requires_all_checks(self):
        candidate = {
            "full": {"cagr": 0.21, "sharpe": 1.01, "max_drawdown": -0.40},
            "2020_2024": {"cagr": 0.23},
            "2025_present": {"cagr": 0.25},
        }
        incumbent = {"full": {"cagr": 0.19, "sharpe": 0.95}}
        benchmark = {
            "full": {"cagr": 0.20, "sharpe": 0.90, "max_drawdown": -0.48},
            "2020_2024": {"cagr": 0.20},
            "2025_present": {"cagr": 0.20},
        }
        passed = promotion_checks(
            candidate, incumbent, benchmark, {"annual_mean_diff_p025": 0.001}
        )
        self.assertTrue(passed["promote"])
        failed = promotion_checks(
            candidate, incumbent, benchmark, {"annual_mean_diff_p025": -0.001}
        )
        self.assertFalse(failed["promote"])


if __name__ == "__main__":
    unittest.main()
