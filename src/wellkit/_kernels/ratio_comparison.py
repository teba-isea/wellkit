"""Release-isolated comparison of effective monthly production ratios."""

from dataclasses import replace
from datetime import date
from fractions import Fraction
from math import hypot, sqrt

from .. import ratio_fit as rf
from .._errors import WellkitError
from .._validation import _iterable
from .production_clock import _months, _report_data, _reports_at_release

_REQUIRED_MONTHS = 3
_FIT_FAILURES = ("insufficient_history", "ratio_domain", "degenerate_fit", "fit_failed",
                 "numeric_range")
_PREDICTION_FAILURES = ("ratio_domain", "numeric_range")


def _volume(report, following, phase):
    if report is None:
        return None, f"missing_{phase}"
    _, volume, _ = _report_data(report, following)
    if report.through != following:
        return None, f"incomplete_{phase}"
    return volume, f"missing_{phase}" if volume is None else None


def _sample(primary, associated, start, stop, multiplier, *, as_of):
    primary = _reports_at_release(primary, start, stop, as_of)
    associated = _reports_at_release(associated, start, stop, as_of)
    for month, following in _months(start, stop):
        main, secondary = primary.get(month), associated.get(month)
        primary_volume, primary_issue = _volume(main, following, "primary")
        associated_volume, associated_issue = _volume(secondary, following, "associated")
        issues = tuple(issue for issue in (primary_issue, associated_issue) if issue is not None)
        ratio = None
        if primary_volume == 0:
            issues += ("zero_primary",)
        elif primary_volume is not None and associated_volume is not None:
            ratio = rf._rounded(Fraction(associated_volume) * multiplier / Fraction(primary_volume),
                                "observed ratio")
        yield rf.RatioEvaluationMonth(
            month, main.available_on if main else None, secondary.available_on if secondary else None,
            primary_volume, associated_volume, ratio, issues, not issues,
        )


def _training(kind, gas_basis, prior, months):
    volumes = {}
    for row in months:
        if row.primary_volume is None:
            raise WellkitError("training needs complete primary volumes", code="ratio_coverage",
                               context={"month": row.month, "exclusions": row.exclusions})
        volumes[row.month] = row.primary_volume

    observations = []
    exclusions = []
    balance = Fraction(prior)
    intervals = rf._intervals(volumes, months[0].month, balance)
    for row, (_, days, cumulative, balance) in zip(months, intervals, strict=True):
        observations.append(rf.RatioObservation(row.month, days, cumulative, row.observed_ratio))
        if row.observed_ratio is None:
            reason = ("missing_associated" if row.associated_volume is None else
                      "no_production" if row.associated_volume == 0 else "zero_primary")
            exclusions.append(rf.RatioExclusion(row.month, reason))
    return rf.RatioHistory(kind, gas_basis, prior, tuple(observations), balance, tuple(exclusions))


def _reserve(months, history, start, stop, needs_cumulative):
    balance = history.closing_primary_volume
    for row, (month, following) in zip(months, _months(start, stop), strict=True):
        cumulative = None
        if row.primary_volume is None:
            balance = None
        elif balance is not None and needs_cumulative:
            volume = Fraction(row.primary_volume)
            cumulative = rf._rounded(balance + volume / 2, "mid-interval primary cumulative")
            balance += volume
        if row.scored and needs_cumulative and cumulative is None:
            row = replace(row, exclusions=("unknown_cumulative_primary",), scored=False)
        days = (month - history.observations[0].month).days + (following - month).days / 2
        yield row, days, cumulative


def _rms(values):
    divisor = sqrt(len(values))
    return hypot(*(value / divisor for value in values))


def _evaluate(fit, scored, multiplier):
    predictions = []
    volume_errors, ratio_errors = [], []
    for row, days, cumulative in scored:
        coordinate = days if fit.domain == "time" else cumulative
        try:
            ratio = rf._predict(coordinate, fit.reference, fit.intercept, fit.slope, fit.method)
            volume = rf._rounded(Fraction(ratio) * Fraction(row.primary_volume) / multiplier,
                                 "predicted associated volume")
        except WellkitError as error:
            if error.code not in _PREDICTION_FAILURES:
                raise
            return None, rf.RatioCurveFailure("prediction", error.code, str(error), row.month)
        predictions.append(rf.RatioPrediction(row.month, ratio, volume))
        volume_errors.append(volume - row.associated_volume)
        ratio_errors.append(ratio - row.observed_ratio)
    enough_months = len(scored) >= _REQUIRED_MONTHS
    return rf.RatioCurveEvaluation(
        tuple(predictions), _rms(volume_errors) if enough_months else None,
        _rms(ratio_errors) if enough_months else None,
    ), None


