"""The comparison of monthly decline curves on reserved months, with the Duong fit. A copy of Wellkit's."""

from builtins import RuntimeError as _SampleMismatch
from dataclasses import dataclass
from datetime import date
from json import dumps
from math import exp, fsum, hypot, isfinite, log1p, sqrt

from wellkit import WellkitError
from wellkit.decline import (
    ArpsRateCandidate, ComparisonFailure, Duong, ErrorMeasures, MonthlyRateFit, RateCurveComparison,
    RateCurveOutcome, RateEvaluationMonth, RatePrediction, RateTimeOptions, TransformedRateOptions,
    fit_monthly_rate_window,
)
from wellkit.production_clock import prepare_monthly_history

from .._errors import _ValueRejection, _naming
from .._validation import _iterable, point_out, shown
from .duong import DuongRateOptions, _finite_number, fit_duong


def _release_limit(as_of, cutoff, name="cutoff"):
    """The last release date to use: ``as_of``, or ``cutoff`` without one."""
    if as_of is None:
        return cutoff
    if type(as_of) is not date or as_of < cutoff:
        raise WellkitError(f"as_of must be a date on or after {name} {cutoff}, got {shown(as_of)}",
                           code="invalid_history", field="as_of")
    return as_of


def _log_ratio(x: float) -> float:
    """log(1+x)/x with its continuous value at zero."""
    return 1.0 if x == 0 else log1p(x) / x


def _state_at(rate, decline, b, days):
    """Rate and nominal decline at nonnegative elapsed days."""
    dt = decline * days
    if b != 0 and not _finite_number(dt):
        raise WellkitError("D times elapsed days exceeds floating-point range",
                           code="numeric_range")
    x = b * dt if b else 0.0
    return rate * exp(-dt * _log_ratio(x)), decline / (1 + x)


def _items(values, name, code):
    try:
        return iter(values)
    except TypeError as exc:
        raise WellkitError(f"{name} must be iterable, got {type(values).__name__}", code=code,
                           field=name) from exc


def _window(history_start, test_start, test_stop):
    """Require first-of-month dates history_start < test_start < test_stop."""
    def reject(name, day, expected):
        shown = day if type(day) is date else type(day).__name__
        raise _ValueRejection("invalid_window", name, shown, expected, unit="")

    for name, day in (("history_start", history_start), ("test_start", test_start),
                      ("test_stop", test_stop)):
        if type(day) is not date or day.day != 1:
            reject(name, day, "a first-of-month datetime.date")
    for name, day, earlier, limit in (("test_start", test_start, "history_start", history_start),
                                      ("test_stop", test_stop, "test_start", test_start)):
        if day <= limit:
            reject(name, day, f"a month after {earlier} {limit}")


def _candidates(candidates, types):
    """Return at least one record of the given types, with unique nonempty labels."""
    candidates = tuple(_items(candidates, "candidates", "invalid_options"))
    names = " or ".join(kind.__name__ for kind in types)
    if not candidates:
        raise _ValueRejection("invalid_options", "candidates", 0, f"at least 1 {names}",
                              unit="candidates")
    labels = set()
    for index, candidate in enumerate(candidates):
        name = f"candidates[{index}]"
        if type(candidate) not in types:
            raise _ValueRejection("invalid_options", name, type(candidate).__name__, f"a {names}",
                                  unit="")
        label = candidate.label
        if type(label) is not str or not label.strip() or label in labels:
            shown = label if type(label) is str else type(label).__name__
            raise _ValueRejection("invalid_options", f"{name}.label", shown,
                                  "a nonempty string no other candidate uses", unit="")
        labels.add(label)
    return candidates


