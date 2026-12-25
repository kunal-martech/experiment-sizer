"""Command line interface: size, mde, peeking, check-power."""
import argparse
import json
import statistics
import sys
from typing import List, Optional

from . import report, sim
from .core import InputError, mde, size_mean, size_rate


def _effect_args(p):
    p.add_argument("--mde-rel", type=float, help="relative lift to detect, e.g. 0.10 for +10%%")
    p.add_argument("--mde-abs", type=float, help="absolute change to detect, e.g. 0.01")


def _common(p, traffic_required=False):
    p.add_argument("--type", choices=["rate", "mean"], default="rate",
                   help="rate = conversion rate; mean = average value such as revenue per visitor")
    p.add_argument("--baseline", type=float, help="current rate (0-1) or current mean")
    p.add_argument("--sd", type=float, help="standard deviation (mean type only)")
    p.add_argument("--alpha", type=float, default=0.05, help="false-alarm rate, two-sided (default 0.05)")
    p.add_argument("--power", type=float, default=0.8, help="chance to catch a real MDE-sized lift (default 0.8)")
    p.add_argument("--variants", type=int, default=2, help="arms including control (default 2)")
    p.add_argument("--control-share", type=float, help="share of traffic to control (default equal split)")
    p.add_argument("--no-week-rounding", action="store_true", help="do not round days up to whole weeks")
    p.add_argument("--json", action="store_true", help="machine-readable output")


def build_parser():
    ap = argparse.ArgumentParser(prog="experiment_sizer",
                                 description="Plan A/B tests before launch: sample size, MDE, power, peeking.")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("size", help="visitors and days needed")
    _common(s)
    _effect_args(s)
    s.add_argument("--daily-traffic", type=float, help="eligible visitors per day (all arms together)")
    s.add_argument("--plans", help="CSV of test plans to size in one table")
    m = sub.add_parser("mde", help="smallest detectable lift for your traffic and time")
    _common(m)
    m.add_argument("--daily-traffic", type=float, required=True)
    m.add_argument("--max-days", type=float, required=True)
    c = sub.add_parser("check-power", help="simulate tests at the computed size")
    _common(c)
    _effect_args(c)
    c.add_argument("--daily-traffic", type=float)
    c.add_argument("--sims", type=int, default=300, help="simulated tests (max 5000)")
    c.add_argument("--seed", type=int, default=1)
    k = sub.add_parser("peeking", help="how much early peeking inflates false wins")
    k.add_argument("--baseline", type=float, required=True)
    k.add_argument("--daily-traffic", type=float, required=True)
    k.add_argument("--days", type=int, default=14)
    k.add_argument("--alpha", type=float, default=0.05)
    k.add_argument("--sims", type=int, default=500, help="simulated tests (max 5000)")
    k.add_argument("--seed", type=int, default=1)
    k.add_argument("--json", action="store_true")
    return ap


def _clean(x):
    if isinstance(x, float):
        return round(x, 10)
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_clean(v) for v in x]
    return x


def _dump(x):
    return json.dumps(_clean(x), indent=2)


def _size(a):
    rw = not a.no_week_rounding
    if a.type == "rate":
        return size_rate(a.baseline, a.mde_rel, a.mde_abs, a.alpha, a.power, a.variants,
                         a.control_share, a.daily_traffic, rw)
    if a.sd is None:
        raise InputError("--sd (standard deviation) is required for --type mean.")
    return size_mean(a.baseline, a.sd, a.mde_rel, a.mde_abs, a.alpha, a.power, a.variants,
                     a.control_share, a.daily_traffic, rw)


def _need_baseline(a):
    if a.baseline is None:
        raise InputError("--baseline is required.")


def run(argv: Optional[List[str]] = None) -> str:
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.cmd is None:
        return ap.format_help()
    if a.cmd == "size":
        if a.plans:
            res = report.size_plans(report.load_plans(a.plans), a.alpha, a.power, a.variants,
                                    not a.no_week_rounding)
            if a.json:
                return _dump({"plans": res})
            return report.plans_md(res) + "\n\nPlans are SYNTHETIC examples if you use the bundled file."
        _need_baseline(a)
        r = _size(a)
        return _dump(r) if a.json else report.size_md(r)
    if a.cmd == "mde":
        _need_baseline(a)
        r = mde(a.type, a.baseline, a.daily_traffic, a.max_days, a.sd, a.alpha, a.power,
                a.variants, a.control_share, not a.no_week_rounding)
        return _dump(r) if a.json else report.mde_md(r)
    if a.cmd == "check-power":
        _need_baseline(a)
        r = _size(a)
        p = sim.check_power(r, a.sims, a.seed)
        if a.json:
            return _dump({"size": r, "power_check": p})
        return report.size_md(r) + "\n\n" + report.power_md(r, p)
    r = sim.peeking(a.baseline, a.daily_traffic, a.days, a.alpha, a.sims, a.seed)
    return _dump(r) if a.json else report.peeking_md(r)


def main(argv: Optional[List[str]] = None) -> int:
    try:
        print(run(argv))
        return 0
    except InputError as e:
        print("Error: %s" % e, file=sys.stderr)
        return 2
    except (OverflowError, statistics.StatisticsError):
        print("Error: these numbers are too extreme to calculate. Check for very large or "
              "very small values (alpha, MDE, traffic).", file=sys.stderr)
        return 2
