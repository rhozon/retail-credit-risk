"""Weight of evidence on given breaks, reason codes for a decline, and the profit of a cut-off."""
import numpy as np
import pandas as pd


def woe_table(x: pd.Series, y, breaks) -> pd.DataFrame:
    """WoE and IV per bin, bins [-inf, b1), [b1, b2), ..., [bk, inf) as in the R scorecard package."""
    y = np.asarray(y)
    idx = np.searchsorted(np.asarray(breaks, float), np.asarray(x, float), side="right")
    df = pd.DataFrame({"bin": idx, "y": y})
    g = df.groupby("bin")["y"].agg(["size", "sum"]).rename(columns={"size": "count", "sum": "bad"})
    g["good"] = g["count"] - g["bad"]
    db, dg = g["bad"] / g["bad"].sum(), g["good"] / g["good"].sum()
    g["woe"] = np.log(db / dg)
    g["bin_iv"] = (db - dg) * g["woe"]
    return g.reset_index()


def reason_codes(points: pd.DataFrame, best: dict, k: int = 3) -> list:
    """The k variables where the applicant lost most points against the best bin of each."""
    cols = list(points.columns)
    gap = np.column_stack([best[c] - points[c].to_numpy() for c in cols])
    order = np.argsort(-gap, axis=1, kind="stable")[:, :k]
    return [[cols[j] for j in row] for row in order]


def realised_profit(pd_, y, cut: float, gain: float, loss: float) -> float:
    ok = np.asarray(pd_) < cut
    y = np.asarray(y)
    return float(gain * np.sum(ok & (y == 0)) - loss * np.sum(ok & (y == 1)))


def profit_curve(pd_, y, gain: float, loss: float, grid=None) -> pd.DataFrame:
    """Approve when PD < cut: approval rate, bad rate among approved and realised profit per cut."""
    pd_ = np.asarray(pd_, float)
    y = np.asarray(y)
    grid = np.linspace(0, 1, 101) if grid is None else np.asarray(grid, float)
    order = np.argsort(pd_)
    ps, ys = pd_[order], y[order]
    n_ok = np.searchsorted(ps, grid, side="left")
    cb = np.r_[0, np.cumsum(ys)]
    bads = cb[n_ok]
    goods = n_ok - bads
    with np.errstate(invalid="ignore", divide="ignore"):
        br = np.where(n_ok > 0, bads / np.maximum(n_ok, 1), np.nan)
    return pd.DataFrame({"cut": grid, "approval": n_ok / len(pd_), "bad_rate": br,
                         "profit": gain * goods - loss * bads})
