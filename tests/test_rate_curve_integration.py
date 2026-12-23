"""Exercise the installed comparison with the real transformed fit."""

from dataclasses import replace
from datetime import date, timedelta
from math import exp, sqrt

import pytest

from wellkit._kernels.decline.duong_rate_fit import fit as duong_fit
from wellkit._kernels.decline.transformed_rate import fit as transformed_fit
from wellkit import decline
from wellkit.production_clock import MonthlyReport


START = date(2024, 1, 1)
HOLDOUT = date(2025, 1, 1)
CUTOFF = date(2025, 7, 1)
BOUNDS = dict(rate_bounds_bbl_day=(10, 3000), decline_bounds_per_day=(0, 0.03))


def _compare(reports, candidates, **overrides):
    request = dict(history_start=START, holdout_start=HOLDOUT, cutoff=CUTOFF,
                   include_refit=True, half_life_months=6)
    return decline.compare_monthly_rate_curves(reports, candidates=candidates, **(request | overrides))


@pytest.fixture
def reports():
    boundaries = [date(2024, m, 1) for m in range(1, 13)]
    boundaries.extend(date(2025, m, 1) for m in range(1, 9))
    return tuple(
        MonthlyReport(month, end, end, (end - month).days * 480
                      * exp(-0.0025 * ((month - START).days + (end - month).days / 2))
                      * (1 + (0.04 if i % 2 else -0.04)), (end - month).days)
        for i, (month, end) in enumerate(zip(boundaries, boundaries[1:]))
    )


@pytest.fixture
def candidates():
    transformed = decline.TransformedRateOptions(
        **BOUNDS, method="soft_l1", transform_scale=0.1, loss_scale_bbl_day=20,
    )
    duong = decline.DuongRateOptions(
        origin=date(2023, 12, 1), anchor=START, rate_bounds_bbl_day=(10, 3000),
        a_bounds=(0.1, 10), m_bounds=(1.01, 2), method="ordinary",
    )
    return (
        decline.TransformedRateCandidate(label="grid", options=transformed, b_grid=(0.2, 0.5, 0.8)),
        decline.ArpsRateCandidate(label="harmonic", options=decline.RateTimeOptions(**BOUNDS), b=1),
        decline.TransformedRateCandidate(label="log", options=transformed, b=0),
        decline.DuongRateCandidate(label="duong", options=duong),
    )


def test_four_families_share_the_real_training_sample(reports, candidates):
    result = _compare(reports, candidates, include_refit=False)
    assert result.families_not_requested == ()
    assert result.order_status == "ordered"
    assert result.scored_months == 6
    assert tuple(o.family for o in result.outcomes) == ("hyperbolic", "harmonic", "exponential", "duong")
    assert tuple(o.label for o in result.outcomes) == tuple(c.label for c in candidates)
    assert isinstance(result.outcomes[0].fit, decline.TransformedRateFit)
    assert isinstance(result.outcomes[-1].fit, decline.DuongRateFit)
    assert result.outcomes[0].fit == transformed_fit(
        reports, history_start=START, cutoff=HOLDOUT, options=candidates[0].options,
        b_grid=candidates[0].b_grid, half_life_months=6,
    )
    assert result.outcomes[-1].fit == duong_fit(
        reports, history_start=START, cutoff=HOLDOUT, options=candidates[-1].options, half_life_months=6,
    )

    training = reports[:12]
    reserved = reports[12:18]
    for outcome in result.outcomes:
        assert outcome.status == "fitted"
        assert outcome.rank is not None
        for row, report, weight in zip(outcome.fit.observations, training, result.training_weights, strict=True):
            assert (row.month, row.available_on, row.effective_weight) == (
                report.month, report.available_on, weight,
            )
            assert row.age_days == (report.month - START).days + report.active_days / 2
            assert row.observed_rate_bbl_day == pytest.approx(report.volume / report.active_days)
        predictions = outcome.evaluation.predicted_rates_bbl_day
        assert tuple(month for month, _ in predictions) == tuple(report.month for report in reserved)
        squared_errors = [
            (prediction - report.volume / report.active_days) ** 2
            for (_, prediction), report in zip(predictions, reserved, strict=True)
        ]
        assert outcome.evaluation.rmse_bbl_day == pytest.approx(sqrt(sum(squared_errors) / 6))


