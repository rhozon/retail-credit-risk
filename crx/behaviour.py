"""Module 5 and part of 7 and 10 on the Taiwan card book (30,000 accounts, April-September 2005).

Behaviour score from how the account was used (limit, use of the limit, arrears, payments), never sex,
age, marital status or education; a Markov chain between arrears buckets; credit conversion factor of
the undrawn limit; and a fairness check of the decision by sex and age group.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import markov, metrics

PAY = ["pay_6", "pay_5", "pay_4", "pay_3", "pay_2", "pay_0"]          # April ... September
BILL = [f"bill_amt{i}" for i in range(6, 0, -1)]
PAYAMT = [f"pay_amt{i}" for i in range(6, 0, -1)]
STATES = ["current", "1-2 months late", "3+ months late"]
FEATURES = ["limit_k", "util_now", "util_avg", "max_late", "n_late", "status_now", "pay_ratio", "bill_trend"]


def to_state(pay):
    """0 current (paid in full, revolving or no use), 1 one or two months late, 2 three or more (default)."""
    p = np.asarray(pay)
    return np.where(p >= 3, 2, np.where(p >= 1, 1, 0))


def features(t: pd.DataFrame) -> pd.DataFrame:
    lim = t["limit_bal"].astype(float)
    bills = t[BILL].to_numpy(float)
    pays = t[PAYAMT].to_numpy(float)
    late = np.clip(t[PAY].to_numpy(float), 0, None)
    f = pd.DataFrame(index=t.index)
    f["limit_k"] = lim / 1000
    f["util_now"] = np.clip(bills[:, -1] / lim, -0.5, 2)
    f["util_avg"] = np.clip(bills.mean(1) / lim, -0.5, 2)
    f["max_late"] = late.max(1)
    f["n_late"] = (late > 0).sum(1)
    f["status_now"] = late[:, -1]
    f["pay_ratio"] = np.clip(pays[:, -3:].sum(1) / np.maximum(bills[:, -4:-1].sum(1), 1), 0, 2)
    f["bill_trend"] = np.clip((bills[:, -1] - bills[:, 0]) / lim, -2, 2)
    return f


def ccf(ead, balance_ref, limit):
    """Credit conversion factor: share of the limit undrawn at the reference date drawn by default."""
    ead, b, lim = (np.asarray(a, float) for a in (ead, balance_ref, limit))
    head = lim - b
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(head > 0, (ead - b) / head, np.nan)


def impact_ratio(approved, group, ref) -> dict:
    """Approval rate of each group over the approval rate of the reference group."""
    a = pd.Series(np.asarray(approved, float)).groupby(np.asarray(group)).mean()
    return {str(k): float(v / a[ref]) for k, v in a.items()}


def run(work: Path, out: Path) -> dict:
    t = pd.read_parquet(work / "taiwan.parquet")
    f = features(t)
    y = t["default"].to_numpy()
    tr, te = train_test_split(np.arange(len(t)), test_size=0.3, random_state=21, stratify=y)
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    model.fit(f.iloc[tr], y[tr])
    pd_all = model.predict_proba(f)[:, 1]
    coef = dict(zip(FEATURES, model[-1].coef_[0].round(4).tolist()))
    res = {"n": int(len(t)), "default_rate": float(y.mean()), "coef_standardised": coef,
           "test": {"auc": metrics.auc(y[te], pd_all[te]), "ks": metrics.ks(y[te], pd_all[te]),
                    "brier": metrics.brier(y[te], pd_all[te]),
                    "hl": metrics.hosmer_lemeshow(y[te], pd_all[te])}}

    # Markov chain between arrears buckets, five monthly transitions per account
    seq = to_state(t[PAY].to_numpy())
    P = markov.estimate(seq, n_states=3, absorbing=2)
    res["markov"] = {"states": STATES, "P": P.round(5).tolist(),
                     "n_transitions": int(seq[:, :-1].size)}
    curves = {STATES[s]: markov.cumulative_default(P, s, 60, 2) for s in (0, 1)}
    res["markov"]["cum_pd"] = {k: v.round(5).tolist() for k, v in curves.items()}
    obs = pd.Series(y).groupby(seq[:, -1]).mean()
    res["markov"]["one_month_to_default_vs_default_next_month"] = [
        {"state": STATES[s], "markov_1m": float(P[s, 2]), "default_next_month": float(obs.get(s, np.nan)),
         "accounts": int((seq[:, -1] == s).sum())} for s in range(3)]

    # credit conversion factor of the undrawn limit, April to September
    b0, b1, lim = t["bill_amt6"].to_numpy(float), t["bill_amt1"].to_numpy(float), t["limit_bal"].to_numpy(float)
    c = ccf(b1, b0, lim)
    ok = np.isfinite(c)
    cc = {}
    for lab, m in (("defaulters", y == 1), ("others", y == 0)):
        v = np.clip(c[ok & m], -1, 1)
        cc[lab] = {"n": int(len(v)), "mean": float(np.mean(v)), "median": float(np.median(v)),
                   "share_drawing": float(np.mean(v > 0))}
    ccf_def = float(np.clip(np.mean(np.clip(c[ok & (y == 1)], 0, 1)), 0, 1))
    cc["ccf_used"] = ccf_def
    res["ccf"] = cc

    # fairness of a decision on the behaviour score (decline the riskiest 20%), outside the model
    cut = np.quantile(pd_all[te], 0.80)
    appr = pd_all[te] < cut
    sex = np.where(t["sex"].to_numpy()[te] == 1, "male", "female")
    ageb = pd.cut(t["age"].to_numpy()[te], [0, 29, 44, 59, 120], labels=["21-29", "30-44", "45-59", "60+"]).astype(str)
    yt = y[te]
    fair = {"decline_share": 0.20,
            "approval_by_sex": pd.Series(appr).groupby(sex).mean().round(4).to_dict(),
            "impact_ratio_sex": impact_ratio(appr, sex, "male"),
            "approval_by_age": pd.Series(appr).groupby(ageb).mean().round(4).to_dict(),
            "impact_ratio_age": impact_ratio(appr, ageb, "30-44"),
            "good_approved_by_sex": pd.Series(appr[yt == 0]).groupby(sex[yt == 0]).mean().round(4).to_dict(),
            "good_approved_by_age": pd.Series(appr[yt == 0]).groupby(ageb[yt == 0]).mean().round(4).to_dict(),
            "default_rate_by_sex": pd.Series(yt).groupby(sex).mean().round(4).to_dict(),
            "default_rate_by_age": pd.Series(yt).groupby(ageb).mean().round(4).to_dict(),
            "calibration_by_sex": {g: {"pred": float(pd_all[te][sex == g].mean()), "obs": float(yt[sex == g].mean())}
                                   for g in ("male", "female")}}
    res["fairness"] = fair

    scored = pd.DataFrame({"id": t["id"], "pd_beh": pd_all, "state_orig": seq[:, 0], "state_now": seq[:, -1],
                           "balance": np.clip(b1, 0, None), "limit": lim, "default": y,
                           "pay_now": t["pay_0"].to_numpy()})
    scored.to_parquet(work / "taiwan_scored.parquet", index=False)
    (out / "behaviour.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
