from datetime import date, timedelta

import pytest

from wellkit import WellkitError, decline, series
from wellkit import production_clock as clock

START = date(2024, 1, 1)
OPTIONS = decline.RateTimeOptions(rate_bounds_bbl_day=(1, 5000),
                                  decline_bounds_per_day=(1e-6, 0.1))
Q0, D, B = 900, 0.004, 0.6


def _rate(age):
    return Q0 * (1 + B * D * age) ** (-1 / B)


def _periods(lengths):
    edge = START
    periods = []
    for length in lengths:
        stop = edge + timedelta(days=length)
        periods.append(series.Period(edge, stop))
        edge = stop
    return periods


def _reports(periods, rate=_rate):
    return [
        clock.IntervalReport(p.start, p.stop, p.stop,
                             p.days * rate((p.start - START).days + p.days / 2), p.days)
        for p in periods
    ]


def _fit(periods, reports, *, base_weight, **shape):
    return decline.fit_interval_rate(
        reports, periods=periods, history_start=START, cutoff=periods[-1].stop,
        options=OPTIONS, base_weight=base_weight, **shape,
    )


@pytest.mark.parametrize("lengths", [[1] * 540, [7] * 78, [1, 3, 7, 10, 19, 31, 45] * 5])
def test_recovers_known_arps_midpoints(lengths):
    periods = _periods(lengths)
    fit = _fit(periods, _reports(periods), base_weight="uniform", b_bounds=(0, 1))
    model = fit.model
    assert (model.q0_bbl_day, model.decline_per_day, model.b) == pytest.approx(
        (Q0, D, B), abs=1e-6, rel=0,
    )


def test_monthly_parity_and_release_isolation():
    periods = _periods([31, 29, 31, 30, 31, 30, 31, 31])
    reports = _reports(periods)
    del reports[1]
    shut = periods[2]
    reports[1] = clock.IntervalReport(shut.start, shut.stop, shut.stop, 0, 0)
    first = reports[0]
    reports[0] = clock.IntervalReport(first.start, first.stop, first.stop, 1000, 10)
    reports.append(clock.IntervalReport(first.start, first.stop, periods[1].stop,
                                        first.volume, first.active_days))
    monthly = [clock.MonthlyReport(r.start, r.stop, r.available_on, r.volume, r.active_days)
               for r in reports]
    cutoff = periods[-1].stop
    expected = decline.fit_monthly_rate_window(
        monthly, history_start=START, cutoff=cutoff, options=OPTIONS, b_bounds=(0, 1),
    )
    result = _fit(periods, reports, base_weight="uniform", b_bounds=(0, 1))
    assert result.model == expected.model
    assert result.objective_bbl_day2 == expected.objective_bbl_day2
    assert result.attempts == expected.attempts
    assert [(p.start, reason) for p, reason in result.exclusions] == list(expected.exclusions)
    assert [o.period.start for o in result.observations] == [o.month for o in expected.observations]
    for actual, month in zip(result.observations, expected.observations, strict=True):
        assert actual.age_days == month.age_days
        assert actual.observed_rate_bbl_day == month.observed_rate_bbl_day
        assert actual.predicted_rate_bbl_day == month.predicted_rate_bbl_day
        assert actual.effective_weight == month.effective_weight
        assert actual.available_on == month.available_on
    late = clock.IntervalReport(first.start, first.stop, cutoff + timedelta(days=1), 1, 1)
    assert _fit(periods, [late, *reports], base_weight="uniform", b_bounds=(0, 1)) == result


def test_active_days_limit_p4_reporting_frequency_effect():
    months = _periods([31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31,
                       31, 28, 31, 30, 31, 30])
    mixed = _periods([p.days for p in months[:12]] + [1] * 181)
    pivot = 366

    def rate(age):
        return _rate(age) if age < pivot else _rate(pivot) * (1 - 0.0004 * (age - pivot))

    monthly, mixed_fit = [_fit(grid, _reports(grid, rate), base_weight="active_days", b=B)
                          for grid in (months, mixed)]
    forecast_start = START + timedelta(days=546)
    forecast_stop = forecast_start + timedelta(days=365)
    volume = monthly.model.volume(forecast_start, forecast_stop)
    assert mixed_fit.model.volume(forecast_start, forecast_stop) == pytest.approx(volume, rel=0.001)


def test_active_days_are_exposure_not_period_length():
    periods = _periods([7] * 4)
    reports = _reports(periods)
    first = reports[0]
    reports[0] = clock.IntervalReport(first.start, first.stop, first.available_on, first.volume / 2, 3.5)
    result = _fit(periods, reports, base_weight="active_days", b=B)
    assert [o.effective_weight for o in result.observations] == pytest.approx([4/7, 8/7, 8/7, 8/7])


def test_weight_choice_is_required_and_restricted():
    periods = _periods([7] * 4)
    with pytest.raises(TypeError, match="base_weight"):
        decline.fit_interval_rate(_reports(periods), periods=periods, history_start=START,
                                  cutoff=periods[-1].stop, options=OPTIONS, b=B)
    with pytest.raises(WellkitError, match="weight"):
        _fit(periods, _reports(periods), base_weight="exposure", b=B)
