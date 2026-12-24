"""Release-isolated comparison of effective monthly production ratios."""

from dataclasses import replace
from datetime import date
from fractions import Fraction

from .. import ratio_fit as rf
from .._errors import WellkitError, _naming
from .comparison import (ComparisonFailure, _candidates, _error_measures, _items, _test_weights,
                         _window)
from .production_clock import _months, _release_limit, _report_data, _reports_at_release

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
            with _naming(month):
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
            raise WellkitError(
                f"ratio_coverage: primary has no complete volume for history month {row.month} "
                f"({', '.join(row.exclusions)}). Every history month needs one", code="ratio_coverage",
                field="primary", context={"month": row.month, "exclusions": row.exclusions})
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
            with _naming(month):
                cumulative = rf._rounded(balance + volume / 2, "mid-interval primary cumulative")
            balance += volume
        if row.scored and needs_cumulative and cumulative is None:
            row = replace(row, exclusions=("unknown_cumulative_primary",), scored=False)
        days = (month - history.observations[0].month).days + (following - month).days / 2
        yield row, days, cumulative


def _predict(fit, scored, multiplier):
    predictions, months, messages, codes = [], [], [], []
    for row, days, cumulative in scored:
        coordinate = days if fit.domain == "time" else cumulative
        try:
            ratio = rf._predict(coordinate, fit.reference, fit.intercept, fit.slope, fit.method)
            volume = rf._rounded(Fraction(ratio) * Fraction(row.primary_volume) / multiplier,
                                 "predicted associated volume")
        except WellkitError as error:
            if error.code not in _PREDICTION_FAILURES:
                raise
            months.append(row.month)
            messages.append(str(error))
            codes.append(error.code)
            continue
        predictions.append(rf.RatioPrediction(row.month, ratio, volume))
    if months:
        return (), ComparisonFailure("prediction", codes[0], messages[0], tuple(months))
    return tuple(predictions), None


def _errors(kind, predictions, scored, weights):
    if not predictions:
        return ()
    factors = tuple(weight for _, weight in weights)
    rows = tuple(row for row, _, _ in scored)
    return tuple(
        _error_measures(quantity, unit,
                        tuple(getattr(prediction, quantity) - getattr(row, observed)
                              for prediction, row in zip(predictions, rows, strict=True)),
                        factors)
        for quantity, observed, unit in (
            ("associated_volume", "associated_volume", "scf" if kind == "GOR" else "STB"),
            ("ratio", "observed_ratio", rf._RATIO_UNITS[kind]),
        )
    )


def _outcome(candidate, history, scored, weights, multiplier):
    fit = failure = None
    predictions = ()
    try:
        fit = rf.fit_monthly_ratio(history, domain=candidate.domain, method=candidate.method)
    except WellkitError as error:
        if error.code not in _FIT_FAILURES:
            raise
        failure = ComparisonFailure("fit", error.code, str(error))

    if fit is not None:
        predictions, failure = _predict(fit, scored, multiplier)
    used = tuple(row.month for (row, _, _), (_, weight) in zip(scored, weights, strict=True)
                 if weight and failure is None)
    return rf.RatioCurveOutcome(
        candidate.label, candidate.domain, candidate.method,
        "fitted" if failure is None else "failed", failure, fit,
        () if fit is None else fit.fit_months, used, predictions,
        _errors(history.kind, predictions, scored, weights),
    )


def compare(kind, primary, associated, *, gas_basis, history_start, test_start, test_stop,
            candidates, test_weights, prior_primary_volume, as_of) -> rf.RatioComparison:
    rf._choice(kind, tuple(rf._RATIO_UNITS), "kind", "invalid_kind")
    gas_basis = rf._gas_standard(gas_basis)
    prior = rf._number(prior_primary_volume, "prior_primary_volume", "invalid_primary")
    _window(history_start, test_start, test_stop)
    test_release = _release_limit(as_of, test_stop, "test_stop")
    candidates = _candidates(candidates, (rf.RatioCandidate,))
    for index, candidate in enumerate(candidates):
        name = f"candidates[{index}]"
        rf._choice(candidate.domain, ("time", "cumulative"), f"{name}.domain", "invalid_options")
        rf._choice(candidate.method, ("power", "linear"), f"{name}.method", "invalid_options")

    primary = tuple(_items(primary, "primary", "invalid_history"))
    associated = tuple(_items(associated, "associated", "invalid_history"))
    multiplier = rf._SCF_PER_MMSCF if kind in ("CGR", "WGR") else 1
    training = tuple(_sample(primary, associated, history_start, test_start, multiplier,
                             as_of=as_of or test_start))
    history = _training(kind, gas_basis, prior, training)
    reserved = _sample(primary, associated, test_start, test_stop, multiplier, as_of=test_release)
    needs_cumulative = any(candidate.domain == "cumulative" for candidate in candidates)
    evaluation = tuple(_reserve(reserved, history, test_start, test_stop, needs_cumulative))
    scored = tuple(entry for entry in evaluation if entry[0].scored)
    weights = _test_weights(test_weights, tuple(row.month for row, _, _ in scored),
                            test_start, test_stop)
    outcomes = tuple(_outcome(candidate, history, scored, weights, multiplier)
                     for candidate in candidates)
    return rf.RatioComparison(
        kind, history_start, test_start, test_stop, training,
        tuple(row for row, _, _ in evaluation), weights, len(scored), outcomes,
    )
