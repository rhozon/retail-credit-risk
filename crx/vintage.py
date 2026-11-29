"""Vintage curves and arrears transitions written as SQL (sql/*.sql) and run in DuckDB.

The Markov chain of the card book is computed twice, here in SQL and in crx/markov.py, and the tests
check that both give the same matrix.
"""
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

SQL = Path(__file__).resolve().parents[1] / "sql"


def query(name: str, **paths) -> pd.DataFrame:
    q = (SQL / name).read_text(encoding="utf-8")
    for k, v in paths.items():
        q = q.replace("{" + k + "}", str(v).replace("\\", "/"))
    con = duckdb.connect()
    try:
        return con.execute(q).df()
    finally:
        con.close()


def vintage_sba(path: Path) -> pd.DataFrame:
    return query("vintage_sba.sql", sba=path)


def vintage_lc(path: Path) -> pd.DataFrame:
    return query("vintage_lc.sql", lc=path)


def transitions_taiwan(path: Path) -> pd.DataFrame:
    return query("transitions_taiwan.sql", taiwan=path)


def matrix_from_counts(counts: pd.DataFrame, n_states: int, absorbing=None) -> np.ndarray:
    c = np.zeros((n_states, n_states))
    for r in counts.itertuples(index=False):
        c[int(r.from_state), int(r.to_state)] += r.n
    if absorbing is not None:
        c[absorbing] = 0
        c[absorbing, absorbing] = 1
    tot = c.sum(1, keepdims=True)
    P = np.divide(c, tot, out=np.zeros_like(c), where=tot > 0)
    for i in np.where(tot.ravel() == 0)[0]:
        P[i, i] = 1.0
    return P


def run(work: Path, out: Path) -> dict:
    sba = vintage_sba(work / "sba.parquet")
    lc = vintage_lc(work / "lc.parquet")
    tw = transitions_taiwan(work / "taiwan.parquet")
    P = matrix_from_counts(tw, 3, absorbing=2)
    beh = json.loads((out / "behaviour.json").read_text())
    res = {"sba": {"mob": sorted(sba["mob"].unique().tolist()),
                   "count": {str(int(fy)): g.sort_values("mob")["cum_co_count"].round(5).tolist() for fy, g in sba.groupby("fy")},
                   "loss": {str(int(fy)): g.sort_values("mob")["cum_loss_rate"].round(5).tolist() for fy, g in sba.groupby("fy")}},
           "lc": {"quarters": [str(q.date()) for q in sorted(lc["quarter"].unique())],
                  "bad_rate": {b: g.sort_values("quarter")["bad_rate"].round(5).tolist() for b, g in lc.groupby("fico_band")},
                  "n": {b: g.sort_values("quarter")["n"].astype(int).tolist() for b, g in lc.groupby("fico_band")}},
           "taiwan_transitions": tw.astype({"n": int}).to_dict(orient="records"),
           "markov_sql_equals_python": bool(np.allclose(P, np.array(beh["markov"]["P"]), atol=1e-5))}
    (out / "vintage.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res
