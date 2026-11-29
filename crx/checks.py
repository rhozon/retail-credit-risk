"""Cross-checks between sources.

1. The card book's Markov chain against the New York Fed: the share of card balances that the chain
   sends to three or more months late within a year, against the annualised flow of US card balances
   into 90+ days delinquency (Household Debt and Credit Report, page 14).
2. The unemployment series of the Banco Central SGS (24369) against IBGE SIDRA table 6381 (PNAD Contínua).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import markov, prep


def book_flow_12m(P, states, balances, default_state: int = 2, months: int = 12) -> float:
    """Balance-weighted chance of reaching the default bucket within `months`, for live accounts."""
    states = np.asarray(states)
    bal = np.asarray(balances, float)
    live = states != default_state
    cum = {s: markov.cumulative_default(P, s, months, default_state)[-1] for s in np.unique(states[live])}
    p = np.array([cum[s] for s in states[live]])
    return float(np.sum(p * bal[live]) / np.sum(bal[live]))


def sidra_unemployment(raw: Path) -> pd.Series:
    d = json.loads((raw / "sidra_6381.json").read_text(encoding="utf-8"))[1:]
    s = pd.Series({pd.Timestamp(r["D3C"][:4] + "-" + r["D3C"][4:] + "-01"): float(r["V"]) for r in d})
    return s.sort_index()


def run(work: Path, raw: Path, out: Path) -> dict:
    beh = json.loads((out / "behaviour.json").read_text())
    P = np.array(beh["markov"]["P"])
    s = pd.read_parquet(work / "taiwan_scored.parquet")
    flow = book_flow_12m(P, s["state_now"], s["balance"])
    acct = float(np.mean([markov.cumulative_default(P, st, 12, 2)[-1] for st in s.loc[s.state_now < 2, "state_now"]]))
    ny = prep.load_nyfed_flow90(raw)["CC"].dropna() / 100
    res = {"markov_vs_nyfed": {
        "taiwan_2005_balance_flow_12m": flow, "taiwan_2005_account_pd_12m": acct,
        "nyfed_cc_2005": float(ny.loc["2005"].mean()), "nyfed_cc_min": float(ny.min()), "nyfed_cc_min_q": str(ny.idxmin().date()),
        "nyfed_cc_max": float(ny.max()), "nyfed_cc_max_q": str(ny.idxmax().date()), "nyfed_cc_last": float(ny.iloc[-1]),
        "nyfed_cc_last_q": str(ny.index[-1].date()),
        "series": {"date": [str(d.date()) for d in ny.index], "flow": ny.round(5).tolist()}}}
    sg = prep.load_sgs(raw)["desocupacao"].dropna()
    si = sidra_unemployment(raw)
    j = pd.concat([sg, si], axis=1, keys=["sgs", "sidra"]).dropna()
    res["unemployment_sgs_vs_sidra"] = {"months": int(len(j)), "max_abs_diff": float((j["sgs"] - j["sidra"]).abs().max()),
                                        "corr": float(j.corr().iloc[0, 1]), "first": str(j.index.min().date()),
                                        "last": str(j.index.max().date())}
    (out / "checks.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res
