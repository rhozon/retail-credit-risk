"""Module 4: reject inference with a known truth (the design of Crook and Banasik, 2004).

All Lending Club loans were approved, so the outcome of every loan is known. An "old score" trained on
2007-2012 loans declines the riskiest 30% of the 2013 and 2014 applicants (with some overrides, as in
practice). A new model is then built on the 2013 applicants it approved, with each reject inference
method, and judged on the 2014 applicants, where the outcome of the declined ones is known.
"""
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from . import metrics

REJECT_SHARE = 0.30
OVERRIDE_SD = 0.5   # noise on the old score's log-odds: approvals and declines against the score


def design(d: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame(index=d.index)
    X["fico"] = (d["fico_n"] - 700) / 30
    X["dti"] = np.clip(d["dti_n"], 0, 60) / 10
    X["log_rev"] = np.log(np.clip(d["revenue"], 5000, None)) - 11
    X["log_amt"] = np.log(d["loan_amnt"]) - 9.5
    for p in ("credit_card", "debt_consolidation", "home_improvement", "small_business", "other"):
        X["p_" + p] = (d["purpose"].astype(str) == p).astype(float)
    return X


def old_design(d: pd.DataFrame) -> pd.DataFrame:
    X = design(d)[["fico", "dti", "log_rev"]].copy()
    X["rent"] = (d["home"].astype(str) == "RENT").astype(float)
    return X


def fit(X, y, w=None):
    return LogisticRegression(C=1e4, max_iter=3000).fit(X, y, sample_weight=w)


def selection(d_old, apps, seed=21):
    """Approve the applicants whose old-score log-odds plus noise fall below the 70th percentile."""
    old = fit(old_design(d_old), d_old["default"])
    z = old.decision_function(old_design(apps))
    rng = np.random.default_rng(seed)
    zn = z + rng.normal(0, OVERRIDE_SD, len(z))
    cut = np.quantile(zn, 1 - REJECT_SHARE)
    return (zn < cut), old


def parcel(p_rej, factor=1.0, seed=5):
    rng = np.random.default_rng(seed)
    return (rng.random(len(p_rej)) < np.clip(p_rej * factor, 0, 1)).astype(int)


def run(work: Path, out: Path, rdir: Path) -> dict:
    d = pd.read_parquet(work / "lc.parquet")
    d_old = d[d.year <= 2012]
    a13, a14 = d[d.year == 2013].copy(), d[d.year == 2014].copy()
    acc13, old = selection(d_old, a13, seed=21)
    acc14, _ = selection(d_old, a14, seed=22)
    X13, X14 = design(a13), design(a14)
    y13, y14 = a13["default"].to_numpy(), a14["default"].to_numpy()
    rej14 = ~acc14

    preds = {}
    m_ign = fit(X13[acc13], y13[acc13])
    preds["ignore rejects"] = m_ign.predict_proba(X14)[:, 1]
    # augmentation: weight approved applicants by the inverse of their chance of approval
    acc_model = fit(old_design(a13), acc13.astype(int))
    pa = np.clip(acc_model.predict_proba(old_design(a13))[:, 1], 0.05, 1)
    preds["augmentation"] = fit(X13[acc13], y13[acc13], 1 / pa[acc13]).predict_proba(X14)[:, 1]
    # parcelling: rejects labelled at random with the approved model's PD, raised by 50%
    p_rej = m_ign.predict_proba(X13[~acc13])[:, 1]
    Xp = pd.concat([X13[acc13], X13[~acc13]])
    preds["parcelling"] = fit(Xp, np.r_[y13[acc13], parcel(p_rej, 1.5)]).predict_proba(X14)[:, 1]
    # fuzzy augmentation: every reject twice, bad with weight p and good with weight 1 - p
    Xf = pd.concat([X13[acc13], X13[~acc13], X13[~acc13]])
    yf = np.r_[y13[acc13], np.ones(len(p_rej)), np.zeros(len(p_rej))]
    wf = np.r_[np.ones(acc13.sum()), p_rej, 1 - p_rej]
    preds["fuzzy augmentation"] = fit(Xf, yf, wf).predict_proba(X14)[:, 1]
    # Heckman bivariate probit with sample selection, in R (sampleSelection)
    tmp = work / "reject"
    tmp.mkdir(exist_ok=True)
    s13 = a13.sample(n=min(60000, len(a13)), random_state=1).index
    pd.concat([X13.loc[s13], old_design(a13).loc[s13, ["rent"]]], axis=1).assign(
        accepted=acc13[a13.index.get_indexer(s13)].astype(int), default=a13.loc[s13, "default"].to_numpy()
    ).to_parquet(tmp / "train.parquet", index=False)
    X14.to_parquet(tmp / "score.parquet", index=False)
    heck = None
    try:
        subprocess.run(["Rscript", str(rdir / "heckman.R"), str(tmp)], check=True, capture_output=True, timeout=3600)
        preds["Heckman selection"] = pd.read_parquet(tmp / "heckman_pd.parquet")["pd"].to_numpy()
        heck = json.loads((tmp / "heckman.json").read_text())
    except Exception as e:  # report, do not hide
        heck = {"error": str(e)[:300]}
    # the upper bound: the same model with the true outcome of every 2013 applicant
    preds["all outcomes known (benchmark)"] = fit(X13, y13).predict_proba(X14)[:, 1]

    res = {"reject_share": REJECT_SHARE, "override_sd": OVERRIDE_SD,
           "n_2013": int(len(a13)), "n_2014": int(len(a14)),
           "bad_rate_approved_2014": float(y14[acc14].mean()), "bad_rate_rejected_2014": float(y14[rej14].mean()),
           "bad_rate_all_2014": float(y14.mean()), "heckman": heck, "methods": []}
    for k, p in preds.items():
        res["methods"].append({"method": k, "pd_rejected": float(p[rej14].mean()),
                               "bias_rejected_pp": 100 * float(p[rej14].mean() - y14[rej14].mean()),
                               "pd_all": float(p.mean()), "bias_all_pp": 100 * float(p.mean() - y14.mean()),
                               "auc_rejected": metrics.auc(y14[rej14], p[rej14]),
                               "auc_all": metrics.auc(y14, p)})
    (out / "reject.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