def test_final_cutoff_isolates_revisions_and_future_months(reports, candidates):
    baseline = _compare(reports[:-1], candidates, last_n=8)
    late = CUTOFF + timedelta(days=1)
    revisions = tuple(replace(report, available_on=late, volume=report.volume * 1.7)
                      for report in (reports[10], reports[15]))
    assert _compare(reports + revisions, candidates, last_n=8) == baseline

    on_time = tuple(replace(report, available_on=CUTOFF) for report in revisions)
    changed = _compare(reports[:-1] + on_time, candidates, last_n=8)
    assert changed.evaluation_months != baseline.evaluation_months
    assert changed.outcomes[0].refit != baseline.outcomes[0].refit
    assert changed.outcomes[0].fit == baseline.outcomes[0].fit

    # Moving the cutoff is a test-only control that admits the future report.
    later = reports[-1].available_on
    with_future = _compare(reports, candidates, cutoff=later, last_n=8)
    without_future = _compare(reports[:-1], candidates, cutoff=later, last_n=8)
    assert with_future.scored_months == without_future.scored_months + 1
    assert with_future.outcomes[0].refit != without_future.outcomes[0].refit


def test_holdout_isolates_peak_soft_l1_grid_and_duong(reports, candidates):
    def compare(sample, **kwargs):
        return _compare(sample, candidates, start_rule="latest_peak", **kwargs)

    training_revision = replace(reports[2], available_on=HOLDOUT + timedelta(days=1),
                                volume=reports[2].volume * 1.1)
    reserved = tuple(replace(report, volume=report.volume * 3) for report in reports[12:18])
    closed = replace(reserved[-1], volume=0, active_days=0)
    changed_reports = reports[:12] + reserved[:-1] + (closed, training_revision)
    baseline = compare(reports)
    changed = compare(changed_reports)
    assert changed.scored_months == baseline.scored_months - 1
    assert changed.evaluation_months[-1].exclusion == "closed"
    for original, updated in zip(baseline.outcomes, changed.outcomes, strict=True):
        assert original.fit is not None
        assert original.fit == updated.fit
        assert original.evaluation != updated.evaluation
        assert original.refit != updated.refit

    on_boundary = compare(changed_reports[:-1] + (replace(training_revision, available_on=HOLDOUT),))
    assert on_boundary.outcomes[0].fit.trials != baseline.outcomes[0].fit.trials
    assert on_boundary.outcomes[-1].fit.model != baseline.outcomes[-1].fit.model

    # Fitting through the final cutoff admits the enlarged reserved rates.
    leaky_fit = transformed_fit(
        changed_reports, history_start=START, cutoff=CUTOFF, options=candidates[0].options,
        b_grid=candidates[0].b_grid, start_rule="latest_peak", half_life_months=6,
    )
    assert leaky_fit.proposed_start >= HOLDOUT
    assert leaky_fit.reference_rate_bbl_day != baseline.outcomes[0].fit.reference_rate_bbl_day
    assert leaky_fit.trials != baseline.outcomes[0].fit.trials


def test_failed_curve_stays_visible_without_an_order_on_two_months(reports, candidates):
    bad = replace(candidates[-1], label="late origin",
                  options=replace(candidates[-1].options, origin=date(2024, 2, 1), anchor=HOLDOUT))
    result = _compare(reports, (*candidates, bad), cutoff=date(2025, 3, 1), include_refit=False)
    assert result.scored_months == 2
    assert result.order_status == "insufficient_evaluation_months"
    assert all(o.rank is None for o in result.outcomes)
    for outcome in result.outcomes[:-1]:
        assert len(outcome.evaluation.predicted_rates_bbl_day) == 2
        assert outcome.evaluation.rmse_bbl_day is None
    failed = result.outcomes[-1]
    assert (failed.label, failed.status) == ("late origin", "failed")
    assert (failed.failure.stage, failed.failure.code) == ("fit", "invalid_origin")
    assert failed.failure.message
    assert failed.evaluation is None


