"""Seeded simulations that check the formulas: power and peeking."""
import math
import random
from typing import Dict, Optional, Tuple

from .core import (InputError, MIN_ALPHA, _num, adjusted_alpha, shares, size_mean, size_rate,
                   validate_common, zq)

MAX_SIMS = 5000
MAX_CHECK_SAMPLE = 5_000_000      # check-power: total sample cap
MAX_PEEK_DAYS = 365
MAX_WORK = 300_000_000            # coin-flip loop iterations allowed in one run


def binom(rng: random.Random, n: int, p: float) -> int:
    """Draw a binomial count. Normal approximation (rounded, clipped) when n*p and
    n*(1-p) are both at least 30; otherwise an exact Bernoulli loop."""
    if n <= 0 or p <= 0:
        return 0
    if p >= 1:
        return n
    if n * p >= 30 and n * (1 - p) >= 30:
        x = int(round(rng.gauss(n * p, math.sqrt(n * p * (1 - p)))))
        return min(n, max(0, x))
    r = rng.random
    return sum(1 for _ in range(n) if r() < p)


def wilson(successes: int, n: int, conf: float = 0.95) -> Tuple[float, float]:
    """Wilson score interval for a proportion (a 95% range for a simulated rate)."""
    if n == 0:
        return 0.0, 1.0
    z = zq(1 - (1 - conf) / 2)
    ph = successes / n
    d = 1 + z * z / n
    centre = (ph + z * z / (2 * n)) / d
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def _z_two_prop(x1, n1, x2, n2) -> float:
    pooled = (x1 + x2) / float(n1 + n2)
    if pooled <= 0 or pooled >= 1:
        return 0.0
    se = math.sqrt(pooled * (1 - pooled) * (1.0 / n1 + 1.0 / n2))
    return (x2 / float(n2) - x1 / float(n1)) / se


def _summ(hits, sims):
    lo, hi = wilson(hits, sims)
    return {"rate": hits / float(sims), "low": lo, "high": hi}


def power_rate(n_control, n_treat, p1, p2, alpha, sims=300, seed=1) -> Dict:
    rng = random.Random(seed)
    zc = zq(1 - alpha / 2)
    hits = 0
    for _ in range(sims):
        if abs(_z_two_prop(binom(rng, n_control, p1), n_control, binom(rng, n_treat, p2), n_treat)) > zc:
            hits += 1
    return dict(_summ(hits, sims), sims=sims, seed=seed)


def power_mean(n_control, n_treat, mu, delta, sd, alpha, sims=300, seed=1) -> Dict:
    """Mean test with known sd (z-test); sample means drawn from their normal distribution."""
    rng = random.Random(seed)
    zc = zq(1 - alpha / 2)
    se = sd * math.sqrt(1.0 / n_control + 1.0 / n_treat)
    hits = 0
    for _ in range(sims):
        m1 = rng.gauss(mu, sd / math.sqrt(n_control))
        m2 = rng.gauss(mu + delta, sd / math.sqrt(n_treat))
        if abs((m2 - m1) / se) > zc:
            hits += 1
    return dict(_summ(hits, sims), sims=sims, seed=seed)


def _check_sims(sims):
    sims = _num(sims, "Number of simulations")
    if sims < 1 or int(sims) != sims:
        raise InputError("Number of simulations must be a whole number of at least 1.")
    if sims > MAX_SIMS:
        raise InputError("Number of simulations is capped at %d." % MAX_SIMS)
    return int(sims)


def _slow_binom(p1, p2, n1, n2):
    return any(n * p < 30 or n * (1 - p) < 30 for n, p in ((n1, p1), (n2, p2)))


