"""The page's JavaScript gives the same numbers as the Python package (skipped when Node is absent)."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crx import irb, markov, metrics, portfolio

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def js(expr: str):
    code = f"const C = require({json.dumps(str(ROOT / 'app' / 'core.js'))}); console.log(JSON.stringify({expr}));"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


def test_irb_capital_matches():
    grid = [(0.0005, "qrre"), (0.01, "qrre"), (0.03, "other"), (0.2, "other"), (0.004, "mortgage"), (0.6, "other")]
    out = js("[" + ",".join(f"C.irbK({p},0.45,{json.dumps(c)})" for p, c in grid) + "]")
    for (p, c), v in zip(grid, out):
        assert v == pytest.approx(irb.capital_k(p, 0.45, c), rel=1e-9, abs=1e-12)


def test_points_and_psi_match():
    assert js("C.pointsFromPd(0.08)") == pytest.approx(float(metrics.points_from_pd(0.08)), rel=1e-12)
    e, a = [0.25, 0.25, 0.5], [0.2, 0.3, 0.5]
    assert js(f"C.psiFromShares({e},{a})") == pytest.approx(metrics.psi_from_shares(e, a), rel=1e-12)


def test_books_match_python():
    P = np.array([[0.94, 0.06, 0.0], [0.25, 0.68, 0.07], [0.0, 0.0, 1.0]])
    cum = {str(k): markov.cumulative_default(P, k, 36, 2).tolist() for k in (0, 1)}
    cells = pd.DataFrame({"state_orig": [0, 1, 0, 2], "state_now": [0, 0, 1, 0], "late30": [0, 0, 1, 0],
                          "m": [0.6, 3.5, 1.2, 1.0], "n": [100, 20, 30, 5], "ead": [1e5, 3e4, 4e4, 5e3]})
    g3 = pd.DataFrame({"msd": [0, 4], "n": [7, 3], "ead": [9e3, 2e3]})
    inst = pd.DataFrame({"n": [50, 40], "ead": [5e5, 4e5], "pd": [0.05, 0.3]})
    for hr, mult in ((1.0, 2.0), (1.8, 1.5)):
        py, _ = portfolio.card_ecl(cells, g3, P, hr, mult, 0.7)
        out = js(f"C.cardBook({json.dumps(cells.to_dict(orient='list'))},{json.dumps(g3.to_dict(orient='list'))},"
                 f"{json.dumps(cum)},{hr},{mult},0.7,{portfolio.CARD['rate']})")
        assert out["total"] == pytest.approx(py["total"], rel=1e-9)
        assert out["n"]["2"] == py["n"][2]
        pi = portfolio.inst_ecl(inst, hr, mult, 0.7)
        oi = js(f"C.instBook({json.dumps(inst.to_dict(orient='list'))},{hr},{mult},0.7,{portfolio.INST['rate']},{portfolio.INST['term']})")
        assert oi["total"] == pytest.approx(pi["total"], rel=1e-9)
        kc = js(f"C.cardCapital({json.dumps(cells.to_dict(orient='list'))},{json.dumps(cum)},{hr},0.7)")
        assert kc == pytest.approx(portfolio.card_capital(cells, P, hr, 0.7), rel=1e-9)
        ki = js(f"C.instCapital({json.dumps(inst.to_dict(orient='list'))},{hr},0.7,{portfolio.INST['term']})")
        assert ki == pytest.approx(portfolio.inst_capital(inst, hr, 0.7), rel=1e-9)


def test_published_books_match_published_results():
    site = ROOT / "results" / "site.json"
    if not site.exists():
        pytest.skip("results not built")
    d = json.loads(site.read_text())
    p, c = d["portfolio"], d["portfolio"]["cells"]
    a = p["assumptions"]
    for name in ("base", "adverse"):
        s = p["scenarios"][name]
        out = js(f"(()=>{{const d=require({json.dumps(str(site))}).portfolio; const c=d.cells; const a=d.assumptions;"
                 f"return C.cardBook(c.card,c.card_default,c.markov_cum,{s['hr_card']},a.multiple,a.card.lgd,a.card.eir).total}})()")
        assert out == pytest.approx(s["card"]["total"], rel=1e-5)
        oi = js(f"(()=>{{const d=require({json.dumps(str(site))}).portfolio; const c=d.cells; const a=d.assumptions;"
                f"return C.instBook(c.instalment,{s['hr_inst']},a.multiple,a.instalment.lgd,a.instalment.eir,a.instalment.term_months).total}})()")
        assert oi == pytest.approx(s["instalment"]["total"], rel=1e-5)
