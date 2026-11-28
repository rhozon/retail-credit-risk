"""Markov chain between arrears buckets, estimated from monthly account states."""
import numpy as np


def estimate(seq, n_states: int, absorbing=None):
    """Transition matrix from rows of consecutive monthly states (rows are accounts, columns months)."""
    seq = np.asarray(seq, int)
    counts = np.zeros((n_states, n_states))
    for a, b in zip(seq[:, :-1].ravel(), seq[:, 1:].ravel()):
        counts[a, b] += 1
    if absorbing is not None:
        counts[absorbing] = 0
        counts[absorbing, absorbing] = 1
    tot = counts.sum(1, keepdims=True)
    P = np.divide(counts, tot, out=np.zeros_like(counts), where=tot > 0)
    for i in np.where(tot.ravel() == 0)[0]:
        P[i, i] = 1.0
    return P


def cumulative_default(P, start: int, months: int, default_state: int):
    """Probability of having reached the default state within 1..months months, from `start`."""
    out = np.empty(months)
    v = np.zeros(len(P))
    v[start] = 1.0
    for t in range(months):
        v = v @ P
        out[t] = v[default_state]
    return out
