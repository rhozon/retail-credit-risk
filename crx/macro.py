"""Satellite model: Brazilian household 90+ delinquency by product against the macro cycle (BCB SGS),
and three forward-looking scenarios anchored on the Focus survey.

logit(share 90+ days late) = a + b1 Selic(t-6) + b3 IPCA 12m(t-3) [+ breaks], Newey-West errors. The
unemployment rate (lag 3) is also tried: its coefficient comes out negative or nil for every product, in
levels and in 12-month differences (the 90+ share is a stock, moved by write-offs and by lenders
tightening), so the scenario engine leaves it out and reports it. A scenario moves Selic and IPCA from
today's values; the change in the fitted log-odds becomes a hazard ratio exp(delta) on the PDs.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

from . import prep

PRODUCTS = {"cartao_rotativo_90": "credit card, revolving", "pessoal_nao_consignado_90": "personal loans, not payroll",
            "pf_total_90": "all household credit", "veiculos_90": "vehicles"}
LAGS = {"selic_meta": 6, "ipca_12m": 3}
LAGS_FULL = {"selic_meta": 6, "desocupacao": 3, "ipca_12m": 3}
SHOCKS = {"adverse": {"selic_meta": 3.0, "desocupacao": 2.5, "ipca_12m": 2.0},
          "optimistic": {"selic_meta": -2.0, "desocupacao": -0.5, "ipca_12m": -1.0}}


def logit(p):
    if isinstance(p, pd.Series):
        return np.log(p.clip(1e-6, 1 - 1e-6) / (1 - p.clip(1e-6, 1 - 1e-6)))
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def design(m: pd.DataFrame, card: bool, lags=LAGS) -> pd.DataFrame:
    X = pd.DataFrame(index=m.index)
    for k, l in lags.items():
        X[k] = m[k].shift(l)
    X["covid"] = ((m.index >= "2020-04-01") & (m.index <= "2021-06-01")).astype(float)
    if card:  # April 2017: revolving balances must move to instalments after 30 days (CMN Res. 4,549)
        X["after_2017_04"] = (m.index >= "2017-04-01").astype(float)
    return sm.add_constant(X)


def fit_product(m: pd.DataFrame, col: str, lags=LAGS):
    y = logit(m[col] / 100)
    X = design(m, card=col.startswith("cartao"), lags=lags)
    ok = y.notna() & X.notna().all(axis=1)
    return sm.OLS(y[ok], X[ok]).fit(cov_type="HAC", cov_kwds={"maxlags": 12}), ok


def focus_2027(raw: Path) -> dict:
    d = pd.DataFrame(json.loads((raw / "focus_anuais.json").read_text(encoding="utf-8"))["value"])
    d = d[(d["Data"] == d["Data"].max()) & (d["baseCalculo"] == 0) & (d["DataReferencia"] == "2027")]
    get = lambda name: float(d.loc[(d["Indicador"] == name) & d["IndicadorDetalhe"].isna(), "Mediana"].iloc[0])
    return {"date": str(d["Data"].max()), "selic_meta": get("Selic"), "desocupacao": get("Taxa de desocupação"),
            "ipca_12m": get("IPCA")}


def run(raw: Path, out: Path) -> dict:
    m = prep.load_sgs(raw)
    m = m[m.index >= "2011-03-01"]
    last = m.dropna(subset=["desocupacao", "ipca_12m"]).index.max()
    now = {k: float(m.loc[last, k]) for k in LAGS_FULL}
    focus = focus_2027(raw)
    scen = {"base": {k: focus[k] for k in LAGS_FULL}}
    for s, sh in SHOCKS.items():
        scen[s] = {k: focus[k] + sh[k] for k in LAGS_FULL}
    res = {"now_month": str(last.date()), "now": now, "focus": focus, "scenarios": scen, "shocks": SHOCKS,
           "products": {}}
    for col, lab in PRODUCTS.items():
        fit, ok = fit_product(m, col)
        full, _ = fit_product(m, col, LAGS_FULL)
        b = fit.params
        deltas = {s: float(sum(b[k] * (v[k] - now[k]) for k in LAGS)) for s, v in scen.items()}
        rate_now = float(m.loc[last, col])
        res["products"][col] = {
            "label": lab, "n": int(ok.sum()), "r2": float(fit.rsquared),
            "coef": {k: float(b[k]) for k in LAGS}, "se": {k: float(fit.bse[k]) for k in LAGS},
            "p": {k: float(fit.pvalues[k]) for k in LAGS}, "rate_now": rate_now,
            "with_unemployment": {"coef": {k: float(full.params[k]) for k in LAGS_FULL},
                                  "p": {k: float(full.pvalues[k]) for k in LAGS_FULL}, "r2": float(full.rsquared)},
            "delta_logit": deltas, "hazard_ratio": {s: float(np.exp(v)) for s, v in deltas.items()},
            "rate_scenario": {s: float(100 / (1 + np.exp(-(logit(rate_now / 100) + v)))) for s, v in deltas.items()},
            "series": {"date": [str(d.date()) for d in m.index[ok]], "obs": m.loc[ok, col].round(2).tolist(),
                       "fit": (100 / (1 + np.exp(-fit.fittedvalues))).round(2).tolist()}}
        # cycle index for PIT against TTC: hazard ratio of each month against the average log-odds
        lo = logit(m[col] / 100).dropna()
        res["products"][col]["cycle_hr"] = {"date": [str(d.date()) for d in lo.index],
                                            "hr": np.exp(lo - lo.mean()).round(4).tolist()}
    res["macro_series"] = {"date": [str(d.date()) for d in m.index],
                           **{k: m[k].round(2).where(m[k].notna(), None).tolist() for k in LAGS_FULL}}
    (out / "macro.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
