import math
import unittest

from experiment_sizer.core import (InputError, adjusted_alpha, mde, n_control_mean, n_control_rate,
                                   shares, size_mean, size_rate)


def hand_rate(p1, p2, za=1.959964, zb=0.841621):
    """Independent hand calculation (z values typed in, not computed by the package)."""
    d = p2 - p1
    pb = (p1 + p2) / 2.0
    return ((za * math.sqrt(2 * pb * (1 - pb)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2) / d ** 2


class TestRateFormula(unittest.TestCase):
    # Hand check: p1=.10, p2=.12, pbar=.11.
    # 1.959964*sqrt(2*.11*.89)=0.867272; 0.841621*sqrt(.09+.1056)=0.372226;
    # (0.867272+0.372226)^2/0.02^2 = 3840.85 -> 3841
    def test_ten_percent_plus_twenty(self):
        self.assertEqual(size_rate(0.10, mde_rel=0.20)["n_control"], 3841)

    def test_five_to_six_percent(self):
        self.assertEqual(size_rate(0.05, mde_abs=0.01)["n_control"], 8158)

    def test_fifty_to_fifty_five(self):
        self.assertEqual(size_rate(0.50, mde_abs=0.05)["n_control"], 1565)

    def test_twenty_to_twenty_five(self):
        self.assertEqual(size_rate(0.20, mde_abs=0.05)["n_control"], 1094)

    def test_matches_hand_calc_many(self):
        for p1, d in [(0.03, 0.005), (0.15, 0.03), (0.3, 0.04), (0.07, 0.007)]:
            got = size_rate(p1, mde_abs=d)["n_control"]
            self.assertAlmostEqual(got, hand_rate(p1, p1 + d), delta=1.5)

    def test_relative_and_absolute_agree(self):
        a = size_rate(0.10, mde_rel=0.2)["n_control"]
        b = size_rate(0.10, mde_abs=0.02)["n_control"]
        self.assertEqual(a, b)

    def test_total_is_two_arms(self):
        r = size_rate(0.1, mde_rel=0.2)
        self.assertEqual(r["n_total"], 2 * r["n_control"])

    def test_smaller_mde_needs_more(self):
        self.assertGreater(size_rate(0.1, mde_rel=0.1)["n_control"], size_rate(0.1, mde_rel=0.2)["n_control"])

    def test_higher_power_needs_more(self):
        self.assertGreater(size_rate(0.1, mde_rel=0.2, power=0.9)["n_control"],
                           size_rate(0.1, mde_rel=0.2, power=0.8)["n_control"])

    def test_lower_alpha_needs_more(self):
        self.assertGreater(size_rate(0.1, mde_rel=0.2, alpha=0.01)["n_control"],
                           size_rate(0.1, mde_rel=0.2, alpha=0.05)["n_control"])

    def test_defaults(self):
        r = size_rate(0.1, mde_rel=0.2)
        self.assertEqual((r["alpha"], r["power"], r["variants"]), (0.05, 0.8, 2))


class TestVariantsAndSplit(unittest.TestCase):
    def test_bonferroni_alpha(self):
        self.assertAlmostEqual(adjusted_alpha(0.05, 4), 0.05 / 3)

    def test_three_variants_bigger_and_flagged(self):
        r2 = size_rate(0.1, mde_rel=0.2)
        r3 = size_rate(0.1, mde_rel=0.2, variants=3)
        self.assertGreater(r3["n_control"], r2["n_control"])
        self.assertAlmostEqual(r3["alpha_adjusted"], 0.025)
        self.assertEqual(r3["n_total"], 3 * r3["n_control"])
        self.assertIn("Bonferroni", r3["explanation"])

    def test_three_variants_equals_alpha_half(self):
        self.assertEqual(size_rate(0.1, mde_rel=0.2, variants=3)["n_control"],
                         size_rate(0.1, mde_rel=0.2, alpha=0.025)["n_control"])

    def test_default_split_is_equal(self):
        self.assertAlmostEqual(shares(3, None)[0], shares(3, None)[1])

    def test_unequal_split_costs_more_total(self):
        eq = size_rate(0.1, mde_rel=0.2)
        un = size_rate(0.1, mde_rel=0.2, control_share=0.2)
        self.assertGreater(un["n_total"], eq["n_total"])
        self.assertGreater(un["n_per_treatment"], un["n_control"])

    def test_split_ratio_respected(self):
        un = size_rate(0.1, mde_rel=0.2, control_share=0.25)
        self.assertAlmostEqual(un["n_per_treatment"] / un["n_control"], 3.0, places=2)

    def test_k_symmetry(self):
        a = n_control_rate(0.1, 0.12, 0.05, 0.8, 1.0)
        self.assertEqual(a, 3841)


class TestMeans(unittest.TestCase):
    # Hand check: sd=10, delta=2 -> 2*(1.959964+0.841621)^2*100/4 = 392.44 -> 393
    def test_means_hand(self):
        self.assertEqual(size_mean(50, 10, mde_abs=2)["n_control"], 393)

    def test_means_relative(self):
        self.assertEqual(size_mean(20, 10, mde_rel=0.1)["n_control"], 393)

    def test_bigger_sd_bigger_n(self):
        self.assertGreater(size_mean(50, 20, mde_abs=2)["n_control"], size_mean(50, 10, mde_abs=2)["n_control"])

    def test_means_bonferroni(self):
        self.assertGreater(size_mean(50, 10, mde_abs=2, variants=3)["n_control"], 393)

    def test_means_helper(self):
        self.assertEqual(n_control_mean(10, 2, 0.05, 0.8), 393)

    def test_relative_needs_positive_baseline(self):
        with self.assertRaises(InputError):
            size_mean(0, 10, mde_rel=0.1)

    def test_zero_baseline_absolute_ok(self):
        r = size_mean(0, 10, mde_abs=2)
        self.assertIsNone(r["mde_rel"])
        self.assertIn("change from", r["explanation"])


class TestDays(unittest.TestCase):
    def test_days_ceil_no_rounding(self):
        r = size_rate(0.1, mde_rel=0.2, daily_traffic=1000, round_weeks=False)
        self.assertEqual(r["days"], 8)  # 7682/1000 -> 8

    def test_days_round_to_week(self):
        r = size_rate(0.1, mde_rel=0.2, daily_traffic=1000)
        self.assertEqual((r["days_raw"], r["days"]), (8, 14))

    def test_exact_week_not_bumped(self):
        r = size_rate(0.1, mde_rel=0.2, daily_traffic=7682 / 7.0)
        self.assertEqual(r["days"], 7)

    def test_no_traffic_no_days(self):
        self.assertIsNone(size_rate(0.1, mde_rel=0.2)["days"])

    def test_rounding_warning_text(self):
        r = size_rate(0.1, mde_rel=0.2, daily_traffic=1000)
        self.assertTrue(any("Rounded from 8 to 14" in w for w in r["warnings"]))


class TestWarnings(unittest.TestCase):
    def test_long_test(self):
        r = size_rate(0.1, mde_rel=0.05, daily_traffic=500)
        self.assertTrue(any("8 weeks" in w for w in r["warnings"]))

    def test_short_test_no_long_warning(self):
        r = size_rate(0.1, mde_rel=0.2, daily_traffic=5000)
        self.assertFalse(any("8 weeks" in w for w in r["warnings"]))

    def test_huge_mde(self):
        r = size_rate(0.05, mde_rel=0.6)
        self.assertTrue(any("huge changes" in w for w in r["warnings"]))

    def test_mde_exactly_50_not_flagged(self):
        r = size_rate(0.05, mde_rel=0.5)
        self.assertFalse(any("huge changes" in w for w in r["warnings"]))

    def test_rare_baseline(self):
        r = size_rate(0.004, mde_rel=0.25)
        self.assertTrue(any("rare events" in w for w in r["warnings"]))

    def test_baseline_five_percent_not_rare(self):
        self.assertFalse(any("rare" in w for w in size_rate(0.05, mde_rel=0.2)["warnings"]))


class TestMde(unittest.TestCase):
    def test_roundtrip_rate(self):
        m = mde("rate", 0.05, 1000, 28)
        s = size_rate(0.05, mde_abs=m["mde_abs"], daily_traffic=1000, round_weeks=False)
        self.assertLessEqual(s["days"], 28)
        self.assertGreaterEqual(s["days"], 27)

    def test_roundtrip_mean(self):
        m = mde("mean", 4.2, 2500, 28, sd=18)
        s = size_mean(4.2, 18, mde_abs=m["mde_abs"], daily_traffic=2500, round_weeks=False)
        self.assertLessEqual(s["days"], 28)

    def test_more_days_smaller_mde(self):
        self.assertLess(mde("rate", 0.05, 1000, 56)["mde_rel"], mde("rate", 0.05, 1000, 14)["mde_rel"])

    def test_more_traffic_smaller_mde(self):
        self.assertLess(mde("rate", 0.05, 4000, 14)["mde_rel"], mde("rate", 0.05, 1000, 14)["mde_rel"])

    def test_weeks_floor(self):
        m = mde("rate", 0.05, 1000, 20)
        self.assertEqual(m["days_used"], 14)
        self.assertTrue(any("whole weeks" in w for w in m["warnings"]))

    def test_no_rounding(self):
        self.assertEqual(mde("rate", 0.05, 1000, 20, round_weeks=False)["days_used"], 20)

    def test_tiny_traffic_error(self):
        with self.assertRaises(InputError):
            mde("rate", 0.5, 2, 1)

    def test_mde_warns_huge(self):
        self.assertTrue(any("huge" in w for w in mde("rate", 0.05, 100, 7)["warnings"]))


class TestValidation(unittest.TestCase):
    def check(self, fn, text):
        with self.assertRaises(InputError) as cm:
            fn()
        self.assertIn(text, str(cm.exception))

    def test_rate_out_of_range(self):
        self.check(lambda: size_rate(1.5, mde_rel=0.1), "between 0 and 1")
        self.check(lambda: size_rate(0, mde_rel=0.1), "between 0 and 1")

    def test_negative_traffic(self):
        self.check(lambda: size_rate(0.1, mde_rel=0.1, daily_traffic=-5), "more than zero")

    def test_need_exactly_one_mde(self):
        self.check(lambda: size_rate(0.1), "exactly one")
        self.check(lambda: size_rate(0.1, mde_rel=0.1, mde_abs=0.01), "exactly one")

    def test_zero_mde(self):
        self.check(lambda: size_rate(0.1, mde_rel=0), "bigger than zero")

    def test_target_over_one(self):
        self.check(lambda: size_rate(0.9, mde_abs=0.2), "100%")

    def test_bad_alpha_power(self):
        self.check(lambda: size_rate(0.1, mde_rel=0.1, alpha=0), "alpha")
        self.check(lambda: size_rate(0.1, mde_rel=0.1, power=1.2), "power")

    def test_bad_variants(self):
        self.check(lambda: size_rate(0.1, mde_rel=0.1, variants=1), "variants")

    def test_bad_share(self):
        self.check(lambda: size_rate(0.1, mde_rel=0.1, control_share=1.0), "control share")

    def test_negative_sd(self):
        self.check(lambda: size_mean(5, -1, mde_abs=1), "Standard deviation")

    def test_text_input(self):
        self.check(lambda: size_rate("abc", mde_rel=0.1), "number")

    def test_mde_bad_days(self):
        self.check(lambda: mde("rate", 0.1, 100, 0), "Max days")


if __name__ == "__main__":
    unittest.main()
