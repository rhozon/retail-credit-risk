"""Expected credit loss in three stages (IFRS 9; in Brazil, CMN Resolution 4,966).

Stage 1: losses from defaults in the next 12 months; stage 2: over the remaining life; stage 3
(defaulted, 90 days or more past due): LGD x EAD, here with a minimum provision floor as in the
Annex I tables of BCB Resolution 352. Cash flows are discounted at the effective interest rate.
"""
import numpy as np


def marginal_from_cumulative(cum):
    """Unconditional probability of defaulting in each period, from the cumulative default curve."""
    cum = np.asarray(cum, float)
    return np.diff(np.concatenate([[0.0], cum]), axis=-1)


def ecl_amount(marginal_pd, ead, lgd, annual_rate: float, horizon=None) -> float:
    """sum_t q_t * LGD * EAD_t / (1+r)^(t/12), t = 1..horizon months (all months if horizon is None)."""
    q = np.asarray(marginal_pd, float)
    e = np.asarray(ead, float)
    n = len(q) if horizon is None else min(horizon, len(q))
    t = np.arange(1, n + 1)
    df = (1.0 + annual_rate) ** (-t / 12.0)
    lgd_t = np.broadcast_to(np.asarray(lgd, float), q.shape)[:n]
    return float(np.sum(q[:n] * lgd_t * e[:n] * df))


def assign_stage(pd_life_now, pd_life_orig, dpd, multiple: float = 2.0, abs_threshold: float = 1.0):
    """Stage 3 at 90+ days past due; stage 2 at 30+ days (backstop), or when lifetime PD has grown by
    more than `multiple` times since origination, or exceeds an absolute level; stage 1 otherwise."""
    now = np.asarray(pd_life_now, float)
    orig = np.asarray(pd_life_orig, float)
    d = np.asarray(dpd, float)
    sicr = (now > multiple * np.maximum(orig, 1e-12)) | (now > abs_threshold) | (d >= 30)
    return np.where(d >= 90, 3, np.where(sicr, 2, 1))


def stage3_provision(lgd_model, ead, floor):
    """Provision for defaulted exposures: the larger of the model LGD and the regulatory floor."""
    return np.maximum(np.asarray(lgd_model, float), np.asarray(floor, float)) * np.asarray(ead, float)
