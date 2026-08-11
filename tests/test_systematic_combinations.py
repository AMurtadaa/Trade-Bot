import unittest

from systematic_combination_research import COMPONENT_NAMES, generate_allocations


class SystematicCombinationTests(unittest.TestCase):
    def test_every_allocation_obeys_frozen_constraints(self):
        allocations = generate_allocations()
        self.assertGreater(len(allocations), 1)
        self.assertEqual(len({tuple(sorted(item.items())) for item in allocations}), len(allocations))
        for allocation in allocations:
            self.assertAlmostEqual(sum(allocation.values()), 1.0)
            self.assertLessEqual(len(allocation), 3)
            self.assertLessEqual(allocation.get("upro_gld", 0.0), 0.25)
            self.assertTrue(set(allocation).issubset(COMPONENT_NAMES))
            self.assertTrue(all(weight in {0.25, 0.50, 0.75, 1.0} for weight in allocation.values()))


if __name__ == "__main__":
    unittest.main()

