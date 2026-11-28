"""The scoring API on a two-variable scorecard."""
import json

import pytest

from crx import api

MODEL = {"base_points": 500, "cut": 0.2, "platt": {"a": 6.0, "b": -0.0125},
         "variables": {"fico_n": {"kind": "numeric", "breaks": [680, 720], "points": [-10, 5, 25], "best": 25},
                       "purpose": {"kind": "categorical", "points": {"car": 10, "other": -8}, "unseen": -8, "best": 10}}}


def test_score_adds_points_and_explains_the_gap():
    out = api.score(MODEL, {"fico_n": 700, "purpose": "wedding"})
    assert out["points"] == 500 + 5 - 8
    assert out["reasons"][:2] == ["fico_n", "purpose"]          # lost 20 and 18 points
    assert out["pd"] == pytest.approx(1 / (1 + __import__("math").exp(-(6.0 - 0.0125 * 497))))
    assert out["band"] == "E"


def test_endpoint_validates_and_scores(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    p = tmp_path / "m.json"
    full = dict(MODEL)
    full["variables"] = dict(MODEL["variables"], dti_n={"kind": "numeric", "breaks": [20], "points": [3, -3], "best": 3},
                             revenue={"kind": "numeric", "breaks": [60000], "points": [-2, 4], "best": 4},
                             loan_amnt={"kind": "numeric", "breaks": [15000], "points": [2, -6], "best": 2})
    p.write_text(json.dumps(full))
    monkeypatch.setattr(api, "_model", api.load(p))
    c = TestClient(api.app)
    r = c.post("/score", json={"fico_n": 750, "dti_n": 10, "revenue": 80000, "loan_amnt": 5000, "purpose": "car"})
    assert r.status_code == 200 and r.json()["points"] == 500 + 25 + 10 + 3 + 4 + 2
    assert c.post("/score", json={"fico_n": 100, "dti_n": 10, "revenue": 1, "loan_amnt": 1}).status_code == 422
