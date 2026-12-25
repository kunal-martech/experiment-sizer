"""Closed-form sample size, minimum detectable effect and plain-English warnings.

Formula variant: standard two-proportion normal approximation, pooled variance
under H0 and unpooled variance under H1. Online calculators can differ by a few percent.
"""
import math
from statistics import NormalDist
from typing import Dict, List, Optional

_N = NormalDist()

MAX_TOTAL_SAMPLE = 1e9   # above this the test is not realistic
MAX_DAYS = 3650          # ten years; beyond this nothing is plannable
MIN_ALPHA = 1e-12


class InputError(ValueError):
    """Raised with a plain-English message when an input is not usable."""


def zq(p: float) -> float:
    return _N.inv_cdf(p)


def _num(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError("%s must be a number." % name)
    try:
        value = float(value)
    except OverflowError:
        raise InputError("%s must be a finite number." % name)
    if not math.isfinite(value):
        raise InputError("%s must be a finite number (not NaN or infinity)." % name)
    return value


def validate_common(alpha: float, power: float, variants: int, control_share: Optional[float]):
    alpha = _num(alpha, "alpha")
    power = _num(power, "power")
    if not MIN_ALPHA <= alpha < 1:
        raise InputError("alpha must be between 1e-12 and 1 (usually 0.05).")
    if not 0 < power < 1:
        raise InputError("power must be between 0 and 1 (usually 0.8).")
    if not isinstance(variants, int) or isinstance(variants, bool) or variants < 2:
        raise InputError("variants must be a whole number of at least 2 (control plus one change).")
    if control_share is not None:
        control_share = _num(control_share, "control share")
        if not 0 < control_share < 1:
            raise InputError("control share must be between 0 and 1 (for example 0.5).")
    return alpha, power


def shares(variants: int, control_share: Optional[float]):
    """Return (control share, share of each treatment arm). Default is an equal split."""
    c = 1.0 / variants if control_share is None else control_share
    t = (1.0 - c) / (variants - 1)
    return c, t


def adjusted_alpha(alpha: float, variants: int) -> float:
    """Bonferroni: split alpha across the treatment-vs-control comparisons."""
    return alpha / (variants - 1)


def _resolve_effect(baseline, mde_rel, mde_abs, what):
    if (mde_rel is None) == (mde_abs is None):
        raise InputError("Give exactly one of a relative MDE (e.g. 0.10 = 10%% lift) or an absolute MDE for %s." % what)
    if mde_rel is not None:
        mde_rel = _num(mde_rel, "relative MDE")
        if mde_rel <= 0:
            raise InputError("The MDE must be bigger than zero.")
        return baseline * mde_rel
    mde_abs = _num(mde_abs, "absolute MDE")
    if mde_abs <= 0:
        raise InputError("The MDE must be bigger than zero.")
    return mde_abs


def _check_rate(baseline):
    baseline = _num(baseline, "baseline rate")
    if not 0 < baseline < 1:
        raise InputError("Baseline rate must be between 0 and 1 (for example 0.031 for 3.1%).")
    return baseline


def _check_daily(daily_traffic):
    if daily_traffic is None:
        return None
    daily_traffic = _num(daily_traffic, "daily traffic")
    if daily_traffic <= 0:
        raise InputError("Daily traffic must be more than zero.")
    return daily_traffic


def _whole(x: float) -> int:
    if not math.isfinite(x) or x > MAX_TOTAL_SAMPLE * 10:
        raise InputError("This needs far more than %s visitors: this test is not realistic. "
                         "Pick a bigger MDE." % "{:,.0f}".format(MAX_TOTAL_SAMPLE))
    return int(math.ceil(x - 1e-9))


def _check_total(n_total: int):
    if n_total > MAX_TOTAL_SAMPLE:
        raise InputError("This needs %s visitors in total: this test is not realistic. "
                         "Pick a bigger MDE." % "{:,}".format(n_total))


def n_control_rate(p1: float, p2: float, alpha: float, power: float, k: float = 1.0) -> int:
    """Control-arm sample size for two proportions. k = treatment size / control size."""
    delta = abs(p2 - p1)
    za = zq(1 - alpha / 2)
    zb = zq(power)
    pbar = (p1 + k * p2) / (1 + k)
    t1 = za * math.sqrt((1 + 1.0 / k) * pbar * (1 - pbar))
    t2 = zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / k)
    return _whole((t1 + t2) ** 2 / delta ** 2)


def n_control_mean(sd: float, delta: float, alpha: float, power: float, k: float = 1.0) -> int:
    za = zq(1 - alpha / 2)
    zb = zq(power)
    return _whole((1 + 1.0 / k) * (za + zb) ** 2 * sd ** 2 / delta ** 2)


