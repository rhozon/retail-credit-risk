"""Module 10, monitoring: the monthly report a model owner reads.

For every month of issue after training: population stability of the score (PSI) and of each input
(characteristic stability, CSI), observed bad rate against the mean calibrated PD, and two traffic
lights: stability, amber at PSI 0.10 and red at 0.25 (the usual rule of thumb); calibration, amber when the
observed bad rate is more than 10% away from the PD (relative) and red beyond 20%. With 20 thousand loans
a month a binomial test rejects almost any gap, so its p-value is reported but does not set the light.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from . import metrics

VARS = ["fico_n", "dti_n", "revenue", "loan_amnt"]


def light_psi(psi: float) -> str:
    return "red" if psi >= 0.25 else ("amber" if psi >= 0.10 else "green")


def light_cal(obs: float, pdm: float) -> str:
    gap = abs(obs / pdm - 1)
    return "red" if gap > 0.20 else ("amber" if gap > 0.10 else "green")


def run(work: Path, out: Path) -> dict:
    d = pd.read_parquet(work / "lc.parquet")
    s = pd.read_parquet(work / "lc_scorecard_pred.parquet", columns=["id", "points", "pd_sc"])
    d = d.merge(s, on="id")
    app = json.loads((out / "application.json").read_text())
    model = json.loads((out / "scorecard_model.json").read_text())
    a, b = model["platt"]["a"], model["platt"]["b"]
    d["pd_cal"] = 1 / (1 + np.exp(-(a + b * d["points"])))
    base = d[d.year <= 2013]
    rows = []
    for m, g in d[d.year >= 2014].groupby(d["issue"].dt.to_period("M")):
        psi = metrics.psi(base["points"].to_numpy(), g["points"].to_numpy())
        csi = {v: metrics.psi(base[v].to_numpy(float), g[v].to_numpy(float)) for v in VARS}
        obs, pdm = float(g["default"].mean()), float(g["pd_cal"].mean())
        rows.append({"month": str(m), "n": int(len(g)), "psi": psi, **{"csi_" + v: c for v, c in csi.items()},
                     "observed": obs, "predicted": pdm, "binom_p": float(2 * min(stats.binom.cdf(obs * len(g), len(g), pdm),
                                                                                   stats.binom.sf(obs * len(g) - 1, len(g), pdm))),
                     "light_psi": light_psi(psi), "light_cal": light_cal(obs, pdm)})
    t = pd.DataFrame(rows)
    res = {"rows": t.round(5).to_dict(orient="list"),
           "summary": {"months": int(len(t)), "psi_lights": t.light_psi.value_counts().to_dict(),
                       "cal_lights": t.light_cal.value_counts().to_dict(),
                       "max_psi": float(t.psi.max()), "max_csi": {v: float(t["csi_" + v].max()) for v in VARS},
                       "first_cal_red": (t.loc[t.light_cal == "red", "month"].iloc[0] if (t.light_cal == "red").any() else None)},
           "note_2017_2018": app["by_year"].get("2018", app["by_year"].get(2018))}
    (out / "monitor.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
