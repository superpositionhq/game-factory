"""A value at its threshold holds >= and <= within 1e-9 (the Lab's game grader 1.50.5): a share of 41/44 failed a
calibrated midpoint, 38/44 + 0.5 * (1 - 38/44), that a float's last bit put above it."""

import unittest

from task_check import probes, verdict

START, FIX = 38 / 44, 1.0
MIDPOINT = START + 0.5 * (FIX - START)


class AtTheLimit(unittest.TestCase):
    def test_a_value_at_a_calibrated_midpoint_passes(self):
        self.assertGreater(MIDPOINT, 41 / 44)  # the float's last bit
        self.assertTrue(verdict.passes(41 / 44, ">=", MIDPOINT))
        self.assertTrue(verdict.passes(41 / 44, "<=", MIDPOINT))

    def test_a_value_clearly_past_its_limit_still_fails(self):
        self.assertFalse(verdict.passes(40 / 44, ">=", MIDPOINT))
        self.assertFalse(verdict.passes(43 / 44, "<=", MIDPOINT))
        self.assertFalse(verdict.passes(MIDPOINT * (1 - 1e-6), ">=", MIDPOINT))

    def test_strict_comparisons_are_unchanged(self):
        self.assertFalse(verdict.passes(41 / 44, ">", 41 / 44))
        self.assertFalse(verdict.passes(41 / 44, "<", 41 / 44))

    def test_a_literal_limit_too(self):
        self.assertTrue(probes.holds(0.1 + 0.2, "<=", 0.3) and probes.holds(0.3, ">=", 0.1 + 0.2))
        self.assertFalse(probes.holds(0.31, "<=", 0.3) or probes.holds(0.29, ">=", 0.3))


if __name__ == "__main__":
    unittest.main()
