"""Public behavior of the monthly adapter and bounded fit."""

from datetime import date

import pytest

from wellkit import WellkitError
from wellkit.production_clock import MonthlyReport
from wellkit.statistical_decline import Curve, FitOptions, Prior, fit_monthly


def gaussian_options(*, gap_policy="reset"):
    theta = Curve(100, .01, .4).to_theta()
    bounds = tuple((value, value) for value in (*theta, .1, 0, 2))
    return FitOptions(bounds=bounds, prior=Prior(phi_beta=None, p_beta=None), gap_policy=gap_policy)


def test_partial_month_and_release_cutoff():
    jan, feb, mar, apr = (date(2024, month, 1) for month in range(1, 5))
    cutoff = date(2024, 3, 11)
    reports = [
        MonthlyReport(jan, feb, feb, 1550, 15.5),
        MonthlyReport(feb, mar, mar, 0, 0),
        MonthlyReport(mar, cutoff, cutoff, 400, 5),
        MonthlyReport(mar, apr, apr, 900, 30),
    ]
    args = dict(start=jan, cutoff=cutoff, time_unit="day")
    active = fit_monthly(reports, **args, clock="productive", options=gaussian_options())
    assert active.success and active.iterations == 0
    assert active.cutoff_age == 20.5
    assert [(o.age, o.rate, o.availability, o.restart) for o in active.observations] == [
        (7.75, 100, .5, False), (18, 80, .5, True),
    ]
    assert active.exclusions == ((feb, "closed"),)
    assert active.history[-1].reported_through == cutoff
    assert active.bound_contacts[-2:] == (("phi", "fixed"), ("p", "fixed"))
    assert active.median_rate(active.cutoff_age) == active.curve.rate(20.5)

    calendar = fit_monthly(reports, **args, clock="calendar",
                           options=gaussian_options(gap_policy="retained"))
    assert calendar.cutoff_age == 70
    assert [(o.age, o.restart) for o in calendar.observations] == [(15.5, False), (65, False)]


def test_productive_cutoff_age_is_unknown_after_missing_exposure():
    jan, feb, mar, apr = (date(2024, month, 1) for month in range(1, 5))
    reports = [MonthlyReport(jan, feb, feb, 3100, 31), MonthlyReport(feb, mar, mar, 2610, 29)]
    active = fit_monthly(reports, start=jan, cutoff=apr, clock="productive", time_unit="month",
                         options=gaussian_options())
    assert active.success
    assert active.cutoff_age is None
    with pytest.raises(WellkitError) as caught:
        active.median_rate(3)
    assert caught.value.code == "unknown_cutoff_age"


def test_bound_support_and_curve_tail_rejections():
    with pytest.raises(WellkitError) as caught:
        gaussian = gaussian_options()
        FitOptions(bounds=gaussian.bounds)
    assert caught.value.code == "invalid_statistical_input"

    with pytest.raises(WellkitError) as caught:
        Curve(100, .01, 1).integral(0)
    assert caught.value.code == "divergent_integral"
