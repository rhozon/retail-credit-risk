"""Scorecard scaling, discrimination and calibration tests, PSI and the Markov chain of arrears."""
import math

import numpy as np
import pytest

from crx import markov, metrics


def test_points_scale_pdo20_600_at_50_to_1():
    assert metrics.points_from_pd(1 / 51) == pytest.approx(600.0, abs=1e-9)  # odds good:bad 50:1
    assert metrics.points_from_pd(1 / 101) == pytest.approx(600 + 20 * math.log2(100 / 50), abs=1e-9)
    p = np.array([0.02, 0.1, 0.3])
    assert np.allclose(metrics.pd_from_points(metrics.points_from_pd(p)), p)


def test_psi_textbook_example():
    e = np.array([0.25, 0.25, 0.25, 0.25])
    a = np.array([0.10, 0.20, 0.30, 0.40])
    hand = sum((ai - ei) * math.log(ai / ei) for ai, ei in zip(a, e))
    assert metrics.psi_from_shares(e, a) == pytest.approx(hand, rel=1e-12)
    assert hand == pytest.approx(0.2282, abs=1e-4)


def test_auc_ks_and_gini_on_a_tiny_case():
    y = np.array([0, 0, 1, 1, 0, 1])
    s = np.array([0.1, 0.4, 0.35, 0.8, 0.2, 0.9])
    # pairs (bad, good): bads 0.35,0.8,0.9 ; goods 0.1,0.4,0.2 -> 8 of 9 pairs ordered
    assert metrics.auc(y, s) == pytest.approx(8 / 9)
    assert metrics.gini(y, s) == pytest.approx(2 * 8 / 9 - 1)
    assert metrics.ks(y, s) == pytest.approx(2 / 3)


def test_delong_variance_matches_explicit_placements():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 60)
    s1 = y * 0.8 + rng.normal(0, 1, 60)
    s2 = y * 0.3 + rng.normal(0, 1, 60)
    res = metrics.delong_test(y, s1, s2)
    pos, neg = s1[y == 1], s1[y == 0]
    psi = (pos[:, None] > neg[None, :]) + 0.5 * (pos[:, None] == neg[None, :])
    v10, v01 = psi.mean(1), psi.mean(0)
    var1 = v10.var(ddof=1) / len(pos) + v01.var(ddof=1) / len(neg)
    assert res["auc1"] == pytest.approx(psi.mean())
    assert res["var1"] == pytest.approx(var1, rel=1e-10)
    same = metrics.delong_test(y, s1, s1)
    assert same["p"] == pytest.approx(1.0)


def test_calibration_tests():
    # 100 accounts at PD 5% with 5 defaults: nothing to reject
    assert metrics.binomial_pvalue(100, 5, 0.05) > 0.4
    assert metrics.jeffreys_pvalue(100, 5, 0.05) > 0.3
    # 100 accounts at PD 1% with 8 defaults: PD too low
    assert metrics.binomial_pvalue(100, 8, 0.01) < 0.001
    y = np.r_[np.ones(5), np.zeros(95)]
    p = np.full(100, 0.05)
    assert abs(metrics.spiegelhalter_z(y, p)) < 1e-9


def test_markov_rows_sum_to_one_and_absorb():
    seq = np.array([[0, 0, 1, 2, 3], [0, 1, 0, 0, 0], [1, 2, 3, 3, 3], [0, 0, 0, 0, 1]])
    P = markov.estimate(seq, n_states=4, absorbing=3)
    assert np.allclose(P.sum(1), 1.0)
    assert P[3, 3] == 1.0
    assert P[2, 3] == pytest.approx(1.0)  # every 2 went to 3
    cum = markov.cumulative_default(P, start=0, months=12, default_state=3)
    assert np.all(np.diff(cum) >= -1e-12) and 0 < cum[-1] <= 1
    assert cum[0] == pytest.approx(np.linalg.matrix_power(P, 1)[0, 3])
