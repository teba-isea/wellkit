"""Release-isolated comparison of monthly decline curves through the public rate fits."""

from builtins import RuntimeError as _SampleMismatch
from dataclasses import dataclass
from datetime import date
from json import dumps
from math import isfinite
from typing import Literal

from ..._errors import WellkitError
from ..._removed import refuse_moved_duong_candidate, refuses_removed_arguments
from ..._validation import _iterable
from ..comparison import (ComparisonFailure, ErrorMeasures, _candidates, _error_measures,
                          _items, _test_weights, _window)
from . import monthly_rate, non_arps_rate
from .arps_general import _state_at
from .duong import Duong
from .monthly_rate import MonthlyRateFit
from .non_arps_options import NonArpsRateOptions
from .ple import PLE
from .rate_time_window import RateTimeOptions
from .sepd import SEPD
from .transformed_rate import TransformedRateOptions
from ..._validation import point_out


@dataclass(frozen=True, kw_only=True)
class ArpsRateCandidate:
    """One ``fit_monthly_rate_window`` request: its options and its b or b_bounds."""

    label: str
    options: RateTimeOptions | TransformedRateOptions
    b: float | None = None
    b_bounds: tuple[float, float] | None = None


ArpsRateCandidate.__init__ = refuses_removed_arguments("decline.ArpsRateCandidate")(  # type: ignore[method-assign]
    ArpsRateCandidate.__init__)


@dataclass(frozen=True, kw_only=True)
class DeclineRateCandidate:
    """One Duong, SEPD or PLE request for comparison on held-out months."""

    label: str
    options: NonArpsRateOptions


@dataclass(frozen=True)
class RateEvaluationMonth:
    """One month of a comparison. Rates are active rates in bbl/d.

    ``age_days`` is the calendar midpoint in days from history_start. ``scored``
    says the month's rate is usable.
    """

    month: date
    available_on: date | None
    age_days: float
    observed_rate_bbl_day: float | None
    exclusion: str | None
    scored: bool


@dataclass(frozen=True)
class RatePrediction:
    """Predicted rate at the calendar midpoint of one test month, in bbl/d."""

    month: date
    rate_bbl_day: float


@dataclass(frozen=True)
class RateCurveOutcome:
    """One candidate. A failed candidate has no predictions, test months or errors."""

    label: str
    family: str
    method: str
    status: Literal["fitted", "failed"]
    failure: ComparisonFailure | None
    fit: MonthlyRateFit | None
    fit_months: tuple[date, ...]
    test_months: tuple[date, ...]
    predictions: tuple[RatePrediction, ...]
    errors: tuple[ErrorMeasures, ...]


@dataclass(frozen=True)
class RateCurveComparison:
    """Every declared candidate on the same months, in request order.

    history_rows are the months before test_start and test_rows the months from
    test_start up to test_stop. test_weights has one (month, weight) pair for
    each usable test month, and scored_months counts them, zero weights included.
    """

    history_start: date
    test_start: date
    test_stop: date
    history_rows: tuple[RateEvaluationMonth, ...]
    test_rows: tuple[RateEvaluationMonth, ...]
    test_weights: tuple[tuple[date, float], ...]
    scored_months: int
    outcomes: tuple[RateCurveOutcome, ...]
    families_not_requested: tuple[str, ...]


_FAMILIES = ("exponential", "harmonic", "hyperbolic", "duong", "sepd", "ple")
_FIT_FAILURES = ("insufficient_data", "fit_failed", "numeric_range", "invalid_origin")
_PREDICTION_FAILURES = ("numeric_range", "invalid_time", "before_anchor")


