"""Scorecard scaling, discrimination, calibration and stability measures.

Points: score = offset + factor * ln(odds good:bad), factor = PDO / ln 2, so the score rises by PDO
points every time the odds double; with PDO 20 and 600 points at odds of 50:1.
"""
import numpy as np
from scipy import stats

PDO, BASE_POINTS, BASE_ODDS = 20.0, 600.0, 50.0
FACTOR = PDO / np.log(2.0)
OFFSET = BASE_POINTS - FACTOR * np.log(BASE_ODDS)


def points_from_pd(pd_):
    p = np.clip(np.asarray(pd_, float), 1e-12, 1 - 1e-12)
    return OFFSET + FACTOR * np.log((1 - p) / p)


def pd_from_points(points):
    return 1.0 / (1.0 + np.exp((np.asarray(points, float) - OFFSET) / FACTOR))


def auc(y, s) -> float:
    """Probability that a bad scores above a good (ties count half): Mann-Whitney."""
    y = np.asarray(y).astype(bool)
    r = stats.rankdata(s)
    n1, n0 = y.sum(), (~y).sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def gini(y, s) -> float:
    return 2 * auc(y, s) - 1


def ks(y, s) -> float:
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, float)
    grid = np.unique(s)
    fb = np.searchsorted(np.sort(s[y]), grid, side="right") / y.sum()
    fg = np.searchsorted(np.sort(s[~y]), grid, side="right") / (~y).sum()
    return float(np.max(np.abs(fb - fg)))


def brier(y, p) -> float:
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def _placements(y, s):
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, float)
    pos, neg = s[y], s[~y]
    m, n = len(pos), len(neg)
    allr = stats.rankdata(np.r_[pos, neg])
    rp, rn = stats.rankdata(pos), stats.rankdata(neg)
    v10 = (allr[:m] - rp) / n          # share of goods each bad beats
    v01 = 1.0 - (allr[m:] - rn) / m    # share of bads that beat each good
    return v10, v01


def delong_test(y, s1, s2) -> dict:
    """DeLong, DeLong and Clarke-Pearson (1988) test for two correlated AUCs (fast placements)."""
    a10, a01 = _placements(y, s1)
    b10, b01 = _placements(y, s2)
    m, n = len(a10), len(a01)
    auc1, auc2 = a10.mean(), b10.mean()
    s10 = np.cov(np.vstack([a10, b10]))
    s01 = np.cov(np.vstack([a01, b01]))
    cov = s10 / m + s01 / n
    var = cov[0, 0] + cov[1, 1] - 2 * cov[0, 1]
    z = 0.0 if var <= 0 else (auc1 - auc2) / np.sqrt(var)
    return {"auc1": float(auc1), "auc2": float(auc2), "var1": float(cov[0, 0]), "var2": float(cov[1, 1]),
            "diff": float(auc1 - auc2), "se": float(np.sqrt(max(var, 0))), "z": float(z),
            "p": float(2 * stats.norm.sf(abs(z)))}


def psi_from_shares(expected, actual, eps: float = 1e-6) -> float:
    e = np.clip(np.asarray(expected, float), eps, None)
    a = np.clip(np.asarray(actual, float), eps, None)
    return float(np.sum((a - e) * np.log(a / e)))


def psi(base, new, bins: int = 10) -> float:
    """Population stability index on deciles of the base sample (or on the categories, if few)."""
    base = np.asarray(base, float)
    new = np.asarray(new, float)
    u = np.unique(base)
    if len(u) <= bins:
        edges = np.r_[-np.inf, (u[:-1] + u[1:]) / 2, np.inf]
    else:
        edges = np.unique(np.r_[-np.inf, np.quantile(base, np.linspace(0, 1, bins + 1)[1:-1]), np.inf])
    e = np.histogram(base, edges)[0] / len(base)
    a = np.histogram(new, edges)[0] / len(new)
    return psi_from_shares(e, a)


def binomial_pvalue(n: int, d: int, pd_: float) -> float:
    """One-sided: chance of d or more defaults among n if the PD is right."""
    return float(stats.binom.sf(d - 1, n, pd_))


def jeffreys_pvalue(n: int, d: int, pd_: float) -> float:
    """Jeffreys test (ECB validation reporting): Beta(d+1/2, n-d+1/2) cdf at the PD; small = PD too low."""
    return float(stats.beta.cdf(pd_, d + 0.5, n - d + 0.5))


def spiegelhalter_z(y, p) -> float:
    y = np.asarray(y, float)
    p = np.clip(np.asarray(p, float), 1e-9, 1 - 1e-9)
    num = np.sum((y - p) * (1 - 2 * p))
    den = np.sqrt(np.sum((1 - 2 * p) ** 2 * p * (1 - p)))
    return float(num / den)


def hosmer_lemeshow(y, p, groups: int = 10) -> dict:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    q = np.unique(np.quantile(p, np.linspace(0, 1, groups + 1)))
    g = np.clip(np.searchsorted(q, p, side="right") - 1, 0, len(q) - 2)
    chi = 0.0
    for k in np.unique(g):
        m = g == k
        o, e, n = y[m].sum(), p[m].sum(), m.sum()
        chi += (o - e) ** 2 / max(e * (1 - e / n), 1e-12)
    df = len(np.unique(g)) - 2
    return {"chi2": float(chi), "df": int(df), "p": float(stats.chi2.sf(chi, df))}


def calibration_table(y, p, points, edges) -> list:
    """Observed against predicted bad rate by score band, with the binomial and Jeffreys tests."""
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    b = np.digitize(points, edges)
    rows = []
    for k in range(len(edges) + 1):
        m = b == k
        n = int(m.sum())
        if n == 0:
            continue
        d, pdm = int(y[m].sum()), float(p[m].mean())
        rows.append({"band": k, "n": n, "bads": d, "observed": d / n, "predicted": pdm,
                     "binomial_p": binomial_pvalue(n, d, pdm), "jeffreys_p": jeffreys_pvalue(n, d, pdm)})
    return rows
