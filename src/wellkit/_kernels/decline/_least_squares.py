"""Shared bounded least-squares checks for decline fits."""

from ..._errors import WellkitError


def dependencies(label):
    try:
        import numpy as np
        import scipy
        from scipy.optimize import least_squares
    except ImportError as exc:
        raise WellkitError(
            f"{label} requires NumPy and SciPy. Reinstall Wellkit with its dependencies.",
            code="missing_dependency",
        ) from exc
    return np, scipy, least_squares


def _run(np, least_squares, residuals, x0, bounds, *, label, loss, scale, max_nfev,
         tolerance, method="trf"):
    try:
        return least_squares(
            residuals, x0, bounds=bounds, method=method, jac="2-point", x_scale=None,
            ftol=tolerance, xtol=tolerance, gtol=tolerance, max_nfev=max_nfev,
            loss=loss, f_scale=scale,
        )
    except WellkitError:
        raise
    except (ValueError, ArithmeticError, np.linalg.LinAlgError) as exc:
        raise WellkitError(f"{label} failed: {exc}", code="fit_failed") from exc


def _finite_result(np, opt):
    return (np.all(np.isfinite(opt.x)) and np.all(np.isfinite(opt.fun))
            and np.isfinite(opt.cost) and np.isfinite(opt.optimality))


def solve(np, least_squares, residuals, x0, bounds, *, label, loss, scale, max_nfev,
          tolerance=1e-8):
    opt = _run(np, least_squares, residuals, x0, bounds, label=label, loss=loss, scale=scale,
               max_nfev=max_nfev, tolerance=tolerance)
    if not opt.success or not _finite_result(np, opt):
        raise WellkitError(f"{label} failed (status {opt.status}): {opt.message}", code="fit_failed")
    return opt
