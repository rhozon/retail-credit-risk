"""Modules 6 and 7 on SBA 7(a) term loans up to US$ 1 million (Basel "other retail" when small).

Lifetime PD: a discrete-time hazard (logit per quarter of loan age) with a macro covariate, trained on
loans approved in fiscal years 2000-2009 and checked on 2010-2014 vintages. LGD: the gross charge-off
over the balance estimated at the charge-off date, a two-part model (near-zero loss or not, then a
fractional model), the downturn years against the rest, and the lender's share after the SBA guarantee.
Card LGD in aggregate: net charge-offs (FRED) over the flow into 90+ days delinquency (New York Fed).
"""
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

from . import metrics, prep

ASOF = pd.Timestamp("2026-09-30")
MAXQ = 40   # ten years of quarters


def balance_factor(rate_annual, term_m, age_m):
    """Remaining balance over the original amount of a level-payment loan after age_m months."""
    r = np.asarray(rate_annual, float) / 1200
    n = np.asarray(term_m, float)
    k = np.minimum(np.asarray(age_m, float), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        f = np.where(r > 0, ((1 + r) ** n - (1 + r) ** k) / ((1 + r) ** n - 1), 1 - k / n)
    return np.clip(f, 0, 1)


def loans(work: Path) -> pd.DataFrame:
    s = pd.read_parquet(work / "sba.parquet")
    s = s[(s.revolver == 0) & (s.term >= 12) & (s.gross >= 5000)].copy()
    med = s.groupby("fy")["rate"].median()
    s["rate_f"] = s["rate"].fillna(s["fy"].map(med)).fillna(s["rate"].median())
    end = np.where(s.status == "CHGOFF", s.co_date, np.where(s.status == "PIF", s.pif_date, ASOF))
    s["end"] = pd.to_datetime(end)
    s = s[s["end"].notna() & (s["end"] >= s["approval"])]
    s["months"] = ((s["end"] - s["approval"]).dt.days / 30.4375).clip(lower=0.5)
    s["event"] = np.select([s.status == "CHGOFF", s.status == "PIF"], [1, 2], 0)
    s["guar_share"] = (s["guaranteed"] / s["gross"]).clip(0, 1)
    s["new_bus"] = s["bage"].astype(str).str.contains("New|Startup|Less than 1", case=False).astype(int)
    s["corp"] = (s["btype"].astype(str).str.upper().str.strip() == "CORPORATION").astype(int)
    s["collat"] = (s["collateral"].astype(str).str.upper() == "Y").astype(int)
    s["log_amt"] = np.log(s["gross"]) - 11
    s["term_y"] = s["term"] / 120
    top = ["44", "72", "81", "23", "54", "62", "45", "42", "31", "33", "48", "56"]
    s["naics"] = np.where(s["naics2"].isin(top), s["naics2"], "other")
    return s


def panel(s: pd.DataFrame, macro: pd.Series) -> pd.DataFrame:
    """One row per loan and quarter of age until charge-off, payoff, censoring or ten years."""
    q_end = np.minimum(np.ceil(s["months"].to_numpy() / 3).astype(int), MAXQ)
    rep = np.repeat(np.arange(len(s)), q_end)
    age = np.concatenate([np.arange(1, k + 1) for k in q_end])
    p = s.iloc[rep][["fy", "approval", "log_amt", "term_y", "guar_share", "new_bus", "corp", "collat", "naics"]].reset_index(drop=True)
    p["age_q"] = age
    last = age == np.repeat(q_end, q_end)
    ev = np.repeat(s["event"].to_numpy(), q_end)
    within = np.repeat(np.ceil(s["months"].to_numpy() / 3) <= MAXQ, q_end)
    p["default"] = (last & (ev == 1) & within).astype(int)
    cal = (p["approval"] + pd.to_timedelta(3 * 30.4375 * (p["age_q"] - 1), unit="D")).dt.to_period("Q").dt.to_timestamp()
    m = macro.copy()
    m.index = m.index.to_period("Q").to_timestamp()
    p["macro"] = cal.map(m.shift(1)).astype(float)
    p["macro"] = p["macro"].fillna(m.mean())
    return p


def hazard_X(p: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame({"const": 1.0, "log_age": np.log(p["age_q"]), "age": p["age_q"] / 10,
                      "age2": (p["age_q"] / 10) ** 2, "log_amt": p["log_amt"], "term_y": p["term_y"],
                      "guar_share": p["guar_share"], "new_bus": p["new_bus"], "corp": p["corp"],
                      "collat": p["collat"], "macro": p["macro"]})
    for n in sorted(p["naics"].unique()):
        if n != "other":
            X["naics_" + n] = (p["naics"] == n).astype(float)
    return X


def cumulative_pd(h_q):
    """Cumulative default probability from quarterly hazards (rows loans, columns quarters)."""
    return 1 - np.cumprod(1 - h_q, axis=1)


def run(work: Path, out: Path, fred_dir: Path, raw: Path, rdir: Path) -> dict:
    s = loans(work)
    fred = prep.load_fred(fred_dir)
    macro = fred["DRCLACBS"].dropna()       # delinquency rate on consumer loans, all US banks
    rng = np.random.default_rng(7)
    tr = s[s.fy <= 2009]
    te = s[(s.fy >= 2010) & (s.fy <= 2014)]
    tr_s = tr.iloc[rng.choice(len(tr), min(120000, len(tr)), replace=False)]
    pnl = panel(tr_s, macro)
    X = hazard_X(pnl)
    fit = sm.GLM(pnl["default"], X, family=sm.families.Binomial()).fit()
    res = {"n_loans": int(len(s)), "n_train_sample": int(len(tr_s)), "panel_rows": int(len(pnl)),
           "coef": fit.params.round(4).to_dict(), "se": fit.bse.round(4).to_dict()}

    # out of time: predicted against observed 5-year charge-off rate by approval year 2010-2014
    te_s = te.iloc[rng.choice(len(te), min(60000, len(te)), replace=False)].copy()
    te_s["months_obs"] = te_s["months"]
    full = te_s.copy()
    full["months"] = 3 * MAXQ                      # predict every quarter, with the realised macro path
    pf = panel(full, macro)
    Xf = hazard_X(pf).reindex(columns=X.columns, fill_value=0.0)
    h = fit.predict(Xf).to_numpy().reshape(len(full), MAXQ)
    # a loan that pays off early cannot default afterwards: weight hazards by the observed share still running
    alive = np.ones_like(h)
    q_end_obs = np.ceil(te_s["months_obs"].to_numpy() / 3)
    paid = te_s["event"].to_numpy() == 2
    for j in range(MAXQ):
        alive[:, j] = ~(paid & (q_end_obs <= j))
    cum = cumulative_pd(h * alive)
    obs5 = ((te_s["event"] == 1) & (te_s["months_obs"] <= 60)).astype(float)
    oot = []
    for fy, g in te_s.groupby("fy"):
        idx = te_s.index.get_indexer(g.index)
        oot.append({"fy": int(fy), "n": int(len(g)), "predicted_5y": float(cum[idx, 19].mean()),
                    "observed_5y": float(obs5.loc[g.index].mean())})
    res["oot_vintages"] = oot
    res["oot_auc_5y"] = metrics.auc(obs5.to_numpy(), cum[:, 19])
    # lifetime curve for an average loan in a mild and a severe macro state
    base = hazard_X(panel(tr_s.iloc[:1].assign(months=3 * MAXQ), macro)).reindex(columns=X.columns, fill_value=0.0)
    mean_cov = X.drop(columns=["const", "log_age", "age", "age2"]).mean()
    curves = {}
    for lab, mv in (("calm (delinquency 2%)", 2.0), ("stress (delinquency 4.5%)", 4.5)):
        b = base.copy()
        for c in mean_cov.index:
            b[c] = mean_cov[c]
        b["macro"] = mv
        curves[lab] = cumulative_pd(fit.predict(b).to_numpy()[None, :])[0].round(5).tolist()
    res["lifetime_curves_quarterly"] = curves

    # Cox and competing risks in R on a sample (event 1 charge-off, 2 paid in full)
    rs = s.iloc[rng.choice(len(s), min(80000, len(s)), replace=False)]
    tmp = work / "surv"
    tmp.mkdir(exist_ok=True)
    rs.assign(vint=pd.cut(rs.fy, [1999, 2004, 2009, 2014, 2019], labels=["2000-04", "2005-09", "2010-14", "2015-19"]).astype(str))[
        ["months", "event", "vint", "log_amt", "term_y", "guar_share", "new_bus", "corp", "collat"]].to_parquet(tmp / "loans.parquet", index=False)
    try:
        subprocess.run(["Rscript", str(rdir / "survival.R"), str(tmp)], check=True, capture_output=True, timeout=3600)
        res["r_survival"] = json.loads((tmp / "survival.json").read_text())
    except Exception as e:
        res["r_survival"] = {"error": str(e)[:300]}

    # LGD on charged-off term loans. The file gives the balance charged off (after collateral was sold)
    # but not the balance at default, which comes years earlier. Two bounds: the charge-off over the
    # original amount (a lower bound, since the balance at default is at most the original amount) and
    # over the balance the schedule implies at the charge-off date (an upper bound, capped at 1).
    c = s[(s.event == 1) & (s.co_amount > 0)].copy()
    c["lgd"] = (c["co_amount"] / c["gross"]).clip(0, 1)
    ead_co = c["gross"] * balance_factor(c["rate_f"], c["term"], c["months"])
    c["lgd_upper"] = (c["co_amount"] / ead_co.clip(lower=1.0)).clip(0, 1)
    c["co_year"] = pd.to_datetime(c["end"]).dt.year
    hist, edges = np.histogram(c["lgd"], bins=20, range=(0, 1))
    down = c["co_year"].between(2009, 2011)
    res["lgd"] = {"n": int(len(c)), "mean": float(c["lgd"].mean()), "median": float(c["lgd"].median()),
                  "upper_mean": float(c["lgd_upper"].mean()),
                  "share_below_10pct": float((c["lgd"] < 0.1).mean()), "share_above_90pct": float((c["lgd"] > 0.9).mean()),
                  "hist": hist.tolist(), "edges": edges.round(3).tolist(),
                  "downturn_2009_2011": float(c.loc[down, "lgd"].mean()), "other_years": float(c.loc[~down, "lgd"].mean()),
                  "lender_share_after_guarantee": float((c["lgd"] * (1 - c["guar_share"])).mean()),
                  "by_collateral": c.groupby("collat")["lgd"].mean().round(4).to_dict(),
                  "by_charge_off_year": c.groupby("co_year")["lgd"].mean().round(4).to_dict(),
                  "months_to_charge_off_median": float(c["months"].median())}
    # two-part model and beta regression in R; benchmark: mean by segment
    c["vint_test"] = (c["fy"] >= 2010).astype(int)
    c[["lgd", "vint_test", "log_amt", "term_y", "guar_share", "new_bus", "corp", "collat", "naics"]].to_parquet(tmp / "lgd.parquet", index=False)
    try:
        subprocess.run(["Rscript", str(rdir / "lgd.R"), str(tmp)], check=True, capture_output=True, timeout=3600)
        res["lgd_models"] = json.loads((tmp / "lgd.json").read_text())
    except Exception as e:
        res["lgd_models"] = {"error": str(e)[:300]}

    # card LGD in aggregate: net charge-off rate over the annualised flow into 90+ (both % of balance)
    ny = prep.load_nyfed_flow90(raw)["CC"]
    co = fred["CORCCACBS"]
    j = pd.concat([co, ny], axis=1, keys=["nco", "flow90"]).dropna()
    j["ratio"] = j["nco"] / j["flow90"]
    res["card_lgd"] = {"quarters": int(len(j)), "first": str(j.index.min().date()), "last": str(j.index.max().date()),
                       "median": float(j["ratio"].median()), "p10": float(j["ratio"].quantile(0.1)),
                       "p90": float(j["ratio"].quantile(0.9)),
                       "crisis_2009_2010": float(j.loc["2009":"2010", "ratio"].mean()),
                       "series": {"date": [str(d.date()) for d in j.index], "nco": j["nco"].round(2).tolist(),
                                  "flow90": j["flow90"].round(2).tolist()}}
    (out / "survival_lgd.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
