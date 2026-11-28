"""Modules 2 and 3: the R scorecard (champion) against a monotonic LightGBM (challenger), out of time.

Lending Club loans issued 2007-2013 train both models; 2014 recalibrates them and sets the cut-off;
2015-2016 is the test. Later vintages are kept for the stability report only: the source holds loans
with a final status, so loans issued in 2017-2018 that are still running are missing.
"""
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from . import metrics, scoring

NUM = ["fico_n", "dti_n", "revenue", "loan_amnt", "emp_years"]
CAT = ["purpose", "home", "addr_state"]
MONO = {"fico_n": -1, "dti_n": 1, "revenue": -1, "loan_amnt": 1, "emp_years": 0}
GAIN, LOSS = 1.0, 4.0   # profit of a good loan and loss on a bad one, in units of the profit of a good


def load(work: Path) -> pd.DataFrame:
    d = pd.read_parquet(work / "lc.parquet")
    p = pd.read_parquet(work / "lc_scorecard_pred.parquet", columns=["id", "pd_sc", "pd_sc_all", "points"])
    d = d.merge(p, on="id", how="inner")
    for c in CAT:
        d[c] = d[c].astype("category")
    return d


def split(d: pd.DataFrame):
    return d[d.year <= 2013], d[d.year == 2014], d[d.year.isin([2015, 2016])]


def fit_gbm(tr: pd.DataFrame, seed: int = 21) -> lgb.Booster:
    X = tr[NUM + CAT]
    ds = lgb.Dataset(X, tr["default"], categorical_feature=CAT, free_raw_data=False)
    params = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 300,
              "feature_fraction": 0.9, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 5.0,
              "monotone_constraints": [MONO[c] for c in NUM] + [0] * len(CAT), "monotone_constraints_method": "advanced",
              "cat_smooth": 50, "seed": seed, "verbose": -1, "num_threads": 4}
    return lgb.train(params, ds, num_boost_round=400)


def platt(pd_val, y_val):
    lr = LogisticRegression(C=1e6)
    z = np.log(pd_val / (1 - pd_val)).reshape(-1, 1)
    lr.fit(z, y_val)
    return lambda p: lr.predict_proba(np.log(np.clip(p, 1e-9, 1 - 1e-9) / (1 - np.clip(p, 1e-9, 1 - 1e-9))).reshape(-1, 1))[:, 1]


def card_points(bins: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    """Points per variable from the exported scorecard table (numeric breaks and category groups)."""
    out = {}
    for v, b in bins.groupby("variable", sort=False):
        if v in NUM:
            br = pd.to_numeric(b["breaks"], errors="coerce").to_numpy()[:-1]
            out[v] = b["points"].to_numpy()[np.searchsorted(br, d[v].to_numpy(float), side="right")]
        else:
            m = {}
            for lab, p in zip(b["bin"], b["points"]):
                for cat in str(lab).split("%,%"):
                    m[cat] = p
            out[v] = d[v].astype(str).map(m).fillna(b["points"].min()).to_numpy()
    return pd.DataFrame(out, index=d.index)


def export_model(bins: pd.DataFrame, va: pd.DataFrame, cut: float, out: Path) -> dict:
    """The scorecard as a table for the API and the page: points per bin, and PD from points
    (logistic recalibration on the 2014 vintage)."""
    rj = json.loads((out / "scorecard_r.json").read_text())
    lr = LogisticRegression(C=1e6).fit(va[["points"]].to_numpy(float), va["default"])
    spec = {}
    for v, b in bins.groupby("variable", sort=False):
        if v in NUM:
            spec[v] = {"kind": "numeric", "breaks": pd.to_numeric(b["breaks"], errors="coerce").to_numpy()[:-1].tolist(),
                       "points": b["points"].astype(int).tolist(), "best": int(b["points"].max())}
        else:
            m = {cat: int(p) for lab, p in zip(b["bin"], b["points"]) for cat in str(lab).split("%,%")}
            spec[v] = {"kind": "categorical", "points": m, "unseen": int(b["points"].min()), "best": int(b["points"].max())}
    model = {"base_points": int(rj["base_points"]), "variables": spec, "cut": cut,
             "platt": {"a": float(lr.intercept_[0]), "b": float(lr.coef_[0][0])},
             "scaling": {"pdo": metrics.PDO, "points": metrics.BASE_POINTS, "odds": metrics.BASE_ODDS}}
    (out / "scorecard_model.json").write_text(json.dumps(model, indent=1), encoding="utf-8")
    return model


def boot_diff(y, a, b, fn, n=100, size=150_000, seed=1):
    rng = np.random.default_rng(seed)
    y, a, b = np.asarray(y), np.asarray(a), np.asarray(b)
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(y), min(size, len(y)))
        vals.append(fn(y[i], a[i]) - fn(y[i], b[i]))
    return [float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))]


