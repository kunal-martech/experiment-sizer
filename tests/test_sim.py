import random
import unittest

from experiment_sizer import sim
from experiment_sizer.core import InputError, size_mean, size_rate


class TestBinom(unittest.TestCase):
    def test_edges(self):
        rng = random.Random(1)
        self.assertEqual(sim.binom(rng, 0, 0.5), 0)
        self.assertEqual(sim.binom(rng, 10, 0), 0)
        self.assertEqual(sim.binom(rng, 10, 1), 10)

    def test_normal_branch_in_range_and_mean(self):
        rng = random.Random(2)
        xs = [sim.binom(rng, 1000, 0.3) for _ in range(300)]
        self.assertTrue(all(0 <= x <= 1000 for x in xs))
        self.assertAlmostEqual(sum(xs) / 300.0, 300, delta=5)

    def test_exact_branch_small(self):
        rng = random.Random(3)
        xs = [sim.binom(rng, 20, 0.5) for _ in range(300)]
        self.assertTrue(all(0 <= x <= 20 for x in xs))
        self.assertAlmostEqual(sum(xs) / 300.0, 10, delta=1)

    def test_rare_uses_exact(self):
        rng = random.Random(4)
        xs = [sim.binom(rng, 100, 0.01) for _ in range(300)]
        self.assertTrue(all(0 <= x <= 100 for x in xs))
        self.assertAlmostEqual(sum(xs) / 300.0, 1.0, delta=0.4)

    def test_clipping(self):
        rng = random.Random(5)
        for _ in range(200):
            self.assertLessEqual(sim.binom(rng, 40, 0.99), 40)

    def test_deterministic(self):
        a = [sim.binom(random.Random(9), 500, 0.2) for _ in range(3)]
        self.assertEqual(a[0], a[1])


class TestWilson(unittest.TestCase):
    def test_contains_estimate(self):
        lo, hi = sim.wilson(80, 100)
        self.assertLess(lo, 0.8)
        self.assertGreater(hi, 0.8)

    def test_bounds(self):
        lo, hi = sim.wilson(0, 50)
        self.assertEqual(lo, 0.0)
        self.assertLess(hi, 0.1)
        self.assertEqual(sim.wilson(0, 0), (0.0, 1.0))


class TestPower(unittest.TestCase):
    def test_rate_power_near_target(self):
        r = sim.check_power(size_rate(0.10, mde_rel=0.2), sims=300, seed=11)
        self.assertGreater(r["rate"], 0.70)
        self.assertLess(r["rate"], 0.90)
        self.assertEqual(r["target_power"], 0.8)

    def test_mean_power_near_target(self):
        r = sim.check_power(size_mean(50, 10, mde_abs=2), sims=300, seed=12)
        self.assertGreater(r["rate"], 0.70)
        self.assertLess(r["rate"], 0.90)

    def test_range_contains_rate(self):
        r = sim.check_power(size_rate(0.1, mde_rel=0.2), sims=200, seed=3)
        self.assertLessEqual(r["low"], r["rate"])
        self.assertGreaterEqual(r["high"], r["rate"])

    def test_small_sample_exact_branch_runs(self):
        r = sim.power_rate(40, 40, 0.5, 0.9, 0.05, sims=100, seed=1)
        self.assertGreater(r["rate"], 0.5)

    def test_underpowered_is_lower(self):
        s = size_rate(0.1, mde_rel=0.2)
        low = sim.power_rate(s["n_control"] // 4, s["n_control"] // 4, 0.1, 0.12, 0.05, 300, 5)
        self.assertLess(low["rate"], 0.5)

    def test_no_effect_gives_alpha(self):
        r = sim.power_rate(2000, 2000, 0.1, 0.1, 0.05, sims=300, seed=8)
        self.assertLess(r["rate"], 0.12)

    def test_seeded_repeatable(self):
        s = size_rate(0.1, mde_rel=0.2)
        self.assertEqual(sim.check_power(s, 100, 4)["rate"], sim.check_power(s, 100, 4)["rate"])

    def test_bad_sims(self):
        with self.assertRaises(InputError):
            sim.check_power(size_rate(0.1, mde_rel=0.2), sims=0)


class TestPeeking(unittest.TestCase):
    def test_peeking_inflates_and_fixes(self):
        r = sim.peeking(0.10, 2000, 14, 0.05, sims=300, seed=21)
        self.assertLess(r["fixed_horizon"]["rate"], 0.11)
        self.assertGreater(r["daily_peeking"]["rate"], 0.12)
        self.assertGreater(r["daily_peeking"]["rate"], 2 * r["fixed_horizon"]["rate"])
        self.assertLess(r["bonferroni_looks"]["rate"], 0.08)

    def test_single_day_equals(self):
        r = sim.peeking(0.1, 2000, 1, 0.05, sims=100, seed=2)
        self.assertEqual(r["fixed_horizon"]["rate"], r["daily_peeking"]["rate"])

    def test_peek_at_least_fixed(self):
        r = sim.peeking(0.1, 1000, 7, 0.05, sims=100, seed=3)
        self.assertGreaterEqual(r["daily_peeking"]["rate"], r["fixed_horizon"]["rate"])

    def test_validation(self):
        for args in [(1.2, 1000, 7), (0.1, 1, 7), (0.1, 1000, 0)]:
            with self.assertRaises(InputError):
                sim.peeking(*args, sims=10)
        with self.assertRaises(InputError):
            sim.peeking(0.1, 1000, 7, alpha=2, sims=10)
        with self.assertRaises(InputError):
            sim.peeking(0.1, 1000, 7, sims=0)

    def test_seeded(self):
        a = sim.peeking(0.1, 1000, 5, sims=50, seed=1)
        b = sim.peeking(0.1, 1000, 5, sims=50, seed=1)
        self.assertEqual(a["daily_peeking"], b["daily_peeking"])


if __name__ == "__main__":
    unittest.main()