def _failure(stage, code, message, context=None, months=()):
    canonical = tuple((key, dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")))
                      for key, value in sorted((context or {}).items()))
    return ComparisonFailure(stage, code, message, months, canonical)


def _run_fit(candidate, common):
    """Fit one candidate. Return (fit, failure); a fit without a model has both."""
    try:
        arps = isinstance(candidate, ArpsRateCandidate)
        fit = monthly_rate.fit_monthly(
            **common, options=candidate.options, b=candidate.b if arps else None,
            b_bounds=candidate.b_bounds if arps else None)
    except WellkitError as error:
        if error.code not in _FIT_FAILURES:
            raise
        return None, _failure("fit", error.code, str(error), error.context)
    if fit.model is None:
        reasons = ", ".join((*fit.diagnostics, *fit.active_constraints))
        return fit, _failure("fit", fit.status, f"the fit has no model: {fit.status} ({reasons})")
    return fit, None


def _evaluation_month(row, offset):
    rate = row.active_rate
    exclusion = row.exclusion
    if exclusion == "measured_zero" and row.incomplete_coverage:
        exclusion = "incomplete_coverage"
    exposed_zero = (exclusion == "measured_zero" and row.active_days is not None
                    and row.active_days > 0)
    scored = (rate is not None and isfinite(rate) and (exclusion is None or exposed_zero))
    return RateEvaluationMonth(row.month, row.available_on, row.calendar_age_days + offset,
                               rate, exclusion, scored)


def _prediction(model, history_start, age):
    if isinstance(model, Duong):
        return model.rate_at_age(age + (history_start - model.origin).days)
    age += (history_start - model.anchor).days
    if age < 0:
        raise WellkitError("midpoint precedes model anchor", code="before_anchor")
    if isinstance(model, (SEPD, PLE)):
        return model.rate_at_age(age)
    return _state_at(model.q0_bbl_day, model.decline_per_day, model.b, age)[0]


def _predict(model, history_start, months):
    predictions, invalid = [], []
    for row in months:
        try:
            rate = _prediction(model, history_start, row.age_days)
        except WellkitError as error:
            if error.code not in _PREDICTION_FAILURES:
                raise
            invalid.append(row.month)
            continue
        if not isfinite(rate) or rate < 0:
            invalid.append(row.month)
            continue
        predictions.append(RatePrediction(row.month, rate))
    if invalid:
        return (), _failure("prediction", "prediction_out_of_range",
                            "curve cannot predict every scored month",
                            months=tuple(invalid))
    return tuple(predictions), None


def _errors(predictions, scored, weights):
    if not predictions:
        return ()
    differences = tuple(prediction.rate_bbl_day - row.observed_rate_bbl_day
                        for prediction, row in zip(predictions, scored, strict=True))
    return (_error_measures("active_rate", "bbl/d", differences,
                            tuple(weight for _, weight in weights)),)


def _training_view(fit):
    return tuple((o.month, o.available_on, o.age_days, o.observed_rate_bbl_day, o.effective_weight)
                 for o in fit.observations)


def _requested_family(candidate):
    if isinstance(candidate, DeclineRateCandidate):
        return non_arps_rate.family(candidate.options)
    if candidate.b in (0, 1):
        return "exponential" if candidate.b == 0 else "harmonic"
    return "hyperbolic"


def _method(candidate):
    kind = "transformed" if type(candidate.options) is TransformedRateOptions else "raw"
    return f"{kind}_{candidate.options.method}"


def compare(reports, *, history_start, test_start, test_stop, candidates, test_weights, start,
            weights, as_of) -> RateCurveComparison:
    """Fit declared candidates before test_start and report errors on later months."""
    from ..production_clock import _release_limit, prepare_monthly_history

    _window(history_start, test_start, test_stop)
    _release_limit(as_of, test_stop, "test_stop")
    candidates = tuple(_items(candidates, "candidates", "invalid_options"))
    for index, candidate in enumerate(candidates):
        if (type(candidate).__name__ == "DuongRateCandidate"
                and type(candidate).__module__.startswith("wellkit_preview")):
            refuse_moved_duong_candidate(f"candidates[{index}]")
    candidates = _candidates(candidates, (ArpsRateCandidate, DeclineRateCandidate))
    for index, candidate in enumerate(candidates):
        expected = ((RateTimeOptions, TransformedRateOptions) if isinstance(candidate, ArpsRateCandidate)
                    else non_arps_rate.OPTIONS)
        if type(candidate.options) not in expected:
            names = " or ".join(kind.__name__ for kind in expected)
            raise WellkitError(
                f"invalid_options: candidates[{index}].options is "
                f"{type(candidate.options).__name__}. Expected {names}",
                code="invalid_options", field=f"candidates[{index}].options")
    reports = tuple(_iterable(reports, "reports", code="invalid_iterable"))
    if weights is not None:
        weights = tuple(_items(weights, "weights", "invalid_weights"))
    offset = (test_start - history_start).days
    history_rows = tuple(
        _evaluation_month(row, 0)
        for row in prepare_monthly_history(reports, start=history_start, cutoff=test_start, as_of=as_of))
    test_rows = tuple(
        _evaluation_month(row, offset)
        for row in prepare_monthly_history(reports, start=test_start, cutoff=test_stop, as_of=as_of))
    scored = tuple(row for row in test_rows if row.scored)
    factors = _test_weights(test_weights, tuple(row.month for row in scored), test_start, test_stop)
    common = dict(reports=reports, history_start=history_start, cutoff=test_start, start=start,
                  stop=None, weights=weights, as_of=as_of)
    training = None
    outcomes = []
    for index, candidate in enumerate(candidates):
        try:
            fit, failure = _run_fit(candidate, common)
        except WellkitError as error:
            # A refusal of the history or weights is the same for every candidate and names its own row.
            if str(error).startswith(("b ", "b_bounds", "options", "max_nfev")):
                point_out(error, f"candidates[{index}]")
            raise
        predictions = ()
        fit_months = ()
        if fit is not None:
            sample = _training_view(fit)
            if training is not None and sample != training:
                raise _SampleMismatch("candidate fits used different training observations or weights")
            training = sample
            fit_months = tuple(row[0] for row in sample)
        if failure is None:
            predictions, failure = _predict(fit.model, history_start, scored)
        test_months = tuple(month for month, weight in factors if weight) if failure is None else ()
        outcomes.append(RateCurveOutcome(
            candidate.label, _requested_family(candidate), _method(candidate),
            "fitted" if failure is None else "failed", failure, fit, fit_months, test_months,
            predictions, _errors(predictions, scored, factors),
        ))
    return RateCurveComparison(
        history_start, test_start, test_stop, history_rows, test_rows, factors, len(scored),
        tuple(outcomes), tuple(family for family in _FAMILIES
                               if all(outcome.family != family for outcome in outcomes)),
    )
