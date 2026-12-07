"""
Runs inside SageMath. Searches for the parameter that achieves a target
lambda (ITP for n, q, sigma; linear scan for k). The entire search runs in one
Sage process and no point is estimated twice.
"""
import sys
import json
import math
import os
from functools import lru_cache

ESTIMATOR_PATH = os.environ.get(
    "ESTIMATOR_PATH",
    "/home/crc-user/Downloads/master-degree/my-master/implementations/Cryptanlaysis/lattice-estimator",
)
sys.path.insert(0, ESTIMATOR_PATH)
from estimator import *  # noqa


# ── distribution helpers (same logic as worker.py) ───────────────────────────

def build_secret_dist(secret_distribution, eta=None):
    sd = secret_distribution.lower()
    if sd == "centred_binomial":
        if eta is None:
            raise ValueError("eta required for centred_binomial")
        return ND.CenteredBinomial(eta)
    if sd == "binary":
        return ND.Binary
    if sd == "gaussian":
        return None  # caller uses same as Xe
    return ND.Ternary  # ternary / uniform / default


def build_error_dist(sigma=None, q=None, alpha=None, eta=None, secret_distribution="ternary"):
    if secret_distribution.lower() == "centred_binomial":
        return ND.CenteredBinomial(eta)
    if sigma is not None and sigma > 0:
        return ND.DiscreteGaussian(float(sigma))
    if alpha is not None and alpha > 0:
        return ND.DiscreteGaussian(float(alpha) * float(q))
    raise ValueError("sigma or alpha required")


def build_params(n, q, sigma, alpha, eta, secret_distribution, m, scheme, k):
    effective_n = n * int(k) if scheme == "MLWE" else n
    sd = secret_distribution.lower()

    Xs = build_secret_dist(sd, eta=eta)
    Xe = build_error_dist(sigma=sigma, q=q, alpha=alpha, eta=eta, secret_distribution=sd)
    if Xs is None:
        Xs = Xe  # gaussian secret = same as error

    kwargs = dict(n=effective_n, q=q, Xs=Xs, Xe=Xe)
    if m is not None:
        kwargs["m"] = int(m)
    return LWE.Parameters(**kwargs)


def get_lambda(lwe_params):
    """Run the three attacks and return the minimum log2(rop)."""
    best = None
    for attack in (LWE.primal_usvp, LWE.dual_hybrid, LWE.primal_bdd):
        try:
            r = attack(lwe_params)
            rop = float(r["rop"])
            val = math.log2(rop) if rop > 0 else None
            if val is not None and (best is None or val < best):
                best = val
        except Exception:
            pass
    return best


@lru_cache(maxsize=None)
def estimate_for(n, q, sigma, alpha, eta, secret_distribution, m, scheme, k):
    try:
        p = build_params(n, q, sigma, alpha, eta, secret_distribution, m, scheme, k)
        return get_lambda(p)
    except Exception:
        return None


# ── ITP search ────────────────────────────────────────────────────────────────

def itp_search(lam, domain, target, transform, to_index):
    """Return the first index i with lam(domain[i]) >= target, or None.

    domain must be ordered so that lambda increases along it. ITP (Oliveira &
    Takahashi, ACM TOMS 2021) interpolates between the bracket ends (in
    transform(x), mapped back with to_index), then pulls the guess towards the
    midpoint, so it needs at most one step more than bisection. Both neighbours
    of the answer get evaluated on the way.
    """
    def g(i):
        val = lam(domain[i])
        return -math.inf if val is None else val - target

    lo, hi = 0, len(domain) - 1
    g_lo, g_hi = g(lo), g(hi)
    if g_hi < 0:
        return None
    if g_lo >= 0:
        return lo

    eps = 0.5                                   # stop when the bracket is one step wide
    k1, k2 = 0.2 / (hi - lo), 2.0               # standard ITP hyper-parameters
    n_max = math.ceil(math.log2((hi - lo) / (2 * eps))) + 1
    j = 0
    while hi - lo > 1:
        x_half = (lo + hi) / 2
        r = eps * 2 ** (n_max - j) - (hi - lo) / 2
        delta = k1 * (hi - lo) ** k2
        x_f = x_half                            # bisect if an end is infinite or failed
        if math.isfinite(g_lo) and math.isfinite(g_hi):
            t_lo, t_hi = transform(domain[lo]), transform(domain[hi])
            x_f = to_index(t_hi - g_hi * (t_hi - t_lo) / (g_hi - g_lo))
            x_f = min(max(x_f, lo), hi)
        sgn = 1 if x_half >= x_f else -1
        x_t = x_f + sgn * delta if delta <= abs(x_half - x_f) else x_half
        x_itp = x_t if abs(x_t - x_half) <= r else x_half - sgn * r
        i = min(max(int(round(x_itp)), lo + 1), hi - 1)
        g_i = g(i)
        if g_i >= 0:
            hi, g_hi = i, g_i
        else:
            lo, g_lo = i, g_i
        j += 1
    return hi


# ── per-parameter search ──────────────────────────────────────────────────────

