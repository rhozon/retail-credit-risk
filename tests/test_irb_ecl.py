"""Capital (Basel IRB retail) and expected credit loss, checked against arithmetic done by hand."""
import math

import numpy as np
import pytest

from crx import ecl, irb

G999 = 3.090232306167813   # standard normal quantile at 0.999
G01 = -2.3263478740408408  # standard normal quantile at 0.01


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def test_irb_qrre_matches_hand_formula():
    pd_, lgd, r = 0.01, 0.80, 0.04
    arg = G01 / math.sqrt(1 - r) + math.sqrt(r / (1 - r)) * G999
    k_hand = lgd * phi(arg) - pd_ * lgd
    assert irb.capital_k(pd_, lgd, "qrre") == pytest.approx(k_hand, rel=1e-9)
    assert irb.risk_weight(pd_, lgd, "qrre") == pytest.approx(12.5 * k_hand, rel=1e-9)


def test_other_retail_correlation_runs_from_016_to_003():
    assert irb.correlation(1e-9, "other") == pytest.approx(0.16, abs=1e-6)
    assert irb.correlation(0.9999, "other") == pytest.approx(0.03, abs=1e-6)
    pd_ = 0.02
    w = (1 - math.exp(-35 * pd_)) / (1 - math.exp(-35))
    assert irb.correlation(pd_, "other") == pytest.approx(0.03 * w + 0.16 * (1 - w), rel=1e-12)
    assert irb.correlation(0.02, "mortgage") == 0.15
    assert irb.correlation(0.02, "qrre") == 0.04


def test_capital_is_zero_at_default_and_rwa_scales_with_ead():
    assert irb.capital_k(1.0, 0.45, "other") == pytest.approx(0.0, abs=1e-12)
    assert irb.rwa(0.03, 0.45, 1000.0, "other") == pytest.approx(1000.0 * irb.risk_weight(0.03, 0.45, "other"))


def test_marginal_pd_from_cumulative_curve():
    cum = np.array([0.1, 0.19, 0.271])
    assert np.allclose(ecl.marginal_from_cumulative(cum), [0.1, 0.09, 0.081])


def test_ecl_stage1_counts_twelve_months_and_stage2_the_whole_life():
    # constant 1% monthly default hazard, 24 months, flat exposure 100, LGD 50%, no discounting
    h = 0.01
    surv = (1 - h) ** np.arange(0, 25)
    marg = surv[:-1] * h
    ead = np.full(24, 100.0)
    e1 = ecl.ecl_amount(marg, ead, 0.5, annual_rate=0.0, horizon=12)
    e2 = ecl.ecl_amount(marg, ead, 0.5, annual_rate=0.0, horizon=None)
    assert e1 == pytest.approx(50 * (1 - 0.99 ** 12), rel=1e-12)
    assert e2 == pytest.approx(50 * (1 - 0.99 ** 24), rel=1e-12)


def test_ecl_discounts_at_effective_monthly_rate():
    marg = np.array([0.0, 0.0, 0.1])
    ead = np.array([100.0, 100.0, 100.0])
    e = ecl.ecl_amount(marg, ead, 1.0, annual_rate=0.12, horizon=None)
    assert e == pytest.approx(10.0 / (1.12 ** (3 / 12)), rel=1e-12)


def test_stage_rules_backstop_relative_and_default():
    stage = ecl.assign_stage(pd_life_now=np.array([0.02, 0.10, 0.02, 0.3]),
                             pd_life_orig=np.array([0.02, 0.03, 0.02, 0.1]),
                             dpd=np.array([0, 0, 35, 95]), multiple=2.0)
    assert stage.tolist() == [1, 2, 2, 3]


def test_stage3_floor_raises_provision():
    out = ecl.stage3_provision(lgd_model=np.array([0.2, 0.9]), ead=np.array([100.0, 100.0]),
                               floor=np.array([0.5, 0.5]))
    assert out.tolist() == [50.0, 90.0]