def roc_points(y, s, n=60):
    y = np.asarray(y).astype(bool)
    o = np.argsort(-np.asarray(s))
    tp = np.cumsum(y[o]) / y.sum()
    fp = np.cumsum(~y[o]) / (~y).sum()
    i = np.unique(np.linspace(0, len(o) - 1, n).astype(int))
    return {"fpr": np.r_[0, fp[i]].round(4).tolist(), "tpr": np.r_[0, tp[i]].round(4).tolist()}


def run(work: Path, out: Path) -> dict:
    d = load(work)
    bins = pd.read_csv(out / "scorecard_bins.csv")
    tr, va, te = split(d)

    # parity of the weight of evidence: Python on the R breaks against the R table
    parity = {}
    for v in [c for c in bins.variable.unique() if c in NUM]:
        b = bins[bins.variable == v]
        br = pd.to_numeric(b["breaks"], errors="coerce").to_numpy()[:-1]
        t = scoring.woe_table(tr[v], tr["default"].to_numpy(), br)
        parity[v] = float(np.max(np.abs(t["woe"].to_numpy() - b["woe"].to_numpy())))
    try:
        from optbinning import OptimalBinning
        ob = OptimalBinning(name="fico_n", dtype="numerical", monotonic_trend="descending", max_n_bins=8)
        ob.fit(tr["fico_n"].to_numpy(), tr["default"].to_numpy())
        ob_iv = float(ob.binning_table.build()["IV"].iloc[-1])
    except Exception:  # optbinning is optional
        ob_iv = None

    gbm = fit_gbm(tr)
    gbm.save_model(str(work / "gbm.txt"))
    for part in (va, te):
        part.loc[:, "pd_gbm_raw"] = gbm.predict(part[NUM + CAT])
    cal_sc = platt(va["pd_sc"].to_numpy(), va["default"].to_numpy())
    iso = IsotonicRegression(out_of_bounds="clip", y_min=1e-4, y_max=1 - 1e-4).fit(va["pd_gbm_raw"], va["default"])
    for part in (va, te):
        part.loc[:, "pd_sc_cal"] = cal_sc(part["pd_sc"].to_numpy())
        part.loc[:, "pd_gbm"] = iso.predict(part["pd_gbm_raw"])

    y = te["default"].to_numpy()
    res = {"n": {"train": int(len(tr)), "valid": int(len(va)), "test": int(len(te))},
           "bad_rate": {"train": float(tr["default"].mean()), "valid": float(va["default"].mean()),
                        "test": float(te["default"].mean())},
           "woe_parity_max_abs": parity, "optbinning_fico_iv": ob_iv}
    models = {"scorecard": te["pd_sc_cal"].to_numpy(), "gbm": te["pd_gbm"].to_numpy()}
    res["test"] = {k: {"auc": metrics.auc(y, p), "gini": metrics.gini(y, p), "ks": metrics.ks(y, p),
                       "brier": metrics.brier(y, p), "mean_pd": float(p.mean()),
                       "hl": metrics.hosmer_lemeshow(y, p), "spiegelhalter_z": metrics.spiegelhalter_z(y, p)}
                   for k, p in models.items()}
    res["test"]["gbm_raw_auc"] = metrics.auc(y, te["pd_gbm_raw"].to_numpy())
    ok = te["pd_sc_all"].notna().to_numpy()   # states never seen in training get no weight of evidence
    res["test"]["scorecard_all_vars_auc"] = metrics.auc(y[ok], te["pd_sc_all"].to_numpy()[ok])
    res["test"]["scorecard_all_vars_n"] = int(ok.sum())
    res["delong_all_vars"] = metrics.delong_test(y[ok], models["gbm"][ok], te["pd_sc_all"].to_numpy()[ok])
    res["delong"] = metrics.delong_test(y, models["gbm"], models["scorecard"])
    res["ks_diff_ci"] = boot_diff(y, models["gbm"], models["scorecard"], metrics.ks)
    res["brier_diff_ci"] = boot_diff(y, models["gbm"], models["scorecard"], metrics.brier)
    res["roc"] = {k: roc_points(y, p) for k, p in models.items()}

    # calibration by score band (scorecard) and by decile of PD (both)
    edges = np.arange(480, 640, 20)
    res["calibration_sc_bands"] = metrics.calibration_table(y, models["scorecard"], te["points"].to_numpy(), edges)
    res["calibration_deciles"] = {}
    for k, p in models.items():
        q = pd.qcut(p, 10, labels=False, duplicates="drop")
        g = pd.DataFrame({"q": q, "y": y, "p": p}).groupby("q").agg(pred=("p", "mean"), obs=("y", "mean"))
        res["calibration_deciles"][k] = {"pred": g["pred"].round(4).tolist(), "obs": g["obs"].round(4).tolist()}

    # economic value: cut-off chosen on 2014 by realised profit, applied unchanged to 2015-2016
    grid = np.linspace(0.02, 0.6, 117)
    econ = {}
    for k, col in (("scorecard", "pd_sc_cal"), ("gbm", "pd_gbm")):
        cv = scoring.profit_curve(va[col].to_numpy(), va["default"].to_numpy(), GAIN, LOSS, grid)
        cut = float(cv.loc[cv.profit.idxmax(), "cut"])
        ct = scoring.profit_curve(te[col].to_numpy(), y, GAIN, LOSS, np.array([cut, 1.01]))
        econ[k] = {"cut": cut, "profit": float(ct.profit.iloc[0]), "approval": float(ct.approval.iloc[0]),
                   "bad_rate": float(ct.bad_rate.iloc[0]), "profit_approve_all": float(ct.profit.iloc[1])}
    econ["gain"], econ["loss"] = GAIN, LOSS
    econ["gbm_gain_pct"] = 100 * (econ["gbm"]["profit"] / econ["scorecard"]["profit"] - 1)
    res["economic"] = econ

    # score distribution of the test set by point, for the cut-off app
    pts = te["points"].round().astype(int)
    h = pd.DataFrame({"p": pts, "y": y}).groupby("p")["y"].agg(["size", "sum"])
    res["points_hist"] = {"points": h.index.tolist(), "n": h["size"].tolist(), "bads": h["sum"].astype(int).tolist()}

    # reason codes: scorecard points lost against SHAP contributions of the GBM, on declined applicants
    cp = card_points(bins, te)
    best = {v: bins[bins.variable == v]["points"].max() for v in cp.columns}
    declined = te.index[te["pd_sc_cal"] >= econ["scorecard"]["cut"]]
    rng = np.random.default_rng(3)
    sample = rng.choice(declined, size=min(20000, len(declined)), replace=False)
    rc_sc = scoring.reason_codes(cp.loc[sample], best, k=3)
    shap = gbm.predict(te.loc[sample, NUM + CAT], pred_contrib=True)[:, :-1]
    feats = NUM + CAT
    top_g = [[feats[j] for j in np.argsort(-row, kind="stable")[:3]] for row in shap]
    res["reasons"] = {"n_declined_sampled": int(len(sample)),
                      "same_first_reason": float(np.mean([a[0] == b[0] for a, b in zip(rc_sc, top_g)])),
                      "first_reason_scorecard": pd.Series([a[0] for a in rc_sc]).value_counts(normalize=True).round(3).to_dict(),
                      "first_reason_gbm": pd.Series([a[0] for a in top_g]).value_counts(normalize=True).round(3).to_dict()}
    shap_all = gbm.predict(te.sample(50000, random_state=4)[NUM + CAT], pred_contrib=True)[:, :-1]
    res["shap_mean_abs"] = dict(zip(feats, np.abs(shap_all).mean(0).round(4).tolist()))

    # three example applicants for the page
    ex = []
    for q in (0.10, 0.55, 0.95):
        i = te.index[np.argsort(te["pd_sc_cal"].to_numpy())[int(q * len(te))]]
        r = te.loc[i]
        sh = gbm.predict(te.loc[[i], NUM + CAT], pred_contrib=True)[0, :-1]
        ex.append({"values": {c: (None if pd.isna(r[c]) else (float(r[c]) if c in NUM else str(r[c]))) for c in NUM + CAT},
                   "points_by_var": {v: int(cp.loc[i, v]) for v in cp.columns}, "points": int(round(r["points"])),
                   "pd_scorecard": float(r["pd_sc_cal"]), "pd_gbm": float(r["pd_gbm"]),
                   "reasons_scorecard": scoring.reason_codes(cp.loc[[i]], best, 3)[0],
                   "reasons_gbm": [feats[j] for j in np.argsort(-sh, kind="stable")[:3]],
                   "default": int(r["default"])})
    res["examples"] = ex

    # vintages and stability of the score (PSI against the training years) by year of issue
    psi_y = {}
    base = tr["points"].to_numpy()
    for yr, g in d.groupby("year"):
        psi_y[int(yr)] = {"psi": metrics.psi(base, g["points"].to_numpy()), "n": int(len(g)),
                          "bad_rate": float(g["default"].mean())}
    res["by_year"] = psi_y
    te[["id", "year", "default", "points", "pd_sc_cal", "pd_gbm"]].to_parquet(work / "lc_test_scores.parquet", index=False)
    export_model(bins, va, econ["scorecard"]["cut"], out)
    (out / "application.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
