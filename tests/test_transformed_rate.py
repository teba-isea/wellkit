"""Synthetic checks for the transformed monthly fit."""

from dataclasses import replace
from datetime import date, timedelta
from math import exp, log1p

import pytest

from wellkit import WellkitError, decline
from wellkit.production_clock import MonthlyReport


START = date(2023, 1, 1)
MONTHS = tuple(date(2023, month, 1) for month in range(1, 13))


def _report(month, rate, *, release=None):
    end = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    days = (end - month).days
    return MonthlyReport(month, end, release or end, rate * days, days)


@pytest.fixture
def api():
    if hasattr(decline, "fit_monthly_rate_transformed"):
        return decline.fit_monthly_rate_transformed, decline.TransformedRateOptions
    from wellkit._kernels.decline.transformed_rate import TransformedRateOptions, fit

    return fit, TransformedRateOptions


def _options(cls, *, robust=False, bounds=(1, 4000), decline_bounds=(0, 0.1)):
    return cls(rate_bounds_bbl_day=bounds, decline_bounds_per_day=decline_bounds,
               method="soft_l1" if robust else "ordinary",
               transform_scale=0.07 if robust else None,
               loss_scale_bbl_day=40 if robust else None)


@pytest.mark.parametrize("b", [0, 1e-6, 0.5, 1])
@pytest.mark.parametrize("robust", [False, True])
def test_exact_late_window_with_tiny_weight(api, b, robust):
    fit, cls = api
    start = date(2013, 1, 1)
    reports = []
    for month in MONTHS[:8]:
        sample = _report(month, 1)
        age = ((month - start).days + (sample.through - start).days) / 2
        dt = 0.0012 * age
        rate = 1800 * exp(-dt if b == 0 else -log1p(b * dt) / b)
        reports.append(_report(month, rate))
    result = fit(reports, history_start=start, cutoff=MONTHS[8], window_start=START,
                 weights={row.month: 1e-12 if i == 0 else 1
                          for i, row in enumerate(reports)}, options=_options(cls, robust=robust), b=b)
    assert result.model.q0_bbl_day == pytest.approx(1800, rel=1e-9)
    assert result.model.decline_per_day == pytest.approx(0.0012, rel=1e-9)
    assert result.trials[0].optimality_gap <= result.trials[0].gap_tolerance
    assert result.transformed_objective < 1e-22


