"""
Decryption failure probability of a Kyber-style public-key encryption built on
LWE, RLWE or MLWE. The lattice-estimator computes only security, not this.

Model (Lindner-Peikert / Kyber, one message bit per coefficient):
    public key  b  = A s + e
    ciphertext  u  = A^T r + e1   (optionally compressed to du bits)
                v  = b^T r + e2 + round(q/2) m   (optionally compressed to dv bits)
    decryption  v - s^T u = round(q/2) m + eps,
    eps = e^T r - s^T (e1 + cu) + e2 + cv
The inner products have N = n*k terms (k = 1 for LWE and RLWE). A message bit
is wrong when |eps| > q/4. The distribution of eps is computed exactly by
convolution, as in the Kyber specification's failure script (no Gaussian or
Chernoff approximation, whose tails are far off at 2^-100 and below).

s, e and r follow the secret distribution with the first noise parameter;
e1 and e2 follow the error distribution with the second (eta2 for Kyber).
The message has n bits for RLWE and MLWE, and 256 bits for plain LWE.
Results are per coefficient (p) and per message (delta = 1-(1-p)^bits).
"""
import math
from math import comb

import numpy as np

LWE_MESSAGE_BITS = 256


class Dist:
    """A distribution on the integers lo..lo+len(p)-1."""

    def __init__(self, lo, p):
        self.lo = int(lo)
        self.p = np.asarray(p, dtype=np.float64)

    def __add__(self, other):          # distribution of X + Y
        return Dist(self.lo + other.lo, np.convolve(self.p, other.p))

    def times(self, other):            # distribution of X * Y
        out = {}
        for i, a in enumerate(self.p):
            if a == 0.0:
                continue
            x = self.lo + i
            for j, b in enumerate(other.p):
                if b == 0.0:
                    continue
                v = x * (other.lo + j)
                out[v] = out.get(v, 0.0) + a * b
        lo, hi = min(out), max(out)
        arr = np.zeros(hi - lo + 1)
        for v, pr in out.items():
            arr[v - lo] = pr
        return Dist(lo, arr)

    def sum_of(self, count):           # distribution of X_1 + ... + X_count
        result, base = None, self
        while count:
            if count & 1:
                result = base if result is None else result + base
            count >>= 1
            if count:
                base = base + base
        return result

    def tail(self, bound):             # Pr[|X| > bound]
        xs = np.arange(self.lo, self.lo + len(self.p))
        return float(self.p[np.abs(xs) > bound].sum())


def centred_binomial(eta):
    return Dist(-eta, [comb(2 * eta, eta + x) / 4 ** eta for x in range(-eta, eta + 1)])


def discrete_gaussian(sigma):
    t = max(1, math.ceil(14 * sigma))            # mass beyond 14 sigma is < 2^-140
    w = np.exp(-np.arange(-t, t + 1) ** 2 / (2 * sigma * sigma))
    return Dist(-t, w / w.sum())


def compression_error(q, d):
    """Distribution of Decompress(Compress(x, d), d) - x for x uniform mod q."""
    if d is None or 2 ** d >= q:
        return Dist(0, [1.0])
    errs = {}
    for x in range(q):
        y = ((x << (d + 1)) + q) // (2 * q) % 2 ** d       # Compress: round half up
        c = ((2 * q * y + 2 ** d) >> (d + 1)) - x            # Decompress, minus x
        c %= q
        if c > q // 2:
            c -= q
        errs[c] = errs.get(c, 0) + 1
    lo, hi = min(errs), max(errs)
    arr = np.zeros(hi - lo + 1)
    for c, cnt in errs.items():
        arr[c - lo] = cnt / q
    return Dist(lo, arr)


def _dist(kind, eta, sigma):
    if kind == "centred_binomial":
        return centred_binomial(int(eta))
    if kind == "binary":
        return Dist(0, [0.5, 0.5])
    if kind in ("ternary", "uniform"):        # the estimator uses ternary for both
        return Dist(-1, [1 / 3, 1 / 3, 1 / 3])
    return discrete_gaussian(float(sigma))


def failure_probability(scheme, n, q, k=None, secret_distribution="ternary",
                        eta=None, eta2=None, sigma=None, alpha=None,
                        du=None, dv=None, **_):
    """Return log2 of the per-coefficient and per-message failure probability."""
    if sigma is None and alpha is not None:
        sigma = alpha * q
    count = n * (k or 1) if scheme == "MLWE" else n
    cb = secret_distribution == "centred_binomial"

    secret = _dist(secret_distribution, eta, sigma)          # s and r
    if cb:
        noise1 = secret                                        # e, same as s
        noise2 = centred_binomial(int(eta2 or eta))            # e1, e2
    else:
        if sigma is None:
            raise ValueError("sigma or alpha is needed for the failure probability")
        noise1 = noise2 = discrete_gaussian(float(sigma))      # e, e1, e2
        if secret_distribution == "gaussian":
            secret = noise1

    cu = compression_error(q, du)
    cv = compression_error(q, dv)

    eps = (noise1.times(secret).sum_of(count)                  # e^T r
           + secret.times(noise2 + cu).sum_of(count)            # s^T (e1 + cu), symmetric
           + noise2 + cv)                                       # e2 + cv
    p = eps.tail(q / 4)
    bits = LWE_MESSAGE_BITS if scheme == "LWE" else n
    delta = -math.expm1(bits * math.log1p(-p)) if p < 1 else 1.0

    def lg(x):
        return round(math.log2(x), 1) if x > 0 else None

    return {
        "log2_p_coefficient": lg(p),
        "log2_delta": lg(delta),
        "message_bits": bits,
        "compressed": du is not None or dv is not None,
    }
