"""Scoring API: PD, points, risk band and the three main reasons for a decline.

    uvicorn crx.api:app --port 8000
    curl -X POST localhost:8000/score -H "Content-Type: application/json" \
         -d '{"fico_n": 690, "dti_n": 22, "revenue": 52000, "loan_amnt": 18000, "purpose": "debt_consolidation"}'

The model is the scorecard table exported by `python -m crx.cli application` (results/scorecard_model.json).
"""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field

MODEL = Path(os.environ.get("CRX_MODEL", Path(__file__).resolve().parents[1] / "results" / "scorecard_model.json"))
BANDS = [(600, "A"), (580, "B"), (560, "C"), (540, "D")]


class Applicant(BaseModel):
    fico_n: float = Field(ge=300, le=850)
    dti_n: float = Field(ge=0, le=1000)
    revenue: float = Field(ge=0)
    loan_amnt: float = Field(gt=0)
    purpose: str = "other"


def load(path: Path = MODEL) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def score(model: dict, a: dict) -> dict:
    pts = {}
    for v, spec in model["variables"].items():
        if spec["kind"] == "numeric":
            i = int(np.searchsorted(np.asarray(spec["breaks"], float), float(a[v]), side="right"))
            pts[v] = spec["points"][i]
        else:
            pts[v] = spec["points"].get(str(a[v]), spec["unseen"])
    total = model["base_points"] + sum(pts.values())
    pd_ = 1 / (1 + np.exp(-(model["platt"]["a"] + model["platt"]["b"] * total)))
    gaps = {v: model["variables"][v]["best"] - p for v, p in pts.items()}
    reasons = [v for v, _ in sorted(gaps.items(), key=lambda kv: -kv[1])][:3]
    band = next((b for c, b in BANDS if total >= c), "E")
    return {"points": int(total), "pd": float(pd_), "band": band, "points_by_variable": pts,
            "reasons": reasons, "approve": bool(pd_ < model["cut"])}


app = FastAPI(title="Retail credit scorecard")
_model = None


@app.post("/score")
def score_endpoint(a: Applicant) -> dict:
    global _model
    if _model is None:
        _model = load()
    return score(_model, a.model_dump())


@app.get("/health")
def health() -> dict:
    return {"ok": MODEL.exists()}
