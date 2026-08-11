import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from backtest_engine import CANONICAL_EVALUATION_START


ROOT = Path(__file__).resolve().parents[1]


class StandardizedReportTests(unittest.TestCase):
    def test_fixed_controls_reconcile_across_reports(self):
        fixed = pd.read_csv(
            ROOT / "data" / "tech_portfolio_backtest.csv",
            index_col="Date",
            parse_dates=True,
        )
        adaptive = pd.read_csv(
            ROOT / "research" / "adaptive_allocation" / "daily_returns.csv",
            index_col="Date",
            parse_dates=True,
        )
        self.assertTrue(fixed.index.equals(adaptive.index))
        self.assertEqual(fixed.index[0], CANONICAL_EVALUATION_START)
        self.assertEqual(float(fixed.iloc[0]["qqq_buy_hold_return"]), 0.0)
        self.assertEqual(float(fixed.iloc[0]["strategy_return"]), 0.0)
        self.assertTrue(
            np.allclose(
                fixed["qqq_buy_hold_return"],
                adaptive["qqq_buy_hold"],
                atol=1e-14,
                rtol=0.0,
            )
        )
        self.assertTrue(
            np.allclose(
                fixed["strategy_return"],
                adaptive["incumbent_75_25"],
                atol=1e-14,
                rtol=0.0,
            )
        )


if __name__ == "__main__":
    unittest.main()