def find_n(target, scheme, q, sigma, alpha, eta, secret_distribution, m, k):
    """Find minimum n (a power of two for RLWE/MLWE) that hits target."""
    def lam(n_val):
        return estimate_for(n_val, q, sigma, alpha, eta, secret_distribution, m, scheme, k)

    if scheme in ("RLWE", "MLWE"):
        domain = [2**e for e in range(6, 13)]            # 64 ... 4096
        to_index = lambda v: math.log2(v) - 6
    else:
        domain = range(64, 4097)
        to_index = lambda v: v - 64

    i = itp_search(lam, domain, target, float, to_index)
    if i is None:
        return None, None, None, "No solution found: even n=4096 does not reach target λ"
    lam_below = lam(domain[i - 1]) if i > 0 else None
    return domain[i], lam(domain[i]), lam_below, None


def find_k(target, scheme, n, q, sigma, alpha, eta, secret_distribution, m):
    """Find minimum k (module rank) for MLWE. Answers are small, so scan upwards."""
    for k in range(1, 17):
        val = estimate_for(n, q, sigma, alpha, eta, secret_distribution, m, scheme, k)
        if val is not None and val >= target:
            lam_below = estimate_for(n, q, sigma, alpha, eta, secret_distribution, m, scheme, k - 1) if k > 1 else None
            return k, val, lam_below, None
    return None, None, None, "No solution found: even k=16 does not reach target λ"


def find_sigma(target, scheme, n, q, alpha, eta, secret_distribution, m, k):
    """Find minimum sigma in [0.5, 30] in steps of 0.1."""
    domain = [round(0.5 + i / 10, 1) for i in range(296)]

    def lam(s):
        return estimate_for(n, q, s, alpha, eta, secret_distribution, m, scheme, k)

    # lambda is nearly linear in log(sigma)
    i = itp_search(lam, domain, target, math.log, lambda v: (math.exp(v) - 0.5) * 10)
    if i is None:
        return None, None, None, "No solution: even σ=30 does not reach target λ"
    lam_below = lam(domain[i - 1]) if i > 0 else None
    return domain[i], lam(domain[i]), lam_below, None


def find_q(target, scheme, n, sigma, alpha, eta, secret_distribution, m, k):
    """Find maximum q in [1024, 2^18] that still achieves target.
    Larger q is less secure, so the domain runs downwards.
    """
    lo, hi = 1024, 2**18
    domain = range(hi, lo - 1, -1)

    def lam(q_val):
        return estimate_for(n, q_val, sigma, alpha, eta, secret_distribution, m, scheme, k)

    # lambda is nearly linear in log(q)
    i = itp_search(lam, domain, target, lambda v: -math.log(v), lambda v: hi - math.exp(-v))
    if i is None:
        return None, None, None, f"No solution: q={lo} (most secure in range) does not reach target λ={target}"
    # domain[i - 1] is q + 1; there is none when the answer is the top of the range
    lam_above = lam(domain[i - 1]) if i > 0 else None
    return domain[i], lam(domain[i]), lam_above, None


# ── main ──────────────────────────────────────────────────────────────────────

def run(params_json):
    p = json.loads(params_json)

    target   = float(p["target_lambda"])
    find_param = p["find_param"]
    scheme   = p["scheme"].upper()
    known    = p.get("known", {})

    q     = known.get("q")
    n     = known.get("n")
    sigma = known.get("sigma")
    alpha = known.get("alpha")
    eta   = known.get("eta")
    m     = known.get("m")
    k     = known.get("k", 1)
    sd    = known.get("secret_distribution", "ternary")

    warnings = []
    if scheme == "RLWE":
        warnings.append("RLWE is estimated through an LWE-style model.")

    if find_param == "n":
        found, lam_found, lam_below, err = find_n(target, scheme, q, sigma, alpha, eta, sd, m, k)
        verify_label = "n − 1"
    elif find_param == "k":
        found, lam_found, lam_below, err = find_k(target, scheme, n, q, sigma, alpha, eta, sd, m)
        verify_label = "k − 1"
    elif find_param == "sigma":
        found, lam_found, lam_below, err = find_sigma(target, scheme, n, q, alpha, eta, sd, m, k)
        verify_label = "σ − 0.1"
    elif find_param == "q":
        found, lam_found, lam_below, err = find_q(target, scheme, n, sigma, alpha, eta, sd, m, k)
        verify_label = "q + 1"
    else:
        print(json.dumps({"error": f"Unknown find_param: {find_param}"}))
        return

    if err:
        print(json.dumps({"error": err, "warnings": warnings}))
        return

    complete = {**known, find_param: found, "scheme": scheme}

    output = {
        "found_param":  find_param,
        "found_value":  found,
        "verification": {
            # inf (estimator saturated) is not valid JSON, so report it as None
            "at_found":       round(lam_found, 2) if lam_found and math.isfinite(lam_found) else None,
            # rounded down, so a value just under the target is not shown as reaching it
            "at_step_below":  math.floor(lam_below * 100) / 100 if lam_below and math.isfinite(lam_below) else None,
            "step_below_label": verify_label,
        },
        "parameters_complete": complete,
        "warnings": warnings,
    }
    print(json.dumps(output))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "No parameters provided"}))
        sys.exit(1)
    run(sys.argv[1])