def test_failed_refit_preserves_ranked_fit_and_evaluation(reports, candidates):
    # Keep only two observations in the refit. The ranked four-family
    # comparison retains its full training sample and all reserved months.
    refit_weights = {report.month: float(i < 2) for i, report in enumerate(reports[:-1])}
    baseline = _compare(reports, candidates, include_refit=False)
    result = _compare(reports, candidates, refit_weights=refit_weights)
    assert result.order_status == baseline.order_status == "ordered"
    for original, outcome in zip(baseline.outcomes, result.outcomes, strict=True):
        assert outcome.refit is None
        assert outcome.refit_failure.code == "insufficient_data"
        assert replace(outcome, refit_failure=None) == original
        assert outcome.status == "fitted"


def _warning_reports(rate_at_age):
    boundaries = tuple(date(2014 + i // 12, i % 12 + 1, 1) for i in range(32))
    reports = []
    for start, end in zip(boundaries, boundaries[1:]):
        days = (end - start).days
        age = (start - boundaries[0]).days + days / 2
        reports.append(MonthlyReport(start, end, end, rate_at_age(age) * days, days))
    return tuple(reports)


def test_collapsed_transformed_curve_warns_without_affecting_comparison():
    reports = _warning_reports(lambda age: 968.28 * exp(-0.0081418 * age))
    start, holdout, cutoff = reports[0].month, reports[28].month, reports[-1].through
    options = decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(968.28e-6, 96828), decline_bounds_per_day=(0, 0.3),
    )
    standalone = {
        b: transformed_fit(reports, history_start=start, cutoff=holdout,
                                               options=options, b=b)
        for b in (0, 1)
    }
    warning = "far_from_training_rates"
    assert warning in standalone[1].trials[0].diagnostics
    assert warning not in standalone[0].trials[0].diagnostics

    grid = transformed_fit(reports, history_start=start, cutoff=holdout,
                                               options=options, b_grid=(0, 1))
    assert grid.model.b == 0
    assert warning in grid.trials[1].diagnostics

    candidates = tuple(decline.TransformedRateCandidate(label=str(b), options=options, b=b)
                       for b in (0, 1))

    def compare(history):
        return decline.compare_monthly_rate_curves(history, history_start=start, holdout_start=holdout,
                                                  cutoff=cutoff, candidates=candidates, include_refit=False)

    reference, collapsed = compare(reports).outcomes
    assert (reference.warnings, reference.rank) == ((), 1)
    assert collapsed.fit == standalone[1]
    assert (collapsed.status, collapsed.warnings, collapsed.rank) == ("fitted", (warning,), 2)
    squared_errors = [
        (prediction - report.volume / report.active_days) ** 2
        for (_, prediction), report in zip(collapsed.evaluation.predicted_rates_bbl_day,
                                           reports[28:], strict=True)
    ]
    assert collapsed.evaluation.rmse_bbl_day == pytest.approx(sqrt(sum(squared_errors) / 3))

    changed = compare(reports[:28] + tuple(replace(r, volume=r.volume * 20) for r in reports[28:]))
    assert changed.outcomes[1].warnings == (warning,)
    assert changed.outcomes[1].evaluation != collapsed.evaluation


def test_raw_curve_warns_when_the_bounds_force_high_training_rates():
    reports = _warning_reports(lambda age: 100)
    candidates = tuple(
        decline.ArpsRateCandidate(
            label=label, b=0,
            options=decline.RateTimeOptions(method="ordinary", rate_bounds_bbl_day=bounds,
                                           decline_bounds_per_day=(0, 0.00001)),
        )
        for label, bounds in (("close", (1, 200)), ("high", (300, 400)))
    )
    result = decline.compare_monthly_rate_curves(
        reports, history_start=reports[0].month, holdout_start=reports[28].month,
        cutoff=reports[-1].through, candidates=candidates, include_refit=False,
    )
    close, high = result.outcomes
    assert (close.warnings, close.rank) == ((), 1)
    assert (high.status, high.warnings, high.rank) == ("fitted", ("far_from_training_rates",), 2)