def check_power(size_result: Dict, sims=300, seed=1) -> Dict:
    """Simulate experiments at a computed sample size with the true lift equal to the MDE."""
    r = size_result
    sims = _check_sims(sims)
    if r["n_total"] > MAX_CHECK_SAMPLE:
        raise InputError("check-power is capped at %s visitors in total (this plan needs %s). "
                         "Use a bigger MDE or trust the formula." % (
                             "{:,}".format(MAX_CHECK_SAMPLE), "{:,}".format(r["n_total"])))
    if r["type"] == "rate" and _slow_binom(r["baseline"], r["target"], r["n_control"],
                                           r["n_per_treatment"]) \
            and (r["n_control"] + r["n_per_treatment"]) * sims > MAX_WORK:
        raise InputError("This check would take too long (rare events need exact coin flips). "
                         "Lower --sims or use a bigger MDE.")
    out = (power_rate(r["n_control"], r["n_per_treatment"], r["baseline"], r["target"],
                      r["alpha_adjusted"], sims, seed)
           if r["type"] == "rate" else
           power_mean(r["n_control"], r["n_per_treatment"], r["baseline"], r["mde_abs"], r["sd"],
                      r["alpha_adjusted"], sims, seed))
    out["target_power"] = r["power"]
    return out


def peeking(baseline, daily_traffic, days, alpha=0.05, sims=300, seed=1) -> Dict:
    """A/A tests (no real effect), checked every day. Compares one look at the end,
    stopping at the first p < alpha, and Bonferroni across looks (alpha / days)."""
    baseline = _num(baseline, "baseline rate")
    if not 0 < baseline < 1:
        raise InputError("Baseline rate must be between 0 and 1 (for example 0.05 for 5%).")
    daily_traffic = _num(daily_traffic, "daily traffic")
    if daily_traffic < 2:
        raise InputError("Daily traffic must be at least 2 (one visitor per arm).")
    if daily_traffic > 1e9:
        raise InputError("Daily traffic above 1,000,000,000 is not realistic.")
    days = _num(days, "days")
    if days < 1 or int(days) != days:
        raise InputError("Days must be a whole number of at least 1.")
    if days > MAX_PEEK_DAYS:
        raise InputError("Days is capped at %d for the peeking simulation." % MAX_PEEK_DAYS)
    alpha = _num(alpha, "alpha")
    if not MIN_ALPHA <= alpha < 1:
        raise InputError("alpha must be between 1e-12 and 1 (usually 0.05).")
    sims = _check_sims(sims)
    days = int(days)
    per_arm = int(daily_traffic // 2)
    if _slow_binom(baseline, baseline, per_arm, per_arm) and 2 * per_arm * days * sims > MAX_WORK:
        raise InputError("This simulation would take too long (rare events need exact coin "
                         "flips). Lower --sims or --days, or use less traffic.")
    warnings = []
    if per_arm < 30:
        warnings.append("Under 30 visitors per arm per day (%d): the normal approximation is "
                        "rough and results will be noisy." % per_arm)
    if daily_traffic != 2 * per_arm:
        warnings.append("Daily traffic is split evenly between two arms and rounded down to "
                        "%d per arm (%d used out of %s a day)." % (
                            per_arm, 2 * per_arm, "{:,.10g}".format(daily_traffic)))
    rng = random.Random(seed)
    z_naive = zq(1 - alpha / 2)
    z_bonf = zq(1 - alpha / (2.0 * days))
    fixed = peek = bonf = 0
    for _ in range(sims):
        x1 = x2 = n = 0
        peeked = bonferroni = False
        z = 0.0
        for _d in range(days):
            x1 += binom(rng, per_arm, baseline)
            x2 += binom(rng, per_arm, baseline)
            n += per_arm
            z = abs(_z_two_prop(x1, n, x2, n))
            if z > z_naive:
                peeked = True
            if z > z_bonf:
                bonferroni = True
        # one look at the end of the same data
        fixed += z > z_naive
        peek += peeked
        bonf += bonferroni
    return {"baseline": baseline, "daily_traffic": daily_traffic, "per_arm_daily": per_arm,
            "days": days, "alpha": alpha, "sims": sims, "seed": seed, "warnings": warnings,
            "fixed_horizon": _summ(fixed, sims), "daily_peeking": _summ(peek, sims),
            "bonferroni_looks": _summ(bonf, sims)}
