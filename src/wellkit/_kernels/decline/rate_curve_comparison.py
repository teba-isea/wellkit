"""Release-isolated comparison of monthly decline curves."""

from builtins import RuntimeError as _SampleMismatch
from dataclasses import dataclass, replace
from datetime import date
from json import dumps
from math import fsum, hypot, isfinite, sqrt
from typing import TYPE_CHECKING, Literal

from ..._errors import WellkitError
from ..._validation import _iterable
from . import duong_rate_fit, historical_rate_window
from .arps_general import _state_at
from .duong import Duong
from .duong_rate_fit import DuongRateFit, DuongRateOptions
from .historical_rate_window import FitStart, HistoricalRateFit, _month_boundary, _window_request
from .rate_time_window import RateTimeOptions
from .transformed_rate import _far_from_training_rates, _smoothed_training

if TYPE_CHECKING:
    from .transformed_rate import TransformedRateFit, TransformedRateOptions


@dataclass(frozen=True, kw_only=True)
class ArpsRateCandidate:
    __stability__ = "experimental"
    __python_only__ = True

    label: str
    options: RateTimeOptions
    b: float | None = None
    b_bounds: tuple[float, float] | None = None
    primary: FitStart = FitStart()
    alternatives: tuple[FitStart, ...] = ()


@dataclass(frozen=True, kw_only=True)
class TransformedRateCandidate:
    __stability__ = "experimental"
    __python_only__ = True

    label: str
    options: "TransformedRateOptions"
    b: float | None = None
    b_grid: tuple[float, ...] | None = None


@dataclass(frozen=True, kw_only=True)
class DuongRateCandidate:
    __stability__ = "experimental"
    __python_only__ = True

    label: str
    options: DuongRateOptions
    primary: FitStart = FitStart()
    alternatives: tuple[FitStart, ...] = ()


@dataclass(frozen=True)
class RateEvaluationMonth:
    __stability__ = "experimental"
    __python_only__ = True

    month: date
    available_on: date | None
    age_days: float
    observed_rate_bbl_day: float | None
    exclusion: str | None
    scored: bool


@dataclass(frozen=True)
class RateCurveFailure:
    __stability__ = "experimental"
    __python_only__ = True

    stage: Literal["fit", "prediction"]
    code: str
    message: str
    context: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class RateCurveEvaluation:
    __stability__ = "experimental"
    __python_only__ = True

    predicted_rates_bbl_day: tuple[tuple[date, float], ...]
    rmse_bbl_day: float | None
    mae_bbl_day: float | None
    mean_error_bbl_day: float | None


@dataclass(frozen=True)
class RateCurveOutcome:
    __stability__ = "experimental"
    __python_only__ = True

    label: str
    family: str
    method: str
    status: Literal["fitted", "failed"]
    failure: RateCurveFailure | None
    fit: "HistoricalRateFit | TransformedRateFit | DuongRateFit | None"
    training_weighted_rmse_bbl_day: float | None
    training_weighted_mean_error_bbl_day: float | None
    evaluation: RateCurveEvaluation | None
    rank: int | None
    tied: bool
    refit: "HistoricalRateFit | TransformedRateFit | DuongRateFit | None"
    refit_failure: RateCurveFailure | None
    lower_objective_labels: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class RateCurveComparison:
    __stability__ = "experimental"
    __python_only__ = True

    history_start: date
    holdout_start: date
    cutoff: date
    training_months: tuple[date, ...]
    training_weights: tuple[float, ...]
    evaluation_months: tuple[RateEvaluationMonth, ...]
    scored_months: int
    required_months: int
    order_status: Literal["ordered", "insufficient_evaluation_months", "insufficient_curves"]
    outcomes: tuple[RateCurveOutcome, ...]
    families_not_requested: tuple[str, ...]
    include_refit: bool


def _transformed_fit(**kwargs):
    from .transformed_rate import fit

    return fit(**kwargs)


_REQUIRED_MONTHS = 3
_FAMILIES = ("exponential", "harmonic", "hyperbolic", "duong")
_FIT_FAILURES = ("insufficient_data", "fit_failed", "numeric_range", "invalid_origin")
_PREDICTION_FAILURES = ("numeric_range", "invalid_time", "before_anchor")


def _training_warnings(observations):
    smoothed, volume = _smoothed_training(
        tuple(o.age_days for o in observations),
        tuple(o.observed_rate_bbl_day for o in observations),
        tuple(o.effective_weight for o in observations),
    )
    if _far_from_training_rates(smoothed, volume, tuple(o.predicted_rate_bbl_day for o in observations)):
        return ("far_from_training_rates",)
    return ()


