import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout

from experiment_sizer import cli, report
from experiment_sizer.core import InputError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANS = os.path.join(ROOT, "samples", "plans.csv")


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TestCli(unittest.TestCase):
    def test_size_table(self):
        code, out, _ = call("size", "--baseline", "0.1", "--mde-rel", "0.2", "--daily-traffic", "1000")
        self.assertEqual(code, 0)
        self.assertIn("| Item | Value |", out)
        self.assertIn("3,841", out)
        self.assertIn("WARNING", out)

    def test_size_json_schema(self):
        code, out, _ = call("size", "--baseline", "0.1", "--mde-rel", "0.2", "--daily-traffic", "1000", "--json")
        d = json.loads(out)
        for key in ["n_control", "n_per_treatment", "n_total", "days", "days_raw", "warnings", "explanation",
                    "alpha_adjusted", "mde_abs", "mde_rel", "power"]:
            self.assertIn(key, d)
        self.assertEqual(d["n_control"], 3841)
        self.assertEqual(d["days"], 14)

    def test_no_week_rounding_flag(self):
        _, out, _ = call("size", "--baseline", "0.1", "--mde-rel", "0.2", "--daily-traffic", "1000",
                         "--no-week-rounding", "--json")
        self.assertEqual(json.loads(out)["days"], 8)

    def test_mean(self):
        code, out, _ = call("size", "--type", "mean", "--baseline", "50", "--sd", "10", "--mde-abs", "2", "--json")
        self.assertEqual(json.loads(out)["n_control"], 393)

    def test_mean_needs_sd(self):
        code, _, err = call("size", "--type", "mean", "--baseline", "50", "--mde-abs", "2")
        self.assertEqual(code, 2)
        self.assertIn("--sd", err)

    def test_error_is_plain(self):
        code, _, err = call("size", "--baseline", "1.5", "--mde-rel", "0.1")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("Error: "))
        self.assertNotIn("Traceback", err)

    def test_missing_baseline(self):
        code, _, err = call("size", "--mde-rel", "0.1")
        self.assertEqual(code, 2)
        self.assertIn("--baseline", err)

    def test_mde_command(self):
        code, out, _ = call("mde", "--baseline", "0.05", "--daily-traffic", "1000", "--max-days", "14", "--json")
        d = json.loads(out)
        self.assertGreater(d["mde_rel"], 0.1)
        self.assertLess(d["mde_rel"], 0.4)

    def test_peeking_command(self):
        code, out, _ = call("peeking", "--baseline", "0.1", "--daily-traffic", "1000", "--days", "7",
                            "--sims", "60", "--json")
        d = json.loads(out)
        self.assertEqual(code, 0)
        for key in ["fixed_horizon", "daily_peeking", "bonferroni_looks"]:
            self.assertIn("rate", d[key])

    def test_peeking_table(self):
        _, out, _ = call("peeking", "--baseline", "0.1", "--daily-traffic", "1000", "--days", "5", "--sims", "40")
        self.assertIn("False wins", out)
        self.assertIn("SYNTHETIC", out)

    def test_check_power_command(self):
        code, out, _ = call("check-power", "--baseline", "0.1", "--mde-rel", "0.2", "--sims", "60", "--json")
        d = json.loads(out)
        self.assertIn("power_check", d)
        self.assertEqual(d["power_check"]["sims"], 60)

    def test_check_power_table(self):
        _, out, _ = call("check-power", "--baseline", "0.1", "--mde-rel", "0.2", "--sims", "50")
        self.assertIn("Achieved power", out)

    def test_help_without_command(self):
        code, out, _ = call()
        self.assertEqual(code, 0)
        self.assertIn("size", out)

    def test_module_smoke_subprocess(self):
        p = subprocess.run([sys.executable, "-m", "experiment_sizer", "size", "--baseline", "0.1",
                            "--mde-rel", "0.2"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(p.returncode, 0)
        self.assertIn(b"3,841", p.stdout)

    def test_variants_note(self):
        _, out, _ = call("size", "--baseline", "0.1", "--mde-rel", "0.2", "--variants", "3")
        self.assertIn("Bonferroni", out)


class TestPlans(unittest.TestCase):
    def test_sample_loads_eight(self):
        self.assertEqual(len(report.load_plans(PLANS)), 8)

    def test_sample_is_labelled_synthetic(self):
        with open(PLANS) as f:
            self.assertIn("SYNTHETIC", f.readline())

    def test_plans_table(self):
        code, out, _ = call("size", "--plans", PLANS)
        self.assertEqual(code, 0)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("| ")]), 9)
        self.assertIn("more than 8 weeks", out)
        self.assertIn("rare events", out)
        self.assertIn("huge changes", out)

    def test_plans_json(self):
        _, out, _ = call("size", "--plans", PLANS, "--json")
        self.assertEqual(len(json.loads(out)["plans"]), 8)

    def test_only_fictional_brands(self):
        brands = set(p["name"].split(" - ")[0] for p in report.load_plans(PLANS))
        self.assertEqual(brands, {"Brightloom Coffee Co.", "Northpeak Outdoor", "Fernway Skincare"})

    def test_missing_file(self):
        code, _, err = call("size", "--plans", "nope.csv")
        self.assertEqual(code, 2)
        self.assertIn("Could not read", err)

    def test_missing_columns(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write("name,metric\na,rate\n")
        try:
            with self.assertRaises(InputError):
                report.load_plans(f.name)
        finally:
            os.unlink(f.name)

    def test_bad_row(self):
        with self.assertRaises(InputError):
            report.size_plans([{"name": "x", "metric": "rate", "baseline": "2", "sd": "",
                                "mde_rel": "0.1", "daily_traffic": "100"}])

    def test_bad_metric(self):
        with self.assertRaises(InputError):
            report.size_plans([{"name": "x", "metric": "foo", "baseline": "0.1", "sd": "",
                                "mde_rel": "0.1", "daily_traffic": "100"}])


if __name__ == "__main__":
    unittest.main()