def _outcome(candidate, history, scored, multiplier):
    fit = evaluation = failure = None
    try:
        fit = rf.fit_monthly_ratio(history, domain=candidate.domain, method=candidate.method)
    except WellkitError as error:
        if error.code not in _FIT_FAILURES:
            raise
        failure = rf.RatioCurveFailure("fit", error.code, str(error))

    if fit is not None:
        evaluation, failure = _evaluate(fit, scored, multiplier)
    return rf.RatioCurveOutcome(
        candidate.label, candidate.domain, candidate.method,
        "fitted" if failure is None else "failed", failure, fit, evaluation,
    )


def _rank(outcomes, training, scored_count):
    if scored_count < _REQUIRED_MONTHS:
        return "insufficient_evaluation_months", outcomes
    scores = sorted(
        (outcome.evaluation.associated_volume_rmse, outcome.label)
        for outcome in outcomes if outcome.evaluation is not None
    )
    if len(scores) < 2:
        return "insufficient_curves", outcomes

    training_rms = _rms([row.associated_volume for row in training if row.scored])
    ranks, group_sizes = {}, {}
    leader = None
    for index, (rmse, label) in enumerate(scores, 1):
        if leader is None or rmse - leader > 0.01 * leader + 1e-4 * training_rms:
            leader, rank = rmse, index
        ranks[label] = rank
        group_sizes[rank] = group_sizes.get(rank, 0) + 1
    return "ordered", tuple(
        replace(outcome, rank=ranks[outcome.label], tied=group_sizes[ranks[outcome.label]] > 1)
        if outcome.label in ranks else outcome for outcome in outcomes
    )


def compare(kind, primary, associated, *, gas_basis, history_start, holdout_start, cutoff,
            candidates, prior_primary_volume) -> rf.RatioComparison:
    if kind not in ("GOR", "WOR", "CGR", "WGR"):
        raise WellkitError("kind must be GOR, WOR, CGR or WGR", code="invalid_kind")
    gas_basis = rf._gas_standard(gas_basis)
    prior = rf._number(prior_primary_volume, "prior_primary_volume", "invalid_primary")
    if (any(type(day) is not date or day.day != 1
            for day in (history_start, holdout_start, cutoff))
            or not history_start < holdout_start < cutoff):
        raise WellkitError("supply ordered first-of-month comparison dates", code="invalid_window")

    candidates = tuple(_iterable(candidates, "candidates", code="invalid_options"))
    if (len(candidates) < 2
            or any(type(c) is not rf.RatioCandidate or type(c.label) is not str or not c.label.strip()
                   or c.domain not in ("time", "cumulative") or c.method not in ("power", "linear")
                   for c in candidates)
            or len({c.label for c in candidates}) != len(candidates)):
        raise WellkitError("supply at least two valid candidates with unique nonempty labels",
                           code="invalid_options")

    primary = tuple(_iterable(primary, "primary reports", code="invalid_history"))
    associated = tuple(_iterable(associated, "associated reports", code="invalid_history"))
    multiplier = rf._SCF_PER_MMSCF if kind in ("CGR", "WGR") else 1
    training = tuple(_sample(primary, associated, history_start, holdout_start, multiplier,
                             as_of=holdout_start))
    history = _training(kind, gas_basis, prior, training)
    reserved = _sample(primary, associated, holdout_start, cutoff, multiplier, as_of=cutoff)
    needs_cumulative = any(candidate.domain == "cumulative" for candidate in candidates)
    evaluation = tuple(_reserve(reserved, history, holdout_start, cutoff, needs_cumulative))
    scored = tuple(entry for entry in evaluation if entry[0].scored)
    outcomes = tuple(_outcome(candidate, history, scored, multiplier) for candidate in candidates)
    status, ranked = _rank(outcomes, training, len(scored))
    return rf.RatioComparison(
        history_start, holdout_start, cutoff, training, tuple(row for row, _, _ in evaluation),
        len(scored), _REQUIRED_MONTHS, status, ranked,
    )
