"""Run the case end to end.

    python -m crx.cli all --data ~/data/credit-retail          # raw/ must hold the downloaded files
    python -m crx.cli portfolio --data ~/data/credit-retail    # one step

Steps: prep, scorecard (R), application, reject, behaviour, survival, vintage, macro, scr, checks, portfolio, monitor,
site.
"""
import argparse
import json
import subprocess
from pathlib import Path

from . import application, behaviour, checks, macro, monitor, portfolio, prep, reject, scr, survival, vintage

ROOT = Path(__file__).resolve().parents[1]
STEPS = ["prep", "scorecard", "application", "reject", "behaviour", "survival", "vintage", "macro", "scr", "checks",
         "portfolio", "monitor", "site"]


def run_step(step: str, data: Path, out: Path) -> None:
    raw, work = data / "raw", data / "work"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    if step == "prep":
        rep = {"lc": prep.contract_report(prep.prep_lc(raw, work), "lc"),
               "taiwan": prep.contract_report(prep.prep_taiwan(raw, work), "taiwan")}
        s = prep.prep_sba(raw, work)
        rep["sba"] = prep.contract_report(s.assign(gross=s["gross"], term=s["term"], rate=s["rate"]), "sba")
        (out / "data_quality.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    elif step == "scorecard":
        subprocess.run(["Rscript", str(ROOT / "R" / "scorecard.R"), str(work), str(out)], check=True)
    elif step == "application":
        application.run(work, out)
    elif step == "reject":
        reject.run(work, out, ROOT / "R")
    elif step == "behaviour":
        behaviour.run(work, out)
    elif step == "survival":
        survival.run(work, out, data / "fred", raw, ROOT / "R")
    elif step == "macro":
        macro.run(raw, out)
    elif step == "vintage":
        vintage.run(work, out)
    elif step == "checks":
        checks.run(work, raw, out)
    elif step == "scr":
        scr.run(raw, work, out)
    elif step == "portfolio":
        portfolio.run(work, out)
    elif step == "monitor":
        monitor.run(work, out)
    elif step == "site":
        from . import export
        export.build(out, out / "site.json")


def log_mlflow(out: Path, data: Path) -> None:
    """Key metrics of each run into a local MLflow store (optional)."""
    import mlflow
    mlflow.set_tracking_uri(f"sqlite:///{(data / 'work' / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("retail-credit-risk")
    a = json.loads((out / "application.json").read_text())
    with mlflow.start_run(run_name="champion-challenger"):
        for k in ("scorecard", "gbm"):
            for m in ("auc", "ks", "brier"):
                mlflow.log_metric(f"{k}_{m}", a["test"][k][m])
        mlflow.log_metric("delong_z", a["delong"]["z"])
        mlflow.log_artifact(str(out / "scorecard_model.json"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=STEPS + ["all"])
    ap.add_argument("--data", type=Path, default=Path.home() / "data" / "credit-retail")
    ap.add_argument("--out", type=Path, default=ROOT / "results")
    ap.add_argument("--mlflow", action="store_true")
    a = ap.parse_args()
    for s in (STEPS if a.step == "all" else [a.step]):
        print("step", s, flush=True)
        run_step(s, a.data.expanduser(), a.out)
    if a.mlflow:
        log_mlflow(a.out, a.data.expanduser())


if __name__ == "__main__":
    main()
