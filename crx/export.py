"""Results to the strict JSON the page's app reads (no NaN), with the licence notice for BCB data."""
import json
import math
from pathlib import Path

ODBL = ("Contains information from Banco Central do Brasil (SGS, Focus, SCR.data), made available under the Open "
        "Database License (ODbL). New York Fed Consumer Credit Panel / Equifax. FRED, Federal Reserve Bank of "
        "St. Louis. UCI Machine Learning Repository and Zenodo data under CC BY 4.0.")


def clean(x):
    if isinstance(x, float):
        return None if (math.isnan(x) or math.isinf(x)) else round(x, 6)
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    return x


def thin(series: dict, step: int) -> dict:
    return {k: (v[::step] if isinstance(v, list) else v) for k, v in series.items()}


def build(res: Path, path: Path) -> dict:
    j = lambda n: json.loads((res / n).read_text(encoding="utf-8"))
    a, r, b, s, m, p, mo = (j("application.json"), j("reject.json"), j("behaviour.json"), j("survival_lgd.json"),
                            j("macro.json"), j("portfolio.json"), j("monitor.json"))
    model = j("scorecard_model.json")
    sc_data = j("scr.json") if (res / "scr.json").exists() else None
    vin = j("vintage.json") if (res / "vintage.json").exists() else None
    chk = j("checks.json") if (res / "checks.json").exists() else None
    sc_r = j("scorecard_r.json")
    import csv
    with open(res / "scorecard_bins.csv", encoding="utf-8") as f:
        bins = [{k: row[k] for k in ("variable", "bin", "count", "badprob", "woe", "points")} for row in csv.DictReader(f)]
    for x in bins:
        x["bin"] = x["bin"].replace("%,%", ", ")
        for k in ("count", "badprob", "woe", "points"):
            x[k] = float(x[k])
    for prod in m["products"].values():
        prod["series"] = thin(prod["series"], 2)
        prod.pop("cycle_hr", None)
    out = {
        "notice": ODBL,
        "application": {k: a[k] for k in ("n", "bad_rate", "test", "delong", "delong_all_vars", "ks_diff_ci", "brier_diff_ci",
                                           "roc", "calibration_deciles", "calibration_sc_bands", "economic", "points_hist",
                                           "reasons", "shap_mean_abs", "examples", "by_year", "woe_parity_max_abs",
                                           "optbinning_fico_iv")},
        "scorecard": {"iv": sc_r["iv"], "kept": sc_r["kept"], "base_points": model["base_points"], "platt": model["platt"],
                      "cut": model["cut"], "bins": bins, "scaling": model["scaling"]},
        "reject": r,
        "behaviour": b,
        "survival": {k: s[k] for k in ("n_loans", "n_train_sample", "oot_vintages", "oot_auc_5y", "r_survival",
                                        "lgd", "lgd_models", "card_lgd", "lifetime_curves_quarterly")},
        "macro": m,
        "portfolio": p,
        "monitor": mo,
        "scr": sc_data,
        "vintage": vin,
        "checks": chk,
    }
    out["survival"]["coef"] = {k: v for k, v in s["coef"].items() if not k.startswith("naics")}
    out = clean(out)
    path.write_text(json.dumps(out, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    return out
