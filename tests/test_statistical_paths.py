"""Exercise forecast validation, closures and edge cases through the public API."""

from datetime import date, datetime
from math import log, pi, sqrt

import numpy as np
import pytest

from wellkit import WellkitError
from wellkit.production_clock import Interruption, MonthlyAvailability, MonthlyReport
from wellkit.statistical_decline import FitOptions, Noise, Observation, Weights, fit_monthly, forecast_paths, objective


@pytest.fixture
def fit():
    january, february, march = (date(2024, m, 1) for m in (1, 2, 3))
    reports = [MonthlyReport(january, february, february, 3100., 31.),
               MonthlyReport(february, march, march, 2320., 29.)]
    theta_and_noise = (log(20_000.), log(200.), 0., 1e-9, .5, 2.)
    bounds = tuple((x, x) for x in theta_and_noise)
    return fit_monthly(reports, start=january, cutoff=march, clock="productive",
                       time_unit="day", options=FitOptions(prior=None, bounds=bounds))


def test_leading_closure_preserves_explicit_first_lag(fit):
    april = date(2024, 4, 1)
    out = forecast_paths(fit, horizon=date(2024, 5, 1), seed=2, simulations=1,
                         interruptions=(Interruption(fit.cutoff, april),),
                         previous_residual=log(4.), restart_months=(april,))
    first, second = out.months
    assert first.start_age == first.end_age == second.start_age == 60.
    assert first.monthly.p50 == first.cumulative.p50 == 0.
    delivery = out.monthly_paths[0, 1]
    assert delivery == pytest.approx(second.central_volume * 2., rel=1e-8)
    assert second.monthly.mean == second.monthly.p90 == second.monthly.p50 == second.monthly.p10 == delivery
    assert second.cumulative == second.monthly


def test_tiny_positive_availability_retains_a_volume(fit):
    availability = 1e-19
    result = forecast_paths(fit, horizon=date(2024, 3, 2), seed=0, simulations=1,
                            availability=availability)
    row, = result.months
    expected = 100 / (1 + 60/200)**2 * availability
    assert row.active_days == availability
    assert row.central_volume == pytest.approx(expected, rel=1e-12, abs=0.)
    assert row.monthly.mean == pytest.approx(expected, rel=1e-8, abs=0.)


def test_seed_does_not_advance_global_generator(fit):
    before = np.random.get_state()
    forecast_paths(fit, horizon=date(2024, 4, 1), seed=54, simulations=3)
    after = np.random.get_state()
    assert before[0] == after[0] and before[2:] == after[2:]
    np.testing.assert_array_equal(before[1], after[1])


def test_5v_first_observation_prefers_a_known_zero_lag():
    noise = Noise(.4, .75, 2.)
    tau = .25
    row = Observation(0., 1., tau, restart=True)
    innovation_sd = noise.sigma * sqrt(tau/2)
    boundary_sd = noise.sigma / sqrt(2 * (1-noise.phi**2))
    weights = Weights(half_life=None, availability_power=2.)
    conditional = objective((0., 0., 0.), (row,), loss=noise, weights=weights, previous_residual=0.)
    boundary = objective((0., 0., 0.), (row,), loss=noise, weights=weights)
    assert conditional.data == pytest.approx(tau * log(innovation_sd * sqrt(2*pi)))
    assert boundary.data == pytest.approx(tau * log(boundary_sd * sqrt(2*pi)))


@pytest.mark.parametrize(("arguments", "code"), [
    ({"availability": float("inf")}, "invalid_availability"),
    ({"monthly": ()}, "invalid_availability"),
    ({"monthly": (MonthlyAvailability(date(2024, 3, 1), .5),), "availability": .5},
     "invalid_availability"),
    ({"interruptions": (Interruption(date(2024, 3, 1), date(2024, 3, 5)),
                        Interruption(date(2024, 3, 3), date(2024, 3, 8)))},
     "invalid_interruption"),
    ({"horizon": datetime(2024, 4, 1)}, "invalid_paths"),
    ({"restart_months": (date(2024, 3, 1), date(2024, 3, 1))}, "invalid_paths"),
])
def test_invalid_scenario(fit, arguments, code):
    with pytest.raises(WellkitError) as caught:
        forecast_paths(fit, **(dict(horizon=date(2024, 4, 1), seed=0) | arguments))
    assert caught.value.code == code


def test_real_unconverged_fit_is_rejected():
    months = [date(2024, m, 1) for m in range(1, 9)]
    reports = [MonthlyReport(a, b, b, (b-a).days * rate, (b-a).days)
               for a, b, rate in zip(months[:-1], months[1:], (100, 80, 60, 72, 50, 40, 20), strict=True)]
    fit = fit_monthly(reports, start=months[0], cutoff=months[-1], clock="calendar", time_unit="day",
                      options=FitOptions(max_iterations=1))
    assert not fit.success
    with pytest.raises(WellkitError) as caught:
        forecast_paths(fit, horizon=date(2024, 10, 1), seed=0)
    assert caught.value.code == "fit_not_converged"


def test_late_revision_cannot_change_fitted_parameters_or_conditioned_paths():
    edges = [date(2024, m, 1) for m in range(1, 13)] + [date(2025, 1, 1)]
    rates = (117, 105, 97, 93, 84, 80, 74, 71, 70, 64, 62, 59)
    reports = [MonthlyReport(a, b, b, (b-a).days * rate, (b-a).days)
               for a, b, rate in zip(edges[:-1], edges[1:], rates, strict=True)]
    february = date(2025, 2, 1)
    revision = MonthlyReport(edges[-2], edges[-1], february, 1e6, 1.)
    args = dict(start=edges[0], cutoff=edges[-1], clock="productive", time_unit="day")
    original = fit_monthly(reports, **args)
    as_of = fit_monthly([revision, *reports], **args)
    assert original.success and as_of.success
    assert original.history == as_of.history
    assert (original.theta, original.noise) == (as_of.theta, as_of.noise)

    def conditioned_paths(candidate):
        last = candidate.observations[-1]
        lag = log(last.rate) - candidate.curve.log_rate(last.age)
        return forecast_paths(candidate, horizon=february, seed=1, previous_residual=lag).monthly_paths

    np.testing.assert_array_equal(conditioned_paths(original), conditioned_paths(as_of))
