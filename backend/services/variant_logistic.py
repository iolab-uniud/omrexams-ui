import numpy as np
from scipy.linalg import helmert
from scipy.optimize import minimize
from scipy.special import expit, logsumexp, ndtri
from scipy.stats import chi2, qmc


LOGISTIC_YEARS_TOP = 3
DRAW_POWER = 13
MIN_ESS = 512


def _posterior(design, successes, totals):
    precision = np.ones(design.shape[1])
    precision[0] = 1 / 2.5**2

    def objective(coef):
        linear = design @ coef
        loss = totals @ np.logaddexp(0, linear) - successes @ linear + (precision * coef) @ coef / 2
        gradient = design.T @ (totals * expit(linear) - successes) + precision * coef
        return loss, gradient

    def hessian(coef):
        linear = design @ coef
        weights = totals * expit(linear) * expit(-linear)
        return (design.T * weights) @ design + np.diag(precision)

    mode = minimize(objective, np.zeros(design.shape[1]), jac=True, hess=hessian, method="trust-exact")
    if not np.all(np.isfinite(mode.x)) or np.linalg.norm(objective(mode.x)[1], ord=np.inf) > 1e-4:
        return None

    # Heavy-tailed importance proposal around the mode; weights target the actual posterior.
    factor = np.linalg.cholesky(np.linalg.inv(hessian(mode.x))) * 1.15
    dimension = design.shape[1]
    uniforms = qmc.Sobol(d=dimension + 1, scramble=True, seed=743).random_base2(DRAW_POWER)
    uniforms = np.clip(uniforms, np.finfo(float).eps, 1 - np.finfo(float).eps)
    df = 7
    standardized = ndtri(uniforms[:, :-1]) * np.sqrt(df / chi2.ppf(uniforms[:, -1:], df))
    draws = mode.x + np.einsum("ij,kj->ik", standardized, factor)
    linear = np.einsum("ij,kj->ik", draws, design)
    target = -(np.einsum("ij,j->i", np.logaddexp(0, linear), totals)
               - np.einsum("ij,j->i", linear, successes)
               + np.einsum("ij,j->i", draws**2, precision) / 2)
    proposal = -(df + dimension) / 2 * np.log1p(np.sum(standardized**2, axis=1) / df)
    log_weights = target - proposal
    weights = np.exp(log_weights - logsumexp(log_weights))
    ess = float(1 / np.sum(weights**2))
    return (draws, weights, ess) if np.isfinite(ess) and ess >= MIN_ESS else None


def _gap_summary(gaps, weights):
    order = np.argsort(gaps)
    return {
        "gap": float(np.sum(weights * gaps)),
        "interval": np.interp([0.025, 0.975], np.cumsum(weights[order]), gaps[order]).tolist(),
    }


def logistic_comparisons(by_variant, pairs, delta):
    """Fit one additive, regularized model per group; standardize within joint support."""
    eligible = {}
    results = {}
    for pair in pairs:
        a, b = key = pair["a"], pair["b"]
        counts_a, counts_b = by_variant.get(a, {}), by_variant.get(b, {})
        support = sorted(counts_a.keys() & counts_b.keys())
        if pair["status"] in ("overlap", "insufficient"):
            results[key] = {"status": pair["status"]}
        elif not counts_a or not counts_b:
            results[key] = {"status": "missing_covariates"}
        elif not support:
            results[key] = {"status": "no_joint_support"}
        else:
            eligible[key] = support
    if not eligible:
        return results

    variants = sorted(v for v, cells in by_variant.items() if cells)
    courses = sorted({course for v in variants for course, _ in by_variant[v]})
    years = sorted({year for v in variants for _, year in by_variant[v]})

    def contrasts(levels):
        if len(levels) == 1:
            return {levels[0]: np.empty(0)}
        return dict(zip(levels, helmert(len(levels)).T))

    variant_code, course_code, year_code = map(contrasts, (variants, courses, years))

    def row(variant, course, year):
        return np.concatenate(([1.0], variant_code[variant], course_code[course], year_code[year]))

    cells = [(v, *stratum, data) for v in variants for stratum, data in sorted(by_variant[v].items())]
    design = np.array([row(v, course, year) for v, course, year, _ in cells])
    successes = np.array([data["correct"] for *_, data in cells])
    totals = np.array([data["n"] for *_, data in cells])
    posterior = _posterior(design, successes, totals)
    if posterior is None:
        results.update({key: {"status": "numerical_uncertainty"} for key in eligible})
        return results

    draws, weights, ess = posterior
    for (a, b), support in eligible.items():
        n_a = sum(by_variant[a][s]["n"] for s in support)
        n_b = sum(by_variant[b][s]["n"] for s in support)
        standard_weights = np.array([(by_variant[a][s]["n"] + by_variant[b][s]["n"]) / (n_a + n_b)
                                     for s in support])
        a_design = np.array([row(a, *s) for s in support])
        b_design = np.array([row(b, *s) for s in support])
        differences = expit(np.einsum("ij,kj->ik", draws, a_design)) - expit(np.einsum("ij,kj->ik", draws, b_design))
        gaps = np.sum(differences * standard_weights, axis=1)
        results[a, b] = {
            "status": "estimated", **_gap_summary(gaps, weights),
            "prob_a_harder": float(weights[gaps < 0].sum()),
            "prob_a_beyond_delta": float(weights[gaps < -delta].sum()),
            "prob_b_beyond_delta": float(weights[gaps > delta].sum()),
            "shared_strata": len(support), "shared_n_a": n_a, "shared_n_b": n_b,
            "complete_n_a": sum(cell["n"] for cell in by_variant[a].values()),
            "complete_n_b": sum(cell["n"] for cell in by_variant[b].values()),
            "effective_draws": ess,
            "strata": [
                {"course": course, "years": years, "n_a": by_variant[a][course, years]["n"],
                 "n_b": by_variant[b][course, years]["n"], **_gap_summary(stratum_gaps, weights)}
                for (course, years), stratum_gaps in zip(support, differences.T)
            ],
        }
    return results
