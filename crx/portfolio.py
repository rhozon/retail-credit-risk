"""Modules 8 and 9: expected credit loss in three stages, scenarios, SICR, Basel IRB capital and stress,
on two demonstration books.

Card book (revolving): the 30,000 Taiwan accounts in September 2005. Lifetime PD from the Markov chain of
arrears, scaled within each bucket by the behaviour score (proportional hazards); origination risk is the
average risk of the bucket the account was in six months earlier. Behavioural life 36 months, EAD =
balance + CCF x undrawn limit, LGD from US card charge-offs over the flow into 90+.
Instalment book: Lending Club loans issued 2015-2016, at origination, lifetime PD from the challenger,
36 monthly payments (the source removed the term and the rate: both are assumptions stated on the page).
Accounts are grouped into cells so that the browser can recompute everything; the same cell functions
run here and in app/core.js.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import ecl, irb, markov
from .survival import balance_factor

BCB352_C5 = [0.50, 0.534, 0.568, 0.602, 0.636, 0.67, 0.704, 0.738, 0.772, 0.806, 0.84, 0.874, 0.908, 0.942,
             0.976, 1.0]   # Annex I, portfolio C5, by months since default (0, 1, ..., 15+)
CARD = {"life": 36, "rate": 0.20, "lgd": None, "ccf": None, "cls": "qrre"}
INST = {"term": 36, "rate": 0.13, "lgd": None, "cls": "other"}
WEIGHTS = {"base": 0.6, "adverse": 0.25, "optimistic": 0.15}
MULTIPLE = 2.0
STD_RW = 0.75   # Basel standardised approach, regulatory retail


def card_cell_ecl(cum_state, m, hr, ead, lgd, rate, stage):
    """ECL of a card cell: cumulative curve of its bucket, raised to m x HR (proportional hazards)."""
    cum = 1 - (1 - np.asarray(cum_state, float)) ** (m * hr)
    marg = ecl.marginal_from_cumulative(cum)
    e = np.full(len(marg), ead)
    return ecl.ecl_amount(marg, e, lgd, rate, horizon=12 if stage == 1 else None)


def inst_cell_ecl(pd_life, hr, ead0, lgd, rate, term, stage):
    """ECL of an instalment cell: constant monthly hazard over the term, amortising level-payment EAD."""
    t = np.arange(0, term + 1)
    surv = (1 - pd_life) ** (hr * t / term)
    marg = surv[:-1] - surv[1:]
    e = ead0 * balance_factor(rate * 100, term, np.arange(0, term))
    return ecl.ecl_amount(marg, e, lgd, rate, horizon=12 if stage == 1 else None)


def floor_c5(months_since_default):
    return np.asarray(BCB352_C5)[np.clip(np.asarray(months_since_default, int), 0, 15)]


def card_cells(work: Path, beh: dict, n_bins: int = 12) -> pd.DataFrame:
    s = pd.read_parquet(work / "taiwan_scored.parquet")
    s["ead"] = s["balance"] + beh["ccf"]["ccf_used"] * np.clip(s["limit"] - s["balance"], 0, None)
    live = s[s.state_now < 2].copy()
    live["m"] = live["pd_beh"] / live.groupby("state_now")["pd_beh"].transform("mean")
    live["mbin"] = pd.qcut(np.log(live["m"]), n_bins, labels=False, duplicates="drop")
    live["late30"] = (live["pay_now"] >= 1).astype(int)
    g = live.groupby(["state_orig", "state_now", "late30", "mbin"]).agg(
        n=("id", "size"), ead=("ead", "sum"), m=("m", "mean"), defaults=("default", "sum")).reset_index()
    d3 = s[s.state_now == 2].copy()
    d3["msd"] = np.clip(d3["pay_now"] - 3, 0, 15)
    g3 = d3.groupby("msd").agg(n=("id", "size"), ead=("ead", "sum")).reset_index()
    return g, g3, s


def card_ecl(cells, g3, P, hr, multiple, lgd, stage_override=None):
    cum = {s: markov.cumulative_default(P, s, CARD["life"], 2) for s in (0, 1)}
    tot = {1: 0.0, 2: 0.0, 3: 0.0}
    n = {1: 0, 2: 0, 3: 0}
    ead = {1: 0.0, 2: 0.0, 3: 0.0}
    stages = []
    for r in cells.itertuples(index=False):
        # SICR on the 12-month PD (CMN 4,966 art. 38 par. 3), against the bucket's risk six months earlier
        pd12_now = 1 - (1 - cum[r.state_now][11]) ** (r.m * hr)
        pd12_orig = cum[r.state_orig][11] if r.state_orig < 2 else 1.0
        st = 2 if (r.late30 == 1 or pd12_now > multiple * pd12_orig) else 1
        if stage_override is not None:
            st = stage_override[len(stages)]
        stages.append(st)
        tot[st] += r.n * card_cell_ecl(cum[r.state_now], r.m, hr, r.ead / r.n, lgd, CARD["rate"], st)
        n[st] += int(r.n)
        ead[st] += r.ead
    prov3 = float(np.sum(np.maximum(lgd, floor_c5(g3["msd"])) * g3["ead"]))
    tot[3] = prov3
    n[3] = int(g3["n"].sum())
    ead[3] = float(g3["ead"].sum())
    return {"ecl": tot, "n": n, "ead": ead, "total": sum(tot.values())}, stages


def inst_book(work: Path, n_bins: int = 40) -> pd.DataFrame:
    t = pd.read_parquet(work / "lc_test_scores.parquet")
    lc = pd.read_parquet(work / "lc.parquet", columns=["id", "loan_amnt"])
    t = t.merge(lc, on="id")
    t["bin"] = pd.qcut(np.log(t["pd_gbm"] / (1 - t["pd_gbm"])), n_bins, labels=False, duplicates="drop")
    return t.groupby("bin").agg(n=("id", "size"), ead=("loan_amnt", "sum"), pd=("pd_gbm", "mean"),
                                defaults=("default", "sum")).reset_index()


def inst_ecl(cells, hr, multiple, lgd):
    tot = {1: 0.0, 2: 0.0}
    n = {1: 0, 2: 0}
    for r in cells.itertuples(index=False):
        pd12_now = 1 - (1 - r.pd) ** (hr * 12 / INST["term"])
        pd12_orig = 1 - (1 - r.pd) ** (12 / INST["term"])
        st = 2 if pd12_now > multiple * pd12_orig else 1
        tot[st] += r.n * inst_cell_ecl(r.pd, hr, r.ead / r.n, lgd, INST["rate"], INST["term"], st)
        n[st] += int(r.n)
    return {"ecl": tot, "n": n, "total": sum(tot.values())}


def card_capital(cells, P, hr, lgd):
    cum12 = {s: markov.cumulative_default(P, s, 12, 2)[-1] for s in (0, 1)}
    k = 0.0
    for r in cells.itertuples(index=False):
        pd12 = 1 - (1 - cum12[r.state_now]) ** (r.m * hr)
        k += irb.capital_k(pd12, lgd, "qrre") * r.ead
    return k


def inst_capital(cells, hr, lgd):
    pd12 = 1 - (1 - cells["pd"].to_numpy()) ** (hr * 12 / INST["term"])
    return float(np.sum(irb.capital_k(pd12, lgd, "other") * cells["ead"].to_numpy()))


def run(work: Path, out: Path) -> dict:
    beh = json.loads((out / "behaviour.json").read_text())
    mac = json.loads((out / "macro.json").read_text())
    sl = json.loads((out / "survival_lgd.json").read_text())
    lgd = float(sl["card_lgd"]["median"])
    P = np.array(beh["markov"]["P"])
    cells, g3, s = card_cells(work, beh)
    icells = inst_book(work)
    hr_card = mac["products"]["cartao_rotativo_90"]["hazard_ratio"]
    hr_inst = mac["products"]["pessoal_nao_consignado_90"]["hazard_ratio"]
    res = {"assumptions": {"card": {"life_months": CARD["life"], "eir": CARD["rate"], "lgd": lgd,
                                    "ccf": beh["ccf"]["ccf_used"], "class": "qrre"},
                           "instalment": {"term_months": INST["term"], "eir": INST["rate"], "lgd": lgd, "class": "other"},
                           "weights": WEIGHTS, "multiple": MULTIPLE, "std_rw": STD_RW,
                           "bcb352_c5": BCB352_C5},
           "card": {"n_accounts": int(len(s)), "ead_total": float(s["ead"].sum())},
           "instalment": {"n_loans": int(icells["n"].sum()), "ead_total": float(icells["ead"].sum())}}

    # scenarios, each with its own staging, then weighted
    sc = {}
    for name in ("base", "adverse", "optimistic"):
        c, stg = card_ecl(cells, g3, P, hr_card[name], MULTIPLE, lgd)
        i = inst_ecl(icells, hr_inst[name], MULTIPLE, lgd)
        sc[name] = {"hr_card": hr_card[name], "hr_inst": hr_inst[name], "card": c, "instalment": i,
                    "card_capital_k": card_capital(cells, P, hr_card[name], lgd),
                    "inst_capital_k": inst_capital(icells, hr_inst[name], lgd)}
    res["scenarios"] = sc
    res["weighted"] = {"card": sum(WEIGHTS[k] * sc[k]["card"]["total"] for k in WEIGHTS),
                       "instalment": sum(WEIGHTS[k] * sc[k]["instalment"]["total"] for k in WEIGHTS)}

    # H3: how much of the move from base to adverse comes from accounts changing stage
    _, stg_base = card_ecl(cells, g3, P, hr_card["base"], MULTIPLE, lgd)
    adv_fixed, _ = card_ecl(cells, g3, P, hr_card["adverse"], MULTIPLE, lgd, stage_override=stg_base)
    db = sc["adverse"]["card"]["total"] - sc["base"]["card"]["total"]
    res["h3_card"] = {"base": sc["base"]["card"]["total"], "adverse_same_stages": adv_fixed["total"],
                      "adverse": sc["adverse"]["card"]["total"],
                      "share_from_stage_moves": float((sc["adverse"]["card"]["total"] - adv_fixed["total"]) / db) if db else None}
    # the same split for a severe stress (Selic +5 p.p. and +0.5 on the log-odds)
    hs = float(np.exp(mac["products"]["cartao_rotativo_90"]["coef"]["selic_meta"] * 5 + 0.5))
    sev, _ = card_ecl(cells, g3, P, hs, MULTIPLE, lgd)
    sev_fixed, _ = card_ecl(cells, g3, P, hs, MULTIPLE, lgd, stage_override=stg_base)
    res["h3_card_severe"] = {"hr": hs, "base": sc["base"]["card"]["total"], "severe_same_stages": sev_fixed["total"],
                             "severe": sev["total"], "stage2_n": sev["n"][2],
                             "share_from_stage_moves": float((sev["total"] - sev_fixed["total"]) / (sev["total"] - sc["base"]["card"]["total"]))}
    # SICR multiple: the knob that moves the number most
    res["sicr_sensitivity"] = []
    for mlt in (1.25, 1.5, 2.0, 2.5, 3.0, 4.0):
        c, _ = card_ecl(cells, g3, P, hr_card["base"], mlt, lgd)
        res["sicr_sensitivity"].append({"multiple": mlt, "card_total": c["total"], "card_stage2_n": c["n"][2],
                                        "card_stage2_ecl": c["ecl"][2]})
    # stress: Selic shocks and a judgemental overlay on the log-odds, on both books
    bc = mac["products"]["cartao_rotativo_90"]["coef"]["selic_meta"]
    bi = mac["products"]["pessoal_nao_consignado_90"]["coef"]["selic_meta"]
    res["stress"] = []
    for dselic, overlay in ((0, 0), (3, 0), (5, 0), (0, 0.25), (3, 0.25), (5, 0.5)):
        hc, hi = np.exp(bc * dselic + overlay), np.exp(bi * dselic + overlay)
        c, _ = card_ecl(cells, g3, P, hc, MULTIPLE, lgd)
        i = inst_ecl(icells, hi, MULTIPLE, lgd)
        res["stress"].append({"selic_shock_pp": dselic, "overlay_logodds": overlay, "hr_card": float(hc),
                              "hr_inst": float(hi), "card_ecl": c["total"], "card_stage2_n": c["n"][2],
                              "inst_ecl": i["total"], "inst_stage2_n": i["n"][2],
                              "card_capital_k": card_capital(cells, P, hc, lgd),
                              "inst_capital_k": inst_capital(icells, hi, lgd)})
    # PIT against TTC capital through the Brazilian cycle (all household credit 90+, monthly)
    cyc = mac["products"]["pf_total_90"]["cycle_hr"]
    hrs = np.array(cyc["hr"])
    kc = np.array([card_capital(cells, P, h, lgd) for h in hrs[::3]])
    ki = np.array([inst_capital(icells, h, lgd) for h in hrs[::3]])
    res["pit_ttc"] = {"date": cyc["date"][::3], "hr": hrs[::3].round(4).tolist(),
                      "card_pit_k": kc.round(2).tolist(), "card_ttc_k": float(card_capital(cells, P, 1.0, lgd)),
                      "inst_pit_k": ki.round(2).tolist(), "inst_ttc_k": float(inst_capital(icells, 1.0, lgd)),
                      "card_pit_cv": float(kc.std() / kc.mean()), "inst_pit_cv": float(ki.std() / ki.mean()),
                      "card_pit_range": [float(kc.min()), float(kc.max())], "inst_pit_range": [float(ki.min()), float(ki.max())]}
    res["standardised"] = {"card_rwa": STD_RW * float(cells["ead"].sum()), "inst_rwa": STD_RW * float(icells["ead"].sum())}
    # cells for the browser
    res["cells"] = {"card": cells.round(6).to_dict(orient="list"), "card_default": g3.round(4).to_dict(orient="list"),
                    "instalment": icells.round(6).to_dict(orient="list"),
                    "markov_cum": {str(k): markov.cumulative_default(P, k, CARD["life"], 2).round(8).tolist() for k in (0, 1)},
                    "macro_beta": {"card": {k: mac["products"]["cartao_rotativo_90"]["coef"][k] for k in ("selic_meta", "ipca_12m")},
                                   "instalment": {k: mac["products"]["pessoal_nao_consignado_90"]["coef"][k] for k in ("selic_meta", "ipca_12m")}}}
    (out / "portfolio.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    return res
