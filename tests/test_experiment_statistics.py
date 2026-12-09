from math import asin, ceil, sqrt

import pytest
from scipy import stats

from analytics.experiment_statistics import binary, holm, quantitative, sample_size, srm
from analytics.experiments import Metric, analyze_comparison


def test_two_proportions_and_newcombe_interval():
    control, treatment = [1]*50 + [0]*50, [1]*60 + [0]*40
    p, low, high, method = binary(control, treatment, .05)
    assert p == pytest.approx(2*stats.norm.sf(.1 / sqrt(.55*.45*.02)))
    assert (low, high) == pytest.approx((-.037040, .233201), abs=.002)
    assert method.startswith("Two-proportion")
    row = analyze_comparison(Metric("x", "Conversion"), "a", "b", {
        "a": [{"x": v} for v in control], "b": [{"x": v} for v in treatment],
    }, .05)
    assert row["effect"] == pytest.approx(.1)
    assert row["uplift"] == pytest.approx(.2)


def test_small_and_empty_groups_and_zero_control():
    p, low, high, method = binary([0]*4, [1]*4, .05)
    assert p == pytest.approx(2/70)
    assert 0 < low <= high <= 1 and method.startswith("Fisher")
    assert binary([], [1], .05)[:3] == (None, None, None)
    row = analyze_comparison(Metric("x", "Conversion"), "a", "b", {"a": [{"x": 0}], "b": [{"x": 1}]}, .05)
    assert row["effect"] == 1 and row["uplift"] is None


def test_welch_and_deterministic_bootstrap():
    p, low, high, method = quantitative([1, 2, 3, 4, 5], [2, 3, 4, 5, 6], .05)
    assert p == pytest.approx(2*stats.t.sf(1, 8))
    assert (low, high) == pytest.approx((1 - stats.t.ppf(.975, 8), 1 + stats.t.ppf(.975, 8)))
    left, right = [0]*22 + [1, 14], [0]*22 + [3, 90]
    first = quantitative(left, right, .05)
    assert first == quantitative(left, right, .05) and "bootstrap" in first[-1]
    assert quantitative([0]*4, [1]*4, .05)[0] is None


def test_srm_expected_ratio_and_holm():
    assert srm([25, 75], [.25, .75]) == (1, "Pearson chi-square", False)
    assert srm([25, 75], [.5, .5])[2]
    assert srm([0, 4], [.5, .5]) == (.125, "Exact binomial", False)
    assert srm([40, 60], [])[0] is None
    assert holm([.01, .04, .03]) == pytest.approx([.03, .06, .06])
    assert holm([.01, None]) == [.02, None]


def test_power_and_unequal_allocation():
    baseline, alternative = .10, .12
    h = 2*(asin(sqrt(alternative)) - asin(sqrt(baseline)))
    independent = ceil(2*((stats.norm.ppf(.975) + stats.norm.ppf(.8))/h)**2)
    balanced = sample_size(baseline, .02, "absolute", .05, .8, 1)
    assert balanced["control"] == balanced["treated"] == independent == 3835
    unequal = sample_size(baseline, .20, "relative", .05, .8, 2, 250)
    assert unequal["treated"] >= 2*unequal["control"] - 1
    assert unequal["recruitment_days"] == ceil(unequal["total"]/250)
    assert balanced["recruitment_days"] is None
    with pytest.raises(ValueError):
        sample_size(.95, .10, "absolute", .05, .8, 1)
