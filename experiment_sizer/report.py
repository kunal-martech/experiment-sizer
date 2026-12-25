"""Markdown tables and CSV plan loading."""
import csv
from typing import Dict, List

from .core import InputError, size_mean, size_rate


def md_table(headers, rows) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(out)


def _pct(x):
    return "%.1f%%" % (x * 100) if x is not None else "n/a"


def pct_range(s) -> str:
    return "%.1f%% (95%% range %.1f%%-%.1f%%)" % (s["rate"] * 100, s["low"] * 100, s["high"] * 100)


def size_md(r: Dict) -> str:
    rows = [
        ("Type", "conversion rate" if r["type"] == "rate" else "average value (mean)"),
        ("Baseline", r["baseline_fmt"]),
        ("Target", r["target_fmt"]),
        ("MDE (relative)", _pct(r["mde_rel"])),
        ("MDE (absolute)", "%.4g" % r["mde_abs"]),
        ("Alpha (per comparison)", "%.4f" % r["alpha_adjusted"]),
        ("Power", _pct(r["power"])),
        ("Variants", r["variants"]),
        ("Sample per treatment arm", "{:,}".format(r["n_per_treatment"])),
        ("Sample in control", "{:,}".format(r["n_control"])),
        ("Total sample", "{:,}".format(r["n_total"])),
    ]
    if r["days"] is not None:
        rows.append(("Days needed", "%d (%d before rounding to whole weeks)" % (r["days"], r["days_raw"])
                     if r["round_weeks"] and r["days"] != r["days_raw"] else r["days"]))
    text = md_table(["Item", "Value"], rows) + "\n\n" + r["explanation"]
    if r["variants"] > 2:
        text += "\n\nNote: alpha is Bonferroni-adjusted for %d treatment-vs-control comparisons." % (r["variants"] - 1)
    for w in r["warnings"]:
        text += "\n\nWARNING: " + w
    return text


def mde_md(r: Dict) -> str:
    rows = [("Daily traffic", "{:,.0f}".format(r["daily_traffic"])), ("Days used", r["days_used"]),
            ("Total visitors", "{:,}".format(r["total_visitors"])), ("Baseline", "%.4g" % r["baseline"]),
            ("Smallest detectable lift (relative)", _pct(r["mde_rel"])),
            ("Smallest detectable lift (absolute)", "%.4g" % r["mde_abs"])]
    text = md_table(["Item", "Value"], rows) + "\n\n" + r["explanation"]
    for w in r["warnings"]:
        text += "\n\nWARNING: " + w
    return text


def power_md(size: Dict, p: Dict) -> str:
    rows = [("Total sample", "{:,}".format(size["n_total"])), ("Target power", _pct(p["target_power"])),
            ("Achieved power", pct_range(p)), ("Simulated tests", p["sims"]), ("Seed", p["seed"])]
    return md_table(["Item", "Value"], rows) + (
        "\n\nEach simulated test has a true lift equal to the MDE. Achieved power is the share that "
        "correctly called a win.")


def peeking_md(r: Dict) -> str:
    rows = [("One look at day %d (fixed horizon)" % r["days"], pct_range(r["fixed_horizon"])),
            ("Check daily, stop at first p < %.2f" % r["alpha"], pct_range(r["daily_peeking"])),
            ("Check daily with Bonferroni (alpha / %d)" % r["days"], pct_range(r["bonferroni_looks"]))]
    return md_table(["Rule", "False wins in no-effect tests"], rows) + (
        "\n\n%d simulated A/A tests (SYNTHETIC, no real difference between arms), baseline %.2f%%, "
        "%s visitors a day, seed %d. A fair test should be wrong about %.0f%% of the time."
        % (r["sims"], r["baseline"] * 100, "{:,.0f}".format(r["daily_traffic"]), r["seed"], r["alpha"] * 100))


def load_plans(path: str) -> List[Dict]:
    """Read plans CSV. Lines starting with # are comments."""
    try:
        with open(path, newline="") as f:
            lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        raise InputError("Could not read the plans file: %s" % path)
    plans = list(csv.DictReader(lines))
    if not plans:
        raise InputError("The plans file has no rows.")
    need = {"name", "metric", "baseline", "mde_rel", "daily_traffic"}
    missing = need - set(plans[0].keys())
    if missing:
        raise InputError("The plans file is missing columns: %s." % ", ".join(sorted(missing)))
    return plans


def size_plans(plans, alpha=0.05, power=0.8, variants=2, round_weeks=True) -> List[Dict]:
    out = []
    for i, p in enumerate(plans, 2):
        try:
            base = float(p["baseline"])
            rel = float(p["mde_rel"])
            daily = float(p["daily_traffic"])
            kw = dict(mde_rel=rel, alpha=alpha, power=power, variants=variants,
                      daily_traffic=daily, round_weeks=round_weeks)
            if p["metric"].strip() == "rate":
                r = size_rate(base, **kw)
            elif p["metric"].strip() == "mean":
                r = size_mean(base, float(p["sd"]), **kw)
            else:
                raise InputError("metric must be 'rate' or 'mean'.")
        except (ValueError, KeyError, TypeError) as e:
            raise InputError("Row %d (%s) is not usable: %s" % (i, p.get("name", "?"), e))
        r["name"] = p["name"]
        out.append(r)
    return out


def plans_md(results: List[Dict]) -> str:
    rows = []
    for r in results:
        rows.append((r["name"], r["type"], r["baseline_fmt"], _pct(r["mde_rel"]),
                     "{:,}".format(r["n_per_treatment"]), "{:,}".format(r["n_total"]),
                     r["days"], " ".join(r["warnings"]) or "-"))
    return md_table(["Plan", "Type", "Baseline", "MDE (rel)", "Per arm", "Total", "Days", "Warnings"], rows)
