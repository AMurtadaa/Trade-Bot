import unittest

from sleeve_40_experiment import promotion_gate


class PromotionGateTests(unittest.TestCase):
    def test_requires_every_predeclared_condition(self):
        challenger = {
            "full": {"cagr": 0.20, "sharpe": 1.0, "max_drawdown": -0.40},
            "2020_2024": {"cagr": 0.22},
            "2025_present": {"cagr": 0.25},
        }
        incumbent = {"full": {"cagr": 0.19}}
        benchmark = {
            "full": {"cagr": 0.18, "sharpe": 0.9, "max_drawdown": -0.45},
            "2020_2024": {"cagr": 0.20},
            "2025_present": {"cagr": 0.20},
        }
        gate = promotion_gate(
            challenger, incumbent, benchmark, {"annual_mean_diff_p025": 0.001}
        )
        self.assertTrue(gate["promote"])

        challenger["full"]["max_drawdown"] = -0.46
        gate = promotion_gate(
            challenger, incumbent, benchmark, {"annual_mean_diff_p025": 0.001}
        )
        self.assertFalse(gate["full_drawdown_no_worse_than_qqq"])
        self.assertFalse(gate["promote"])


if __name__ == "__main__":
    unittest.main()