def _failure(stage, code, message, context):
    canonical = tuple((key, dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")))
                      for key, value in sorted((context or {}).items()))
    return RateCurveFailure(stage, code, message, canonical)


def _run_fit(candidate, common, cutoff, weights):
    options = candidate.options
    args = dict(common, cutoff=cutoff, options=options, weights=weights)
    try:
        if isinstance(candidate, ArpsRateCandidate):
            result = historical_rate_window.fit(
                **args, b=candidate.b, b_bounds=candidate.b_bounds, window_stop=None,
                age_window_days=None, primary=candidate.primary, alternatives=candidate.alternatives,
            )
        elif isinstance(candidate, DuongRateCandidate):
            result = duong_rate_fit.fit(
                **args, primary=candidate.primary, alternatives=candidate.alternatives,
            )
        else:
            result = _transformed_fit(**args, b=candidate.b, b_grid=candidate.b_grid)
    except WellkitError as error:
        if error.code not in _FIT_FAILURES:
            raise
        return None, _failure("fit", error.code, str(error), error.context)
    return result, None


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
        return model._rate_at_age(age + (history_start - model.origin).days)
    age += (history_start - model.anchor).days
    if age < 0:
        raise WellkitError("midpoint precedes model anchor", code="before_anchor")
    return _state_at(model.q0_bbl_day, model.decline_per_day, model.b, age)[0]


def _evaluate(model, history_start, months):
    predictions, residuals, invalid = [], [], []
    for row in months:
        try:
            rate = _prediction(model, history_start, row.age_days)
        except WellkitError as error:
            if error.code not in _PREDICTION_FAILURES:
                raise
            invalid.append(row.month.isoformat())
            continue
        if not isfinite(rate) or rate < 0:
            invalid.append(row.month.isoformat())
            continue
        predictions.append((row.month, rate))
        residuals.append(rate - row.observed_rate_bbl_day)
    if invalid:
        return None, _failure("prediction", "prediction_out_of_range",
                              "curve cannot predict every scored month", {"months": invalid})
    rmse = mae = mean_error = None
    if len(residuals) >= _REQUIRED_MONTHS:
        count = len(residuals)
        rmse = hypot(*(d / sqrt(count) for d in residuals))
        mae = fsum(abs(d) / count for d in residuals)
        mean_error = fsum(d / count for d in residuals)
    return RateCurveEvaluation(tuple(predictions), rmse, mae, mean_error), None


def _training_view(fit):
    return tuple((o.month, o.available_on, o.age_days, o.observed_rate_bbl_day, o.effective_weight)
                 for o in fit.observations)


def _requested_family(candidate):
    if isinstance(candidate, DuongRateCandidate):
        return "duong"
    if candidate.b in (0, 1):
        return "exponential" if candidate.b == 0 else "harmonic"
    return "hyperbolic"


def _within(value, bounds):
    return bounds[0] <= value <= bounds[1]


def _allowed(candidate, fit, model):
    options = fit.options
    if isinstance(candidate, DuongRateCandidate):
        return (isinstance(model, Duong) and model.origin == options.origin
                and model.anchor == options.anchor
                and _within(model.q_anchor_bbl_day, options.rate_bounds_bbl_day)
                and _within(model.a, options.a_bounds) and _within(model.m, options.m_bounds))
    return (not isinstance(model, Duong)
            and _within(model.q0_bbl_day, options.rate_bounds_bbl_day)
            and _within(model.decline_per_day, options.decline_bounds_per_day)
            and (_within(model.b, fit.b_bounds) if fit.b_bounds is not None
                 else abs(model.b - fit.model.b) <= 1e-10))


def _objective_labels(candidate, outcome, outcomes):
    fit = outcome.fit
    if fit is None or isinstance(candidate, TransformedRateCandidate):
        return ()
    options = fit.options
    margin = fit.attempts[-1].improvement_tolerance_bbl_day2
    return tuple(
        other.label for other in outcomes
        if other is not outcome and other.fit is not None
        and options.method == other.fit.options.method
        and (options.method == "ordinary"
             or options.loss_scale_bbl_day == other.fit.options.loss_scale_bbl_day)
        and _allowed(candidate, fit, other.fit.model)
        and fit.objective_bbl_day2 - other.fit.objective_bbl_day2 > margin
    )


def _rank(outcomes, training, scored_count):
    if scored_count < _REQUIRED_MONTHS:
        return "insufficient_evaluation_months", outcomes
    scored = sorted((o for o in outcomes if o.evaluation is not None),
                    key=lambda o: o.evaluation.rmse_bbl_day)
    if len(scored) < 2:
        return "insufficient_curves", outcomes
    rate_rms = hypot(*(row[3] / sqrt(len(training)) for row in training))
    ranks = {}
    groups = {}
    leader = None
    for index, outcome in enumerate(scored, 1):
        rmse = outcome.evaluation.rmse_bbl_day
        if leader is None or rmse - leader > 0.01 * leader + 1e-4 * rate_rms:
            leader, rank = rmse, index
        ranks[outcome.label] = rank
        groups[rank] = groups.get(rank, 0) + 1
    ranked = tuple(replace(o, rank=ranks[o.label], tied=groups[ranks[o.label]] > 1)
                   if o.label in ranks else o for o in outcomes)
    return "ordered", ranked


def compare(reports, *, history_start, holdout_start, cutoff, candidates, include_refit,
            window_start=None, last_n=None, start_rule=None, weights=None, refit_weights=None,
            half_life_months=None, base_weight="uniform") -> RateCurveComparison:
    """Fit declared candidates before the holdout and compare common later months."""
    from ..production_clock import prepare_monthly_history

    _window_request(history_start, holdout_start, window_start, None, None, last_n, start_rule)
    if not _month_boundary(cutoff) or cutoff <= holdout_start:
        raise WellkitError("cutoff must be a month boundary after holdout_start", code="invalid_window")
    candidates = tuple(_iterable(candidates, "candidates", code="invalid_options"))
    candidate_types = (ArpsRateCandidate, TransformedRateCandidate, DuongRateCandidate)
    if (type(include_refit) is not bool or len(candidates) < 2
            or any(type(c) not in candidate_types or type(c.label) is not str or not c.label.strip()
                   for c in candidates)
            or len({c.label for c in candidates}) != len(candidates)):
        raise WellkitError("supply at least two candidates with unique nonempty labels and a refit flag",
                           code="invalid_options")
    if ((include_refit and weights is not None and refit_weights is None)
            or (not include_refit and refit_weights is not None)):
        raise WellkitError("explicit ranked and refit weights must be supplied separately",
                           code="invalid_weights")
    candidates = tuple(
        c if isinstance(c, TransformedRateCandidate) else
        replace(c, alternatives=tuple(_iterable(c.alternatives, "alternatives", code="invalid_options")))
        for c in candidates
    )
    reports = tuple(_iterable(reports, "reports", code="invalid_iterable"))
    # The training months are checked here even though only the reserved ones are scored.
    prepare_monthly_history(reports, start=history_start, cutoff=holdout_start)
    reserved = prepare_monthly_history(reports, start=holdout_start, cutoff=cutoff)
    offset = (holdout_start - history_start).days
    months = tuple(_evaluation_month(row, offset) for row in reserved)
    scored = tuple(row for row in months if row.scored)
    common = dict(reports=reports, history_start=history_start, window_start=window_start,
                  last_n=last_n, start_rule=start_rule, half_life_months=half_life_months,
                  base_weight=base_weight)
    training = refit_training = None
    outcomes = []
    for candidate in candidates:
        fit, failure = _run_fit(candidate, common, holdout_start, weights)
        evaluation = rmse = bias = refit = refit_failure = None
        if fit is not None:
            sample = _training_view(fit)
            if training is not None and sample != training:
                raise _SampleMismatch("candidate fits used different training observations or weights")
            training = sample
            if isinstance(candidate, ArpsRateCandidate):
                rmse, bias = duong_rate_fit._rate_errors(
                    tuple(o.predicted_rate_bbl_day - o.observed_rate_bbl_day for o in fit.observations),
                    tuple(o.effective_weight for o in fit.observations),
                )
            else:
                rmse, bias = fit.weighted_rmse_bbl_day, fit.weighted_mean_error_bbl_day
            evaluation, failure = _evaluate(fit.model, history_start, scored)
        if include_refit:
            refit, refit_failure = _run_fit(candidate, common, cutoff, refit_weights)
            if refit is not None:
                sample = _training_view(refit)
                if refit_training is not None and sample != refit_training:
                    raise _SampleMismatch("candidate refits used different observations or weights")
                refit_training = sample
        warnings = _training_warnings(fit.observations) if fit is not None and failure is None else ()
        method = "transformed" if isinstance(candidate, TransformedRateCandidate) else "raw"
        outcomes.append(RateCurveOutcome(
            candidate.label, _requested_family(candidate), method + "_" + candidate.options.method,
            "fitted" if failure is None else "failed", failure, fit, rmse, bias, evaluation,
            None, False, refit, refit_failure, (), warnings,
        ))
    diagnosed = tuple(replace(o, lower_objective_labels=_objective_labels(c, o, outcomes))
                      for c, o in zip(candidates, outcomes, strict=True))
    training = training or ()
    status, ranked = _rank(diagnosed, training, len(scored))
    return RateCurveComparison(
        history_start, holdout_start, cutoff, tuple(row[0] for row in training),
        tuple(row[4] for row in training), months, len(scored), _REQUIRED_MONTHS, status,
        ranked, tuple(family for family in _FAMILIES if all(o.family != family for o in ranked)),
        include_refit,
    )
