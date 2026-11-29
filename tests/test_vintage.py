"""Vintage curves and arrears transitions in SQL (DuckDB), checked against hand counts and Python."""
import numpy as np
import pandas as pd
import pytest

from crx import behaviour, markov, vintage


def test_taiwan_transitions_in_sql_match_python(tmp_path):
    rng = np.random.default_rng(3)
    cols = ["pay_6", "pay_5", "pay_4", "pay_3", "pay_2", "pay_0"]
    t = pd.DataFrame(rng.choice([-2, -1, 0, 1, 2, 3, 4], size=(200, 6), p=[.2, .2, .3, .1, .1, .05, .05]), columns=cols)
    t["id"] = range(len(t))
    p = tmp_path / "taiwan.parquet"
    t.to_parquet(p, index=False)
    counts = vintage.transitions_taiwan(p)
    P_sql = vintage.matrix_from_counts(counts, n_states=3, absorbing=2)
    P_py = markov.estimate(behaviour.to_state(t[cols].to_numpy()), n_states=3, absorbing=2)
    assert np.allclose(P_sql, P_py)
    assert counts["n"].sum() == 200 * 5


def test_sba_vintage_curve_counts_charge_offs_by_age(tmp_path):
    d = pd.DataFrame({
        "fy": [2010] * 4, "approval": pd.to_datetime(["2010-01-15"] * 4), "status": ["CHGOFF", "CHGOFF", "PIF", "EXEMPT"],
        "co_date": pd.to_datetime(["2011-01-20", "2013-01-20", None, None]), "pif_date": pd.to_datetime([None, None, "2012-01-15", None]),
        "asof": pd.to_datetime(["2026-09-30"] * 4), "gross": [10000.0] * 4, "co_amount": [8000.0, 5000.0, 0.0, 0.0],
        "revolver": [0] * 4, "term": [120.0] * 4})
    p = tmp_path / "sba.parquet"
    d.to_parquet(p, index=False)
    v = vintage.vintage_sba(p).set_index("mob")
    assert v.loc[6, "cum_co_count"] == 0.0
    assert v.loc[12, "cum_co_count"] == pytest.approx(0.25)     # charged off in month 12
    assert v.loc[36, "cum_co_count"] == pytest.approx(0.50)
    assert v.loc[36, "cum_loss_rate"] == pytest.approx(13000 / 40000)


def test_lc_bad_rate_by_vintage_and_fico_band(tmp_path):
    d = pd.DataFrame({"issue": pd.to_datetime(["2015-01-01", "2015-02-01", "2015-03-01", "2015-04-01"]),
                      "fico_n": [670.0, 675.0, 770.0, 700.0], "default": [1, 0, 0, 1]})
    p = tmp_path / "lc.parquet"
    d.to_parquet(p, index=False)
    v = vintage.vintage_lc(p).set_index(["quarter", "fico_band"])
    assert v.loc[(pd.Timestamp("2015-01-01"), "below 680"), "bad_rate"] == pytest.approx(0.5)
    assert v.loc[(pd.Timestamp("2015-01-01"), "760 and above"), "n"] == 1
    assert v.loc[(pd.Timestamp("2015-04-01"), "680-719"), "bad_rate"] == 1.0


def test_book_flow_weights_states_by_balance():
    from crx import checks
    P = np.array([[0.9, 0.1, 0.0], [0.3, 0.5, 0.2], [0.0, 0.0, 1.0]])
    one = {s: markov.cumulative_default(P, s, 12, 2)[-1] for s in (0, 1)}
    f = checks.book_flow_12m(P, [0, 1, 2], [300.0, 100.0, 999.0])
    assert f == pytest.approx((300 * one[0] + 100 * one[1]) / 400)