def _test_weights(weights, scored, test_start, test_stop):
    """Return (month, weight) for every usable test month, all 1 when weights is None."""
    if weights is None:
        return tuple((month, 1.0) for month in scored)

    def reject(value, expected, *, code="invalid_weights", name="test_weights"):
        raise _ValueRejection(code, name, value, expected, unit="")

    factors = {}
    for index, pair in enumerate(_items(weights, "test_weights", "invalid_weights")):
        name = f"test_weights[{index}]"
        if type(pair) not in (tuple, list) or len(pair) != 2:
            reject(shown(pair), "a (month, weight) pair", name=name)
        month, weight = pair
        if type(month) is not date or month.day != 1 or not test_start <= month < test_stop:
            reject(month if type(month) is date else shown(month), f"a first-of-month date from {test_start} up to but excluding {test_stop}",
                   name=name)
        if month in factors:
            reject(month, "each month only once", name=name)
        with _naming(month):
            if type(weight) not in (int, float):
                reject(shown(weight), "a finite number of 0 or more", name=name)
            try:
                number = float(weight)
            except OverflowError:
                reject(f"an integer with {weight.bit_length()} bits", "a number within floating-point range",
                       code="numeric_range", name=name)
            if not 0 <= number < float("inf"):
                reject(number, "a finite number of 0 or more", name=name)
        factors[month] = number
    if factors.keys() != set(scored):
        missing = sorted(set(scored) - factors.keys())
        unused = sorted(factors.keys() - set(scored))
        raise WellkitError(
            "invalid_weights: test_weights needs one pair for each usable test month. "
            f"Missing {[str(m) for m in missing]}, not usable {[str(m) for m in unused]}",
            code="invalid_weights", field="test_weights")
    if scored and not any(factors.values()):
        reject(0, "at least one usable test month with a positive weight")
    return tuple((month, factors[month]) for month in scored)


def _error_measures(quantity, unit, differences, weights):
    """Measures of predicted minus observed values. Zero-weight months do not count."""
    top = max(weights)
    scaled = tuple(weight / top for weight in weights)
    total = fsum(scaled)
    divisor = sqrt(total)
    pairs = tuple((d, w) for d, w in zip(differences, scaled, strict=True) if w)
    return ErrorMeasures(
        quantity, unit,
        hypot(*(d * sqrt(w) / divisor for d, w in pairs)),
        fsum(abs(d) * w / total for d, w in pairs),
        fsum(d * w / total for d, w in pairs),
        len(pairs),
    )


@dataclass(frozen=True, kw_only=True)
class DuongRateCandidate:
    """One ``fit_monthly_rate_duong`` request."""

    label: str
    options: DuongRateOptions


_FAMILIES = ("exponential", "harmonic", "hyperbolic", "duong")
_FIT_FAILURES = ("insufficient_data", "fit_failed", "numeric_range", "invalid_origin")
_PREDICTION_FAILURES = ("numeric_range", "invalid_time", "before_anchor")
_ACCEPTED = ("solved", "converged")


def _failure(stage, code, message, context=None, months=()):
    canonical = tuple((key, dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")))
                      for key, value in sorted((context or {}).items()))
    return ComparisonFailure(stage, code, message, months, canonical)


def _run_fit(candidate, common):
    """Fit one candidate. Return (fit, failure); a fit without a model has both."""
    try:
        if type(candidate) is DuongRateCandidate:
            fit = fit_duong(**common, options=candidate.options)
        else:
            fit = fit_monthly_rate_window(
                **common, options=candidate.options, b=candidate.b, b_bounds=candidate.b_bounds)
    except WellkitError as error:
        if error.code not in _FIT_FAILURES:
            raise
        return None, _failure("fit", error.code, str(error), error.context)
    if type(fit) is MonthlyRateFit and fit.status not in _ACCEPTED:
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
    if type(candidate) is DuongRateCandidate:
        return "duong"
    if candidate.b in (0, 1):
        return "exponential" if candidate.b == 0 else "harmonic"
    return "hyperbolic"


def _method(candidate):
    kind = "transformed" if type(candidate.options) is TransformedRateOptions else "raw"
    return f"{kind}_{candidate.options.method}"


def compare(reports, *, history_start, test_start, test_stop, candidates, test_weights, start,
            weights, as_of) -> RateCurveComparison:
    """Fit declared candidates before test_start and report errors on later months."""
    _window(history_start, test_start, test_stop)
    _release_limit(as_of, test_stop, "test_stop")
    candidates = _candidates(candidates, (ArpsRateCandidate, DuongRateCandidate))
    for index, candidate in enumerate(candidates):
        expected = ((DuongRateOptions,) if type(candidate) is DuongRateCandidate
                    else (RateTimeOptions, TransformedRateOptions))
        if type(candidate.options) not in expected:
            raise WellkitError(
                f"invalid_options: candidates[{index}].options is "
                f"{type(candidate.options).__name__}. Expected "
                f"{' or '.join(kind.__name__ for kind in expected)}",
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
