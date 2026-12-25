"""Markdown tables and CSV plan loading."""
import csv
import math
from typing import Dict, List

from .core import InputError, size_mean, size_rate


def md_cell(x) -> str:
    """Make text safe inside a Markdown table cell (pipes, HTML, line breaks)."""
    return (str(x).replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;")
            .replace(">", "&gt;").replace("\r", " ").replace("\n", " "))


def md_table(headers, rows) -> str:
    out = ["| " + " | ".join(md_cell(h) for h in headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(md_cell(c) for c in r) + " |")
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
    warn = "".join("\n\nWARNING: " + w for w in r.get("warnings", []))
    return md_table(["Rule", "False wins in no-effect tests"], rows) + warn + (
        "\n\n%d simulated A/A tests (SYNTHETIC, no real difference between arms), baseline %.2f%%, "
        "%s visitors a day, seed %d. A fair test should be wrong about %.0f%% of the time."
        % (r["sims"], r["baseline"] * 100, "{:,.0f}".format(r["daily_traffic"]), r["seed"], r["alpha"] * 100))


def _split_line(line):
    return next(csv.reader([line]))


def load_plans(path: str) -> List[Dict]:
    """Read plans CSV. Lines starting with # are comments. Each plan dict carries its
    file line number in "_row"."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            raw = f.read().splitlines()
    except (OSError, UnicodeDecodeError):
        raise InputError("Could not read the plans file: %s" % path)
    lines = [(n, ln) for n, ln in enumerate(raw, 1) if ln.strip() and not ln.lstrip().startswith("#")]
    if len(lines) < 2:
        raise InputError("The plans file has no rows.")
    header = [h.strip() for h in _split_line(lines[0][1])]
    need = {"name", "metric", "baseline", "mde_rel", "daily_traffic"}
    missing = need - set(header)
    if missing:
        raise InputError("The plans file is missing columns: %s." % ", ".join(sorted(missing)))
    plans = []
    for n, ln in lines[1:]:
        cells = _split_line(ln)
        if len(cells) < len(header):
            raise InputError("row %d: has %d cells but the header has %d (too few)." % (
                n, len(cells), len(header)))
        if len(cells) > len(header):
            raise InputError("row %d: has %d cells but the header has %d (too many; check for "
                             "a comma inside a name, and quote it)." % (n, len(cells), len(header)))
        p = dict(zip(header, (c.strip() for c in cells)))
        p["_row"] = n
        plans.append(p)
    return plans


def _field(p, key, row, positive=True):
    raw = p.get(key)
    if raw is None or str(raw).strip() == "":
        raise InputError("row %d: %s is empty." % (row, key))
    try:
        v = float(raw)
    except (TypeError, ValueError):
        raise InputError("row %d: %s must be a number (got '%s')." % (row, key, raw))
    if not math.isfinite(v):
        raise InputError("row %d: %s must be a finite number (got '%s')." % (row, key, raw))
    if positive and v <= 0:
        raise InputError("row %d: %s must be more than zero." % (row, key))
    return v


def size_plans(plans, alpha=0.05, power=0.8, variants=2, round_weeks=True) -> List[Dict]:
    out = []
    for i, p in enumerate(plans, 2):
        row = p.get("_row", i)
        name = (p.get("name") or "").strip()
        if not name:
            raise InputError("row %d: name is empty." % row)
        metric = (p.get("metric") or "").strip().lower()
        if metric not in ("rate", "mean"):
            raise InputError("row %d: metric must be 'rate' or 'mean' (got '%s')." % (
                row, p.get("metric")))
        base = _field(p, "baseline", row, positive=(metric == "rate"))
        rel = _field(p, "mde_rel", row)
        daily = _field(p, "daily_traffic", row)
        kw = dict(mde_rel=rel, alpha=alpha, power=power, variants=variants,
                  daily_traffic=daily, round_weeks=round_weeks)
        try:
            if metric == "rate":
                r = size_rate(base, **kw)
            else:
                if "sd" not in p:
                    raise InputError("row %d: mean plans need an sd column." % row)
                sd = _field(p, "sd", row)
                r = size_mean(base, sd, **kw)
        except InputError as e:
            msg = str(e)
            if msg.startswith("row "):
                raise
            raise InputError("row %d: %s" % (row, msg))
        r["name"] = name
        out.append(r)
    return out


def plans_md(results: List[Dict]) -> str:
    rows = []
    for r in results:
        rows.append((r["name"], r["type"], r["baseline_fmt"], _pct(r["mde_rel"]),
                     "{:,}".format(r["n_per_treatment"]), "{:,}".format(r["n_total"]),
                     r["days"], " ".join(r["warnings"]) or "-"))
    return md_table(["Plan", "Type", "Baseline", "MDE (rel)", "Per arm", "Total", "Days", "Warnings"], rows)