def make_warnings(days_raw, days, mde_rel, baseline, kind, round_weeks) -> List[str]:
    out = []
    if days_raw is not None and days is not None:
        if round_weeks and days != days_raw:
            out.append("Rounded from %d to %d days so every day of the week is covered equally. "
                       "Weekday and weekend visitors often behave differently." % (days_raw, days))
        if days > MAX_DAYS:
            out.append("This test would run %d days (over %d, about 10 years). Treat the plan "
                       "as unrealistic." % (days, MAX_DAYS))
        if days > 56:
            out.append("This test needs %d days (more than 8 weeks). Seasons, campaigns and "
                       "cookie loss will blur the result. Consider a bigger MDE or more traffic." % days)
    if mde_rel is not None and mde_rel > 0.5:
        out.append("The relative MDE is %.0f%%: you can only detect huge changes. Smaller real "
                   "effects will be missed." % (mde_rel * 100))
    if kind == "rate" and baseline < 0.005:
        out.append("Baseline is under 0.5%: rare events need lots of traffic.")
    return out


def _finish(res, daily_traffic, round_weeks):
    total = res["n_total"]
    if daily_traffic is not None:
        days_raw = int(math.ceil(total / daily_traffic - 1e-9))
        days = int(math.ceil(days_raw / 7.0)) * 7 if round_weeks else days_raw
    else:
        days_raw = days = None
    res.update(daily_traffic=daily_traffic, days_raw=days_raw, days=days, round_weeks=round_weeks)
    res["warnings"] = make_warnings(days_raw, days, res["mde_rel"], res["baseline"], res["type"], round_weeks)
    return res


def _explain(res):
    unit = "visitors"
    lift = "" if res["mde_rel"] is None else " (a %.1f%% relative lift)" % (res["mde_rel"] * 100)
    txt = ("To detect a change from %s to %s%s with %.0f%% power and a "
           "%g%% false-alarm rate, send %s %s to each treatment arm and %s to control, "
           "%s in total" % (
               res["baseline_fmt"], res["target_fmt"], lift, res["power"] * 100,
               round(res["alpha_adjusted"] * 100, 3), "{:,}".format(res["n_per_treatment"]), unit,
               "{:,}".format(res["n_control"]), "{:,}".format(res["n_total"])))
    if res["days"] is not None:
        txt += ", which takes about %d days at %s visitors a day" % (res["days"], "{:,.0f}".format(res["daily_traffic"]))
    txt += "."
    if res["variants"] > 2:
        txt += (" With %d variants, alpha is Bonferroni-adjusted: %.4f / %d = %.4f per comparison."
                % (res["variants"], res["alpha"], res["variants"] - 1, res["alpha_adjusted"]))
    return txt


def size_rate(baseline, mde_rel=None, mde_abs=None, alpha=0.05, power=0.8, variants=2,
              control_share=None, daily_traffic=None, round_weeks=True) -> Dict:
    baseline = _check_rate(baseline)
    alpha, power = validate_common(alpha, power, variants, control_share)
    daily_traffic = _check_daily(daily_traffic)
    delta = _resolve_effect(baseline, mde_rel, mde_abs, "a conversion rate")
    target = baseline + delta
    if target >= 1:
        raise InputError("Baseline plus MDE reaches 100%% or more (%.1f%%). Pick a smaller MDE." % (target * 100))
    a_adj = adjusted_alpha(alpha, variants)
    c, t = shares(variants, control_share)
    k = t / c
    n_c = n_control_rate(baseline, target, a_adj, power, k)
    n_t = int(math.ceil(n_c * k - 1e-9))
    _check_total(n_c + (variants - 1) * n_t)
    res = {
        "type": "rate", "baseline": baseline, "target": target, "mde_abs": delta,
        "mde_rel": delta / baseline, "alpha": alpha, "alpha_adjusted": a_adj, "power": power,
        "variants": variants, "control_share": c, "treatment_share": t,
        "n_control": n_c, "n_per_treatment": n_t, "n_total": n_c + (variants - 1) * n_t,
        "baseline_fmt": "%.2f%%" % (baseline * 100), "target_fmt": "%.2f%%" % (target * 100),
    }
    _finish(res, daily_traffic, round_weeks)
    res["explanation"] = _explain(res)
    return res


