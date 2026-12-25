"""The Duong rate fit, alone and compared with Arps curves. See preview/docs/duong-rate-fit.md."""

from collections.abc import Iterable
from datetime import date

from wellkit.decline import ArpsRateCandidate, RateCurveComparison

from ._boundary import public as _public
from ._kernels import comparison as _comparison
from ._kernels.duong import DuongRateFit, DuongRateOptions, fit_duong as _fit_duong

__all__ = ["DuongRateCandidate", "DuongRateFit", "DuongRateOptions", "compare_monthly_rate_curves",
           "fit_monthly_rate_duong"]

DuongRateCandidate = _comparison.DuongRateCandidate


def fit_monthly_rate_duong(
    reports, *, history_start: date, cutoff: date, options: DuongRateOptions,
    start: date | None = None, stop: date | None = None,
    weights: Iterable[tuple[date, float]] | None = None,
    as_of: date | None = None,
) -> DuongRateFit:
    """Fit an explicitly anchored Duong curve to monthly active rates.

    The arguments are those of ``wellkit.decline.fit_monthly_rate_window``.
    """
    return _fit_duong(
        reports, history_start=history_start, cutoff=cutoff, options=options,
        start=start, stop=stop, weights=weights, as_of=as_of)


def compare_monthly_rate_curves(
    reports, *, history_start: date, test_start: date, test_stop: date,
    candidates: Iterable[ArpsRateCandidate | DuongRateCandidate],
    test_weights: Iterable[tuple[date, float]] | None = None, start: date | None = None,
    weights: Iterable[tuple[date, float]] | None = None,
    as_of: date | None = None,
) -> RateCurveComparison:
    """``wellkit.decline.compare_monthly_rate_curves``, which also takes ``DuongRateCandidate``."""
    return _comparison.compare(
        reports, history_start=history_start, test_start=test_start, test_stop=test_stop,
        candidates=candidates, test_weights=test_weights, start=start, weights=weights,
        as_of=as_of)


for _record in (DuongRateOptions, DuongRateFit):
    _record.__module__ = __name__
DuongRateCandidate.__module__ = __name__

_public(__name__)