@pytest.mark.parametrize("b", [0, 0.5, 1])
@pytest.mark.parametrize("bounds", [(1, 4000), (1, 750)])
def test_weight_one_agrees_with_dated_fit(api, b, bounds):
    fit, cls = api
    rates = (850, 765, 700, 610)
    months = tuple(MONTHS[i] for i in (1, 3, 5, 8))  # All have an integer midpoint age.
    reports = [_report(month, rate) for month, rate in zip(months, rates, strict=True)]
    options = _options(cls, bounds=bounds)
    result = fit(reports, history_start=START, cutoff=MONTHS[9], options=options, b=b)
    points = [
        decline.RatePoint(row.month + timedelta(days=(row.through - row.month).days // 2), rate)
        for row, rate in zip(reports, rates, strict=True)
    ]
    classic = decline.fit_rate_time(
        points,
        decline.RateTimeFixedB(b=b, reference_rate_bbl_day=result.reference_rate_bbl_day,
                              rate_bounds_bbl_day=bounds, decline_bounds_per_day=(0, 0.1)),
        origin=START,
    )
    assert result.model.q0_bbl_day == pytest.approx(classic.model.q0_bbl_day, rel=1e-12)
    assert result.model.decline_per_day == pytest.approx(classic.model.decline_per_day, rel=1e-12)
    assert result.transformed_objective * (b or 1) ** 2 == pytest.approx(classic.loss, rel=1e-12)


@pytest.mark.parametrize("robust", [False, True])
def test_weight_two_equals_duplicate_at_fixed_reference(robust):
    from wellkit._kernels.decline.transformed_rate import _bounded_line

    # Repeating an age is only possible below monthly selection. Hold r fixed.
    ages = (15.5, 45, 74.5, 105)
    rates = (920, 827, 711, 652)
    kwargs = dict(b=0.5, reference=800, rate_bounds=(1, 2000), decline_bounds=(0, 0.1),
                  scale=0.06 if robust else None)
    weighted = _bounded_line(ages, rates, (1, 2, 1, 1), **kwargs)
    repeated = _bounded_line((ages[0], ages[1], *ages[1:]), (rates[0], rates[1], *rates[1:]),
                             (1, 1, 1, 1, 1), **kwargs)
    assert weighted[0][0] == pytest.approx(repeated[0][0], rel=1e-12)


@pytest.mark.parametrize("robust", [False, True])
def test_exact_flat_bound_and_grid_tie(api, robust):
    fit, cls = api
    reports = [_report(month, 900) for month in MONTHS[:6]]
    result = fit(reports, history_start=START, cutoff=MONTHS[6],
                 options=_options(cls, robust=robust, bounds=(1, 900)), b_grid=(0, 1e-6, 0.5, 1))
    assert result.b_identified is False
    assert result.b_on_grid_edge is True
    assert result.model.b == 0
    for trial in result.trials:
        assert trial.tied
        assert trial.transformed_objective == 0
        assert set(trial.active_bounds) == {("q0_bbl_day", "upper"), ("decline_per_day", "lower")}


def test_nearly_flat_edge_needs_its_own_certificate(api):
    fit, cls = api
    reports = []
    for month in MONTHS[:8]:
        days = (_report(month, 1).through - month).days
        reports.append(_report(month, 900 * exp(-1e-11 * ((month - START).days + days / 2))))
    result = fit(reports, history_start=START, cutoff=MONTHS[8], options=_options(cls), b=0)
    assert result.model.decline_per_day == pytest.approx(1e-11, rel=1e-5)
    assert ("decline_per_day", "lower") not in result.trials[0].active_bounds


@pytest.mark.parametrize("robust", [False, True])
def test_rate_scale_invariance(api, robust):
    fit, cls = api
    rates = (898, 830, 661, 701, 557, 487, 480, 450)
    reports = [_report(month, rate) for month, rate in zip(MONTHS, rates)]
    options = _options(cls, robust=robust)
    kwargs = dict(history_start=START, cutoff=MONTHS[8], b_grid=(0, 0.25, 0.5, 0.75, 1))
    result = fit(reports, options=options, **kwargs)
    factor = 17.0
    scaled = fit([replace(row, volume=row.volume * factor) for row in reports],
                 options=replace(options, rate_bounds_bbl_day=(factor, 4000 * factor),
                                 loss_scale_bbl_day=40 * factor if robust else None), **kwargs)
    assert scaled.model.b == result.model.b
    assert scaled.model.q0_bbl_day == pytest.approx(result.model.q0_bbl_day * factor, rel=1e-12)
    assert scaled.model.decline_per_day == pytest.approx(result.model.decline_per_day, rel=1e-12)


@pytest.mark.parametrize("window", [{"start_rule": "latest_peak"}, {"last_n": 4}])
@pytest.mark.parametrize("cutoff", [MONTHS[6], MONTHS[9]])
def test_fit_boundary_isolation(api, window, cutoff):
    fit, cls = api
    rates = (890, 800, 712, 751, 605, 540, 520, 490, 462)
    history = tuple(_report(month, rate) for month, rate in zip(MONTHS, rates) if month < cutoff)
    future = (_report(cutoff, 2900),)
    late = _report(history[-2].month, 500, release=cutoff + timedelta(days=1))
    kwargs = dict(history_start=START, options=_options(cls, robust=True),
                  b_grid=(0, 0.5, 1), half_life_months=3, **window)
    baseline = fit(history, cutoff=cutoff, **kwargs)
    assert fit((*history, *future, late), cutoff=cutoff, **kwargs) == baseline
    assert fit((*history, replace(late, available_on=cutoff)), cutoff=cutoff, **kwargs) != baseline
    later_cut = date(cutoff.year, cutoff.month + 1, 1)
    assert fit((*history, _report(cutoff, 320)), cutoff=later_cut, **kwargs).model != baseline.model


@pytest.mark.parametrize("selection", [{}, {"b": 0, "b_grid": (0, 1)}, {"b": 1e-7},
                                       {"b_grid": (1, 0)}, {"b_grid": (0, 0)}])
def test_invalid_b(api, selection):
    fit, cls = api
    with pytest.raises(WellkitError) as captured:
        fit([], history_start=START, cutoff=MONTHS[8], options=_options(cls), **selection)
    assert captured.value.code == "invalid_b"


def _monthly_curve(month_count, rate_at_age):
    boundaries = tuple(date(START.year + i // 12, i % 12 + 1, 1) for i in range(month_count + 1))
    reports = []
    for start, end in zip(boundaries, boundaries[1:]):
        days = (end - start).days
        age = (start - START).days + days / 2
        reports.append(MonthlyReport(start, end, end, rate_at_age(age) * days, days))
    return tuple(reports)


def test_grid_prefers_lowest_exponent_within_rate_loss_margin():
    # Exact harmonic data make b=1 strictly better in rate loss. The tiny
    # decline puts all three losses within the absolute margin.
    reports = _monthly_curve(12, lambda age: 500 / (1 + 0.00002 * age))
    result = decline.fit_monthly_rate_transformed(
        reports, history_start=START, cutoff=reports[-1].through, b_grid=(0, 0.5, 1),
        options=_options(decline.TransformedRateOptions),
    )
    exponential, hyperbolic, harmonic = result.trials
    assert harmonic.objective_bbl_day2 < hyperbolic.objective_bbl_day2 < exponential.objective_bbl_day2
    assert tuple(trial.b for trial in result.trials if trial.tied) == (0, 0.5, 1)
    assert result.model.b == 0
    assert result.b_identified is False


def test_vanishing_screen_needs_a_feasible_witness():
    reports = _monthly_curve(24, lambda age: 500 * exp(-0.002 * age))
    # Even the highest feasible initial rate is below half the smallest
    # observation. No feasible exponential can serve as a witness.
    result = decline.fit_monthly_rate_transformed(
        reports, history_start=START, cutoff=reports[-1].through, b=0,
        options=_options(decline.TransformedRateOptions, bounds=(0.001, 10),
                         decline_bounds=(0, 0.01)),
    )
    assert result.model.q0_bbl_day == pytest.approx(10)
    assert "vanishing_curve" not in result.trials[0].diagnostics


def test_vanishing_screen_flags_reciprocal_collapse():
    reports = _monthly_curve(24, lambda age: 500 * exp(-0.01 * age))
    with pytest.raises(WellkitError) as raised:
        decline.fit_monthly_rate_transformed(
            reports, history_start=START, cutoff=reports[-1].through, b=1,
            options=_options(decline.TransformedRateOptions, bounds=(0.001, 50_000),
                             decline_bounds=(0, 0.3)),
        )
    assert raised.value.code == "fit_failed"
    trial, = raised.value.context["trials"]
    assert trial["status"] == "vanishing_curve"


def test_certificate_rejects_suboptimal_interior_iterate(monkeypatch):
    from wellkit._kernels.decline import transformed_rate

    reports = _monthly_curve(12, lambda age: 500 * exp(-0.004 * age))
    stationary = transformed_rate._stationary

    def displaced_stationary(*args):
        level, slope = stationary(*args)
        return level + 0.01, slope

    # Shift the log-rate intercept while leaving scoring, the gap
    # calculation and the final acceptance check intact.
    monkeypatch.setattr(transformed_rate, "_stationary", displaced_stationary)
    with pytest.raises(WellkitError) as raised:
        decline.fit_monthly_rate_transformed(
            reports, history_start=START, cutoff=reports[-1].through, b=0,
            options=_options(decline.TransformedRateOptions),
        )
    assert raised.value.code == "fit_failed"
    trial, = raised.value.context["trials"]
    assert trial["q0_bbl_day"] == pytest.approx(500 * exp(0.01))
    assert trial["optimality_gap"] > trial["gap_tolerance"]
    assert trial["status"] == "certificate_failed"


@pytest.mark.parametrize(
    "rates, weights, predicted, marked",
    [
        ((100,) * 5, (1,) * 5, (210,) * 5, True),
        ((100,) * 5, (1,) * 5, (49,) * 5, True),
        ((100,) * 5, (1,) * 5, (50, 50, 200, 200, 200), False),
        ((100,) * 5, (1,) * 5, (50 - 2e-11, 50, 200 + 1e-10, 200, 200), False),
        ((100,) * 5, (2, 1, 1, 1, 1), (220, 100, 220, 100, 100), False),
        ((100,) * 5, (3, 1, 1, 1, 1), (220, 100, 220, 100, 100), True),
        ((100, 100, 10_000, 100, 100), (1,) * 5, (100,) * 5, False),
    ],
    ids=("high", "low", "factor-two", "relative-slack", "exact-half", "over-half", "spike"),
)
def test_far_from_training_rates_uses_smoothed_weighted_volume(rates, weights, predicted, marked):
    from wellkit._kernels.decline.transformed_rate import _far_from_training_rates, _smoothed_training

    smoothed, volume = _smoothed_training((15, 45, 75, 105, 135), rates, weights)
    assert _far_from_training_rates(smoothed, volume, predicted) is marked
