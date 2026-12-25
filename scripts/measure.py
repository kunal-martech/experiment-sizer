"""Big simulation runs behind the README numbers. Not part of the test suite.

Run:  python3 scripts/measure.py
All data here is SYNTHETIC (simulated visitors).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from experiment_sizer import sim  # noqa: E402
from experiment_sizer.core import size_mean, size_rate  # noqa: E402
from experiment_sizer.report import md_table  # noqa: E402

SIMS = 2000
SCENARIOS = [
    ("Email open rate 22%, +5% relative", lambda: size_rate(0.22, mde_rel=0.05)),
    ("Landing page 3.1%, +15% relative", lambda: size_rate(0.031, mde_rel=0.15)),
    ("Ad CTR 1.2%, +20% relative", lambda: size_rate(0.012, mde_rel=0.20)),
    ("Revenue per visitor 4.20 (sd 18), +10% relative", lambda: size_mean(4.20, 18, mde_rel=0.10)),
]


def main():
    t0 = time.time()
    print("# experiment-sizer measurement run (SYNTHETIC simulated tests)\n")
    print("## Achieved power at the computed sample size (target 80%%, %d simulated tests each)\n" % SIMS)
    rows, rates = [], []
    for i, (name, fn) in enumerate(SCENARIOS):
        r = fn()
        p = sim.check_power(r, SIMS, seed=100 + i)
        rates.append(p["rate"])
        rows.append((name, "{:,}".format(r["n_per_treatment"]), "%.1f%%" % (p["rate"] * 100),
                     "%.1f%%-%.1f%%" % (p["low"] * 100, p["high"] * 100)))
    print(md_table(["Scenario", "Per arm", "Achieved power", "95% range"], rows))
    print("\nPOWER_RANGE: %.1f%%-%.1f%% measured power vs 80%% target across %d scenarios (%d simulated tests each)"
          % (min(rates) * 100, max(rates) * 100, len(SCENARIOS), SIMS))
    print("\n## False wins in no-effect (A/A) tests: baseline 10%%, 2,000 visitors a day, alpha 5%%, %d tests each\n" % SIMS)
    rows = []
    for days in (14, 28):
        r = sim.peeking(0.10, 2000, days, 0.05, SIMS, seed=7 + days)
        f, d, b = r["fixed_horizon"], r["daily_peeking"], r["bonferroni_looks"]
        rows.append(("%d days" % days, "%.1f%% (%.1f-%.1f)" % (f["rate"] * 100, f["low"] * 100, f["high"] * 100),
                     "%.1f%% (%.1f-%.1f)" % (d["rate"] * 100, d["low"] * 100, d["high"] * 100),
                     "%.1f%% (%.1f-%.1f)" % (b["rate"] * 100, b["low"] * 100, b["high"] * 100)))
        print("PEEK_%d: fixed %.1f%% -> daily peeking %.1f%% -> Bonferroni %.1f%%"
              % (days, f["rate"] * 100, d["rate"] * 100, b["rate"] * 100))
    print()
    print(md_table(["Test length", "One look at the end", "Check daily, stop at first win", "Daily with Bonferroni"], rows))
    print("\nRuntime: %.1f seconds" % (time.time() - t0))


if __name__ == "__main__":
    main()
