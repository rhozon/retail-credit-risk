"""Weight of evidence, reason codes and the profit of a cut-off."""
import numpy as np
import pandas as pd
import pytest

from crx import scoring


def test_woe_follows_scorecard_package_sign_convention():
    # scorecard (R) uses woe = ln( (bad_i/bad) / (good_i/good) ): positive = riskier than average
    x = np.array([1, 1, 1, 1, 5, 5, 5, 5])
    y = np.array([1, 1, 1, 0, 0, 0, 0, 1])
    t = scoring.woe_table(pd.Series(x), y, breaks=[3.0])
    bad, good = 4, 4
    assert t["woe"].iloc[0] == pytest.approx(np.log((3 / bad) / (1 / good)))
    assert t["woe"].iloc[1] == pytest.approx(np.log((1 / bad) / (3 / good)))
    iv = sum(((b / bad) - (g / good)) * np.log((b / bad) / (g / good)) for b, g in [(3, 1), (1, 3)])
    assert t["bin_iv"].sum() == pytest.approx(iv)


def test_reason_codes_are_the_largest_point_gaps():
    pts = pd.DataFrame({"fico": [10, 27], "dti": [-4, 5], "revenue": [14, -8]})
    best = {"fico": 27, "dti": 5, "revenue": 14}
    codes = scoring.reason_codes(pts, best, k=2)
    assert codes[0] == ["fico", "dti"]       # lost 17 and 9 points
    assert codes[1] == ["revenue", "fico"]   # lost 22, then 0 ties broken by order


def test_profit_of_cutoff_counts_approved_only():
    pd_ = np.array([0.05, 0.10, 0.30, 0.60])
    y = np.array([0, 1, 0, 1])
    # approve PD below 0.2 -> first two: one good (+1) one bad (-4)
    assert scoring.realised_profit(pd_, y, cut=0.2, gain=1.0, loss=4.0) == pytest.approx(-3.0)
    curve = scoring.profit_curve(pd_, y, gain=1.0, loss=4.0, grid=np.array([0.0, 0.07, 0.2, 1.01]))
    assert curve["profit"].tolist() == [0.0, 1.0, -3.0, -6.0]
    assert curve["approval"].tolist() == [0.0, 0.25, 0.5, 1.0]


def test_ccf_and_impact_ratio():
    from crx import behaviour
    c = behaviour.ccf(ead=[80.0, 50.0, 10.0], balance_ref=[40.0, 50.0, 100.0], limit=[100.0, 100.0, 100.0])
    assert c[0] == pytest.approx(40 / 60) and c[1] == 0.0 and np.isnan(c[2])
    ir = behaviour.impact_ratio([1, 1, 0, 1, 0, 0], ["a", "a", "a", "b", "b", "b"], "a")
    assert ir["a"] == 1.0 and ir["b"] == pytest.approx(0.5)
    assert behaviour.to_state([-2, -1, 0, 1, 2, 3, 8]).tolist() == [0, 0, 0, 1, 1, 2, 2]
