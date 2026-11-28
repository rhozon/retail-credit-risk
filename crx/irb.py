"""Basel IRB capital for retail exposures (Basel Framework CRE31.14-31.16).

K = LGD * N[ G(PD) / sqrt(1-R) + sqrt(R/(1-R)) * G(0.999) ] - PD * LGD, with no maturity adjustment
for retail; risk-weighted assets = 12.5 * K * EAD. Asset correlation R: 0.15 for residential mortgages,
0.04 for qualifying revolving retail (QRRE) and, for other retail, a weighted average of 0.03 and 0.16
with weight (1 - exp(-35 PD)) / (1 - exp(-35)).
"""
import numpy as np
from scipy.stats import norm

G999 = norm.ppf(0.999)
CLASSES = ("mortgage", "qrre", "other")


def correlation(pd_, cls: str):
    if cls == "mortgage":
        return 0.15
    if cls == "qrre":
        return 0.04
    if cls == "other":
        w = (1 - np.exp(-35 * np.asarray(pd_, float))) / (1 - np.exp(-35))
        return 0.03 * w + 0.16 * (1 - w)
    raise ValueError(cls)


def capital_k(pd_, lgd, cls: str):
    """Capital per unit of exposure; PD of 1 (defaulted) gives 0 here, the provision covers it."""
    p = np.clip(np.asarray(pd_, float), 1e-12, 1.0)
    r = correlation(p, cls)
    cond = norm.cdf(norm.ppf(np.minimum(p, 1 - 1e-15)) / np.sqrt(1 - r) + np.sqrt(r / (1 - r)) * G999)
    k = np.asarray(lgd, float) * (cond - p)
    k = np.where(p >= 1.0, 0.0, k)
    return float(k) if np.ndim(k) == 0 else k


def risk_weight(pd_, lgd, cls: str):
    return 12.5 * capital_k(pd_, lgd, cls)


def rwa(pd_, lgd, ead, cls: str):
    return risk_weight(pd_, lgd, cls) * np.asarray(ead, float)
