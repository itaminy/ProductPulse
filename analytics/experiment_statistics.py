from math import ceil, isfinite

import numpy as np
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import confint_proportions_2indep, proportion_effectsize, proportions_ztest


def binary(control, treatment, alpha):
    return binary_counts(sum(control), len(control), sum(treatment), len(treatment), alpha)


def binary_counts(k0, n0, k1, n1, alpha):
    if not n0 or not n1:
        return None, None, None, "Unavailable"
    table = [[k1, n1 - k1], [k0, n0 - k0]]
    pooled = (k0 + k1) / (n0 + n1)
    if min(pooled, 1 - pooled) * min(n0, n1) < 5:
        p = stats.fisher_exact(table).pvalue
        method = "Fisher exact · Newcombe CI"
    else:
        p = proportions_ztest([k1, k0], [n1, n0])[1]
        method = "Two-proportion z-test · Newcombe CI"
    low, high = confint_proportions_2indep(k1, n1, k0, n0, method="newcomb", alpha=alpha)
    return float(p), float(low), float(high), method


def quantitative(control, treatment, alpha, seed=42):
    if min(len(control), len(treatment)) < 2:
        return None, None, None, "Unavailable"
    left, right = np.asarray(control, dtype=float), np.asarray(treatment, dtype=float)
    skewed = any(np.ptp(group) > 0 and abs(stats.skew(group)) > 1 for group in (left, right))
    if np.ptp(left) == np.ptp(right) == 0:
        return None, None, None, "Degenerate variance"
    welch = stats.ttest_ind(right, left, equal_var=False)
    p = float(welch.pvalue) if isfinite(welch.pvalue) else None
    if min(len(left), len(right)) < 20 and skewed:
        p = None
    if skewed:
        interval = stats.bootstrap((right, left), lambda a, b, axis: np.mean(a, axis=axis) - np.mean(b, axis=axis),
                                   vectorized=True, n_resamples=999, batch=32, method="percentile",
                                   confidence_level=1-alpha, rng=np.random.default_rng(seed)).confidence_interval
        method = "Welch t-test · percentile bootstrap CI" if p is not None else "Exploratory bootstrap CI"
    else:
        interval = welch.confidence_interval(1-alpha)
        method = "Welch t-test · Welch CI"
    return p, float(interval.low), float(interval.high), method


def srm(counts, weights, alpha=0.01):
    if len(weights) < 2 or len(counts) != len(weights) or not sum(counts) or any(w <= 0 for w in weights):
        return None, "Unavailable", False
    probabilities = np.asarray(weights) / sum(weights)
    expected = probabilities * sum(counts)
    if min(expected) >= 5:
        p = stats.chisquare(counts, expected).pvalue
        method = "Pearson chi-square"
    elif len(counts) == 2:
        p = stats.binomtest(counts[0], sum(counts), probabilities[0]).pvalue
        method = "Exact binomial"
    else:
        draws = np.random.default_rng(42).multinomial(sum(counts), probabilities, size=9999)
        observed = np.sum((counts - expected)**2 / expected)
        p = (1 + np.count_nonzero(np.sum((draws - expected)**2 / expected, axis=1) >= observed - 1e-12)) / 10000
        method = "Monte Carlo multinomial"
    return float(p), method, bool(p < alpha)


def holm(values):
    # Keep unavailable prespecified tests in the family conservatively.
    if not values:
        return []
    adjusted = multipletests([1 if p is None else p for p in values], method="holm")[1]
    return [None if p is None else float(a) for p, a in zip(values, adjusted, strict=True)]


def sample_size(baseline, mde, mode, alpha, power, ratio, daily=None):
    treatment = baseline + (mde if mode == "absolute" else baseline * mde)
    if not 0 < baseline < treatment < 1 or not 0 < alpha < 1 or not alpha < power < 1 or ratio <= 0:
        raise ValueError("Require 0 < baseline < treatment < 1, power above alpha, and positive allocation.")
    effect = abs(proportion_effectsize(treatment, baseline))
    if effect < 1e-6:
        raise ValueError("The requested effect is too small for this approximation.")
    continuous = NormalIndPower().solve_power(effect, alpha=alpha, power=power, ratio=ratio)
    control, treated = ceil(continuous), ceil(continuous * ratio)
    return dict(treatment=treatment, control=control, treated=treated, total=control+treated,
                recruitment_days=ceil((control+treated)/daily) if daily else None)
