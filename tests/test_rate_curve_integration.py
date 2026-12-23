"""Exercise the installed comparison with the real transformed fit."""

from dataclasses import replace
from datetime import date, timedelta
from math import exp, sqrt

import pytest

from wellkit import decline
from wellkit.production_clock import MonthlyReport


START = date(2024, 1, 1)
HOLDOUT = date(2025, 1, 1)
CUTOFF = date(2025, 7, 1)
BOUNDS = dict(rate_bounds_bbl_day=(10, 3000), decline_bounds_per_day=(0, 0.03))


def _compare(reports, candidates, **overrides):
    request = dict(history_start=START, test_start=HOLDOUT, test_stop=CUTOFF)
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
        decline.ArpsRateCandidate(label="grid", options=transformed, b_grid=(0.2, 0.5, 0.8)),
        decline.ArpsRateCandidate(label="harmonic", options=decline.RateTimeOptions(**BOUNDS), b=1),
        decline.ArpsRateCandidate(label="log", options=transformed, b=0),
        decline.DuongRateCandidate(label="duong", options=duong),
    )


def test_four_families_share_the_real_history(reports, candidates):
    result = _compare(reports, candidates)
    assert result.families_not_requested == ()
    assert result.scored_months == 6
    assert tuple(o.family for o in result.outcomes) == ("hyperbolic", "harmonic", "exponential", "duong")
    assert tuple(o.label for o in result.outcomes) == tuple(c.label for c in candidates)
    assert result.outcomes[0].fit == decline.fit_monthly_rate_window(
        reports, history_start=START, cutoff=HOLDOUT, options=candidates[0].options,
        b_grid=candidates[0].b_grid)
    assert result.outcomes[-1].fit == decline.fit_monthly_rate_duong(
        reports, history_start=START, cutoff=HOLDOUT, options=candidates[-1].options)

    reserved = reports[12:18]
    for outcome in result.outcomes:
        assert outcome.status == "fitted"
        assert outcome.fit_months == tuple(report.month for report in reports[:12])
        assert tuple(p.month for p in outcome.predictions) == tuple(r.month for r in reserved)
        squared = [(p.rate_bbl_day - r.volume / r.active_days) ** 2
                   for p, r in zip(outcome.predictions, reserved, strict=True)]
        assert outcome.errors[0].rmse == pytest.approx(sqrt(sum(squared) / 6))


def test_test_stop_isolates_revisions_and_future_months(reports, candidates):
    baseline = _compare(reports[:-1], candidates)
    late = CUTOFF + timedelta(days=1)
    revisions = tuple(replace(report, available_on=late, volume=report.volume * 1.7)
                      for report in (reports[10], reports[15]))
    assert _compare(reports + revisions, candidates) == baseline

    on_time = tuple(replace(report, available_on=CUTOFF) for report in revisions)
    changed = _compare(reports[:-1] + on_time, candidates)
    assert changed.test_rows != baseline.test_rows
    assert changed.history_rows == baseline.history_rows
    assert tuple(o.fit for o in changed.outcomes) == tuple(o.fit for o in baseline.outcomes)

    # Moving test_stop is a test-only control that admits the future report.
    later = reports[-1].available_on
    assert (_compare(reports, candidates, test_stop=later).scored_months
            == _compare(reports[:-1], candidates, test_stop=later).scored_months + 1)


def test_test_months_reach_no_fit(reports, candidates):
    def compare(sample):
        return _compare(sample, candidates, start_rule="latest_peak")

    training_revision = replace(reports[2], available_on=HOLDOUT + timedelta(days=1),
                                volume=reports[2].volume * 1.1)
    reserved = tuple(replace(report, volume=report.volume * 3) for report in reports[12:18])
    closed = replace(reserved[-1], volume=0, active_days=0)
    changed_reports = reports[:12] + reserved[:-1] + (closed, training_revision)
    baseline = compare(reports)
    changed = compare(changed_reports)
    assert changed.scored_months == baseline.scored_months - 1
    assert changed.test_rows[-1].exclusion == "closed"
    for original, updated in zip(baseline.outcomes, changed.outcomes, strict=True):
        assert original.fit is not None
        assert original.fit == updated.fit
        assert original.errors != updated.errors

    on_boundary = compare(changed_reports[:-1] + (replace(training_revision, available_on=HOLDOUT),))
    assert on_boundary.outcomes[0].fit.trials != baseline.outcomes[0].fit.trials
    assert on_boundary.outcomes[-1].fit.model != baseline.outcomes[-1].fit.model


def test_a_failed_curve_stays_visible(reports, candidates):
    bad = replace(candidates[-1], label="late origin",
                  options=replace(candidates[-1].options, origin=date(2024, 2, 1), anchor=HOLDOUT))
    result = _compare(reports, (*candidates, bad), test_stop=date(2025, 3, 1))
    assert result.scored_months == 2
    for outcome in result.outcomes[:-1]:
        assert outcome.errors[0].months == 2
    failed = result.outcomes[-1]
    assert (failed.label, failed.status) == ("late origin", "failed")
    assert (failed.failure.stage, failed.failure.code) == ("fit", "invalid_origin")
    assert failed.failure.message
    assert failed.errors == ()
