"""Seeded simulations that check the formulas: power and peeking."""
import math
import random
from typing import Dict, Optional, Tuple

from .core import InputError, adjusted_alpha, shares, size_mean, size_rate, validate_common, zq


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


def check_power(size_result: Dict, sims=300, seed=1) -> Dict:
    """Simulate experiments at a computed sample size with the true lift equal to the MDE."""
    r = size_result
    if sims < 1:
        raise InputError("Number of simulations must be at least 1.")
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
    if not 0 < baseline < 1:
        raise InputError("Baseline rate must be between 0 and 1 (for example 0.05 for 5%).")
    if daily_traffic is None or daily_traffic < 2:
        raise InputError("Daily traffic must be at least 2 (one visitor per arm).")
    if days < 1 or int(days) != days:
        raise InputError("Days must be a whole number of at least 1.")
    if not 0 < alpha < 1:
        raise InputError("alpha must be between 0 and 1 (usually 0.05).")
    if sims < 1:
        raise InputError("Number of simulations must be at least 1.")
    days = int(days)
    per_arm = int(daily_traffic // 2)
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
    return {"baseline": baseline, "daily_traffic": daily_traffic, "days": days, "alpha": alpha,
            "sims": sims, "seed": seed,
            "fixed_horizon": _summ(fixed, sims), "daily_peeking": _summ(peek, sims),
            "bonferroni_looks": _summ(bonf, sims)}