def size_mean(baseline, sd, mde_rel=None, mde_abs=None, alpha=0.05, power=0.8, variants=2,
              control_share=None, daily_traffic=None, round_weeks=True) -> Dict:
    baseline = _num(baseline, "baseline mean")
    sd = _num(sd, "standard deviation")
    if sd <= 0:
        raise InputError("Standard deviation must be more than zero.")
    alpha, power = validate_common(alpha, power, variants, control_share)
    daily_traffic = _check_daily(daily_traffic)
    if mde_rel is not None and baseline <= 0:
        raise InputError("A relative MDE needs a baseline mean above zero. Use an absolute MDE instead.")
    delta = _resolve_effect(baseline, mde_rel, mde_abs, "a mean")
    a_adj = adjusted_alpha(alpha, variants)
    c, t = shares(variants, control_share)
    k = t / c
    n_c = n_control_mean(sd, delta, a_adj, power, k)
    n_t = int(math.ceil(n_c * k - 1e-9))
    _check_total(n_c + (variants - 1) * n_t)
    rel = delta / baseline if baseline > 0 else None
    res = {
        "type": "mean", "baseline": baseline, "sd": sd, "target": baseline + delta, "mde_abs": delta,
        "mde_rel": rel, "alpha": alpha, "alpha_adjusted": a_adj, "power": power,
        "variants": variants, "control_share": c, "treatment_share": t,
        "n_control": n_c, "n_per_treatment": n_t, "n_total": n_c + (variants - 1) * n_t,
        "baseline_fmt": "%.2f" % baseline, "target_fmt": "%.2f" % (baseline + delta),
    }
    _finish(res, daily_traffic, round_weeks)
    res["explanation"] = _explain(res)
    return res


def mde(kind, baseline, daily_traffic, max_days, sd=None, alpha=0.05, power=0.8, variants=2,
        control_share=None, round_weeks=True) -> Dict:
    """Smallest lift detectable with the traffic available in max_days."""
    alpha, power = validate_common(alpha, power, variants, control_share)
    daily_traffic = _check_daily(daily_traffic)
    if daily_traffic is None:
        raise InputError("Daily traffic is required.")
    max_days = _num(max_days, "max days")
    if max_days < 1:
        raise InputError("Max days must be at least 1.")
    if max_days > MAX_DAYS:
        raise InputError("Max days must be %d or less (about 10 years)." % MAX_DAYS)
    days_used = int(max_days)
    if round_weeks and days_used >= 7:
        days_used = days_used // 7 * 7
    total = daily_traffic * days_used
    a_adj = adjusted_alpha(alpha, variants)
    c, t = shares(variants, control_share)
    k = t / c
    avail_c = total * c
    if kind == "rate":
        baseline = _check_rate(baseline)
        lo, hi = 1e-9, 1 - baseline - 1e-9
        if n_control_rate(baseline, baseline + hi, a_adj, power, k) > avail_c:
            raise InputError("Even a jump to ~100%% is not detectable with this little traffic (%d visitors)." % total)
        for _ in range(200):
            mid = (lo + hi) / 2
            if n_control_rate(baseline, baseline + mid, a_adj, power, k) <= avail_c:
                hi = mid
            else:
                lo = mid
        delta = hi
    elif kind == "mean":
        baseline = _num(baseline, "baseline mean")
        sd = _num(sd, "standard deviation")
        if sd <= 0:
            raise InputError("Standard deviation must be more than zero.")
        delta = (zq(1 - a_adj / 2) + zq(power)) * sd * math.sqrt((1 + 1.0 / k) / avail_c)
    else:
        raise InputError("type must be 'rate' or 'mean'.")
    rel = delta / baseline if baseline > 0 else None
    res = {"type": kind, "baseline": baseline, "daily_traffic": daily_traffic, "max_days": int(max_days),
           "days_used": days_used, "total_visitors": int(total), "alpha": alpha, "alpha_adjusted": a_adj,
           "power": power, "variants": variants, "mde_abs": delta, "mde_rel": rel}
    res["warnings"] = make_warnings(None, None, rel, baseline, kind, round_weeks)
    if round_weeks and days_used != int(max_days):
        res["warnings"].insert(0, "Used %d whole weeks (%d days) of your %d days so weekdays are covered equally."
                               % (days_used // 7, days_used, int(max_days)))
    if rel is not None:
        res["explanation"] = ("With %s visitors in %d days you can reliably detect a lift of about %.1f%% "
                              "relative (%.4g absolute). Anything smaller is likely to be missed."
                              % ("{:,}".format(int(total)), days_used, rel * 100, delta))
    else:
        res["explanation"] = ("With %s visitors in %d days you can reliably detect a change of about %.4g."
                              % ("{:,}".format(int(total)), days_used, delta))
    return res
