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


def _csv(text, bom=False):
    import tempfile
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8-sig" if bom else "utf-8")
    f.write(text)
    f.close()
    return f.name


class TestQaFixes(unittest.TestCase):
    def _plans_err(self, text):
        path = _csv(text)
        try:
            return call("size", "--plans", path)
        finally:
            os.unlink(path)

    def test_inf_and_nan_rejected(self):
        for v in ("inf", "-inf", "nan"):
            code, _, err = call("size", "--baseline", "0.1", "--mde-rel=" + v)
            self.assertEqual(code, 2, v)
            self.assertIn("Error:", err)

    def test_tiny_alpha_rejected(self):
        code, _, err = call("size", "--baseline", "0.1", "--mde-rel", "0.2", "--alpha", "1e-300")
        self.assertEqual(code, 2)
        self.assertIn("alpha", err)

    def test_overflow_and_statistics_error_caught(self):
        for exc in (OverflowError("x"), __import__("statistics").StatisticsError("y")):
            orig = cli.run
            cli.run = lambda argv=None, e=exc: (_ for _ in ()).throw(e)
            try:
                code, _, err = call("size")
            finally:
                cli.run = orig
            self.assertEqual(code, 2)
            self.assertIn("too extreme", err)
            self.assertNotIn("Traceback", err)

    def test_huge_total_is_error(self):
        code, _, err = call("size", "--baseline", "0.1", "--mde-rel", "0.00001")
        self.assertEqual(code, 2)
        self.assertIn("not realistic", err)

    def test_days_over_3650_warns(self):
        code, out, _ = call("size", "--baseline", "0.1", "--mde-rel", "0.01", "--daily-traffic", "100")
        self.assertEqual(code, 0)
        self.assertIn("over 3650", out)

    def test_max_days_over_3650_rejected(self):
        code, _, err = call("mde", "--baseline", "0.1", "--daily-traffic", "1000", "--max-days", "3651")
        self.assertEqual(code, 2)
        self.assertIn("3650", err)

    def test_plans_bom_ok(self):
        path = _csv("name,metric,baseline,mde_rel,daily_traffic\nA,rate,0.1,0.2,1000\n", bom=True)
        try:
            self.assertEqual(report.load_plans(path)[0]["name"], "A")
        finally:
            os.unlink(path)

    def test_plans_mean_needs_sd(self):
        code, _, err = self._plans_err("name,metric,baseline,mde_rel,daily_traffic\n"
                                       "A,rate,0.1,0.2,1000\nB,mean,5,0.1,1000\n")
        self.assertEqual(code, 2)
        self.assertIn("row 3: ", err)
        self.assertIn("mean plans need an sd column", err)

    def test_plans_empty_sd_value(self):
        code, _, err = self._plans_err("name,metric,baseline,sd,mde_rel,daily_traffic\n"
                                       "B,mean,5,,0.1,1000\n")
        self.assertEqual(code, 2)
        self.assertIn("row 2: sd is empty", err)

    def test_plans_bad_fields(self):
        head = "name,metric,baseline,mde_rel,daily_traffic\n"
        cases = [("A,rate,abc,0.2,1000", "baseline must be a number"),
                 ("A,rate,0.1,inf,1000", "finite"),
                 ("A,rate,0.1,0.2,-5", "more than zero"),
                 (",rate,0.1,0.2,1000", "name is empty"),
                 ("A,foo,0.1,0.2,1000", "metric must be"),
                 ("A,rate,0.1,0.2", "too few"),
                 ("A,rate,0.1,0.2,1000,9", "too many")]
        for line, msg in cases:
            code, _, err = self._plans_err(head + line + "\n")
            self.assertEqual(code, 2, line)
            self.assertIn(msg, err, line)
            self.assertIn("row 2", err)
            self.assertNotIn("Traceback", err)

    def test_markdown_escapes_plan_names(self):
        path = _csv("name,metric,baseline,mde_rel,daily_traffic\n"
                    "A|B <script>,rate,0.1,0.2,1000\n")
        try:
            code, out, _ = call("size", "--plans", path)
        finally:
            os.unlink(path)
        self.assertEqual(code, 0)
        self.assertIn("A\\|B &lt;script&gt;", out)
        self.assertNotIn("<script>", out)

    def test_check_power_caps(self):
        code, _, err = call("check-power", "--baseline", "0.1", "--mde-rel", "0.2", "--sims", "5001")
        self.assertEqual(code, 2)
        self.assertIn("capped at 5000", err)
        code, _, err = call("check-power", "--baseline", "0.1", "--mde-rel", "0.001", "--sims", "10")
        self.assertEqual(code, 2)
        self.assertIn("capped at 5,000,000", err)

    def test_peeking_warnings_and_rounding(self):
        code, out, _ = call("peeking", "--baseline", "0.1", "--daily-traffic", "41", "--days", "3", "--sims", "20")
        self.assertEqual(code, 0)
        self.assertIn("Under 30 visitors per arm", out)
        self.assertIn("rounded down to 20 per arm", out)
        code, out, _ = call("peeking", "--baseline", "0.1", "--daily-traffic", "2000", "--days", "3", "--sims", "20")
        self.assertNotIn("WARNING", out)

    def test_peeking_rejects_inf_and_caps(self):
        for args in (["--daily-traffic", "inf"], ["--baseline", "nan"], ["--alpha", "0"],
                     ["--days", "366"], ["--sims", "5001"]):
            opts = {"--baseline": "0.1", "--daily-traffic": "1000", "--days": "7", "--sims": "10"}
            opts[args[0]] = args[1]
            base = [x for kv in opts.items() for x in kv]
            code, _, err = call("peeking", *base)
            self.assertEqual(code, 2, args)
            self.assertIn("Error:", err)


if __name__ == "__main__":
    unittest.main()
