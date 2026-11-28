"""SCR.data (Banco Central do Brasil, version 2): the Brazilian household credit system, month by month.

Each monthly file holds every credit operation reported to the SCR, aggregated by institution segment,
client type, income band, product, state and more (ODbL). Here: household (PF) credit by product group,
by institution segment, by income band and by state, with the Banco Central's ratios: delinquency
(balance of operations with an instalment more than 90 days late over the active portfolio), problem
assets, and instalments 15 to 90 days late. Series breaks stated in the methodology: operations above
R$ 1,000 up to May 2016 and above R$ 200 from June 2016; from 2025 problem assets are only those the
institutions classify as such (special characteristic 19, CMN Resolution 4,966).
"""
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

SQL = Path(__file__).resolve().parents[1] / "sql" / "scr_month.sql"
MEAS = ["carteira_ativa", "vencido_de_15_ate_90_dias", "vencido_acima_de_90_dias", "carteira_inadimplencia",
        "ativo_problematico"]
GROUPS = {"product": ["product"], "segment": ["segmento"], "income": ["porte", "product"], "state": ["uf"]}
RATIOS = ("inadimplencia", "ativo_problematico", "vencido_15_90")


def aggregate_month(path: Path) -> dict:
    con = duckdb.connect()
    con.execute(SQL.read_text(encoding="utf-8").replace("{path}", str(path).replace("\\", "/")))
    sums = ", ".join(f"SUM({m}) AS {m}" for m in MEAS)
    out = {}
    for name, keys in GROUPS.items():
        k = ", ".join(["data_base"] + keys)
        out[name] = con.execute(f"SELECT {k}, {sums} FROM scr GROUP BY {k} ORDER BY {k}").df()
    con.close()
    return out


def ratios(d: dict) -> dict:
    a = d["carteira_ativa"]
    return {"inadimplencia": d["carteira_inadimplencia"] / a, "ativo_problematico": d["ativo_problematico"] / a,
            "vencido_15_90": d["vencido_de_15_ate_90_dias"] / a}


def aggregate_all(scr_dir: Path, work: Path) -> dict:
    parts = {k: [] for k in GROUPS}
    tmp = Path(tempfile.mkdtemp(prefix="scr_", dir=work))
    try:
        for zp in sorted(scr_dir.glob("scrdata_*.zip")):
            with zipfile.ZipFile(zp) as z:
                for name in sorted(n for n in z.namelist() if n.endswith(".csv")):
                    f = Path(z.extract(name, tmp))
                    for k, v in aggregate_month(f).items():
                        parts[k].append(v)
                    f.unlink()
                    print("scr", name, flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tabs = {k: pd.concat(v, ignore_index=True) for k, v in parts.items()}
    for k, t in tabs.items():
        t["data_base"] = pd.to_datetime(t["data_base"])
        t.to_parquet(work / f"scr_{k}.parquet", index=False)
    return tabs


def with_ratios(t: pd.DataFrame) -> pd.DataFrame:
    t = t.copy()
    for k, v in ratios({m: t[m] for m in MEAS}).items():
        t[k] = v
    return t


def total_by_month(raw_product: pd.DataFrame) -> pd.DataFrame:
    """All products together: sum the amounts first, then divide (with_ratios replaces the amount of
    problem assets by its ratio, so totals must come from the raw table)."""
    return with_ratios(raw_product.groupby("data_base")[MEAS].sum().reset_index()).sort_values("data_base")


def series(t: pd.DataFrame, col: str, val: str) -> dict:
    return {str(k): g.sort_values("data_base")[val].round(5).tolist() for k, g in t.groupby(col)}


def run(raw: Path, work: Path, out: Path, rebuild: bool = False) -> dict:
    if rebuild or not (work / "scr_product.parquet").exists():
        tabs = aggregate_all(raw / "scrdata", work)
    else:
        tabs = {k: pd.read_parquet(work / f"scr_{k}.parquet") for k in GROUPS}
    prod, seg, inc, st = (with_ratios(tabs[k]) for k in ("product", "segment", "income", "state"))
    last = prod["data_base"].max()
    tot = total_by_month(tabs["product"])
    res = {"first_month": str(prod["data_base"].min().date()), "last_month": str(last.date()),
           "months": int(prod["data_base"].nunique()),
           "breaks": [{"date": "2016-06-30", "what": "reporting floor from R$ 1,000 to R$ 200"},
                      {"date": "2025-01-31", "what": "problem assets: only those classified by the institution (CMN 4,966)"}],
           "dates": [str(d.date()) for d in tot["data_base"]]}
    res["total"] = {m: tot[m].round(5).tolist() for m in RATIOS}
    res["total"]["carteira_bn"] = (tot["carteira_ativa"] / 1e9).round(2).tolist()
    res["by_product"] = {m: series(prod, "product", m) for m in RATIOS}
    res["by_product"]["carteira_bn"] = {k: (np.array(v) / 1e9).round(2).tolist()
                                        for k, v in series(prod, "product", "carteira_ativa").items()}
    res["by_segment"] = {m: series(seg, "segmento", m) for m in ("inadimplencia", "ativo_problematico")}
    res["segment_dates"] = {str(k): [str(d.date()) for d in sorted(g["data_base"])] for k, g in seg.groupby("segmento")}
    lm = lambda t: t[t["data_base"] == last]
    cols = ["carteira_ativa", "inadimplencia", "ativo_problematico", "vencido_15_90"]
    res["last"] = {"total": {k: float(v) for k, v in tot[tot["data_base"] == last][cols].iloc[0].items()},
                   "product": lm(prod)[["product"] + cols].round(6).to_dict(orient="records"),
                   "segment": lm(seg)[["segmento"] + cols].round(6).to_dict(orient="records"),
                   "income": lm(inc)[["porte", "product"] + cols[:3]].round(6).to_dict(orient="records"),
                   "state": lm(st)[["uf"] + cols[:3]].round(6).to_dict(orient="records")}
    # the same income table five years earlier: is the gradient stable?
    prev = inc["data_base"][inc["data_base"] <= last - pd.DateOffset(years=5)].max()
    res["income_prev"] = {"month": str(prev.date()),
                          "rows": inc[inc["data_base"] == prev][["porte", "product", "inadimplencia"]].round(6).to_dict(orient="records")}
    # consistency with the SGS series the satellite model uses (non-payroll personal loans, 90+)
    try:
        from . import prep
        sgs = prep.load_sgs(raw)["pessoal_nao_consignado_90"].dropna()
        p = prod[prod["product"] == "personal_non_payroll"].set_index("data_base")["inadimplencia"] * 100
        p.index = p.index.to_period("M").to_timestamp()
        j = pd.concat([p, sgs], axis=1, keys=["scr", "sgs"]).dropna()
        res["check_sgs_personal"] = {"months": int(len(j)), "corr": float(j.corr().iloc[0, 1]),
                                     "mean_scr": float(j["scr"].mean()), "mean_sgs": float(j["sgs"].mean())}
    except Exception as e:  # reported, not hidden
        res["check_sgs_personal"] = {"error": str(e)[:200]}
    (out / "scr.json").write_text(json.dumps(res, indent=1, default=float, ensure_ascii=False), encoding="utf-8")
    return res
