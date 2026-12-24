"""Chan and Hall diagnostics through the installed public API."""
import json
import math
import runpy
import warnings
from datetime import date, timedelta
from pathlib import Path

import pytest

from wellkit import ExperimentalWarning, WellkitError

with warnings.catch_warnings():
    warnings.simplefilter("ignore", ExperimentalWarning)
    from wellkit.diagnostics import chan_diagnostic, hall_plot, hall_slope
    from wellkit.production_clock import IntervalReport, prepare_interval_history
    from wellkit.series import Period

ROOT = Path(__file__).resolve().parents[1]
CHAN = json.loads((ROOT / "specs/cases/chan-water-oil-ratio.json").read_text(encoding="utf-8"))
HALL = json.loads((ROOT / "specs/cases/hall-plot.json").read_text(encoding="utf-8"))
EVALUATION = runpy.run_path(str(ROOT / "evaluation/evaluate_water_diagnostics.py"))


def history(volumes, days=10, active=None, start=date(2020, 1, 1)):
    periods = [Period(start + timedelta(k * days), start + timedelta((k + 1) * days))
               for k in range(len(volumes))]
    active = [days] * len(volumes) if active is None else active
    reports = [IntervalReport(p.start, p.stop, p.stop, v, a)
               for p, v, a in zip(periods, volumes, active) if v is not None]
    return prepare_interval_history(reports, periods=periods, start=start, cutoff=periods[-1].stop)


def chan(clock="calendar", gaps="bridge", smoothing=0.0, **changes):
    case = CHAN["hand_worked"] | changes
    water_active = case["active_days"].copy()
    if "water_active_days" in changes:
        water_active[0] = changes["water_active_days"]
    water = case["water"]
    return chan_diagnostic(
        history(case["oil"], active=case["active_days"]),
        history(water, active=water_active[:len(water)]),
        clock=clock, gaps=gaps, smoothing_decades=smoothing)


def hall(**changes):
    case = HALL["hand_worked"] | {"prior_volume": 0, "smoothing_decades": 0.0} | changes
    return hall_plot(history(case["volume"], active=case["injecting_days"]), case["pressure_psi"],
                     reservoir_pressure_psi=case["reservoir_pressure_psi"],
                     prior_volume=case["prior_volume"],
                     smoothing_decades=case["smoothing_decades"])


@pytest.mark.parametrize("clock", ["calendar", "productive"])
def test_chan_hand_worked_points_and_exclusions(clock):
    result = chan(clock)
    case = CHAN["hand_worked"]
    assert [[p.elapsed_days, p.age_days, p.water_oil_ratio] for p in result.points] \
        == case["points"][clock]
    assert [[e.elapsed_days, e.reason] for e in result.excluded] == case["excluded"][clock]


def test_chan_derivative_is_bourdet_over_age():
    points = chan().points
    # Endpoint: one-sided slope in ln(t), divided by the age.
    assert math.isclose(points[0].water_oil_ratio_derivative_per_day,
                        (1 - 0) / math.log(15 / 5) / 5)
    left, right = math.log(25 / 15), math.log(55 / 25)
    expected = ((3 - 1) / left * right + (4 - 3) / right * left) / (left + right) / 25
    assert math.isclose(points[2].water_oil_ratio_derivative_per_day, expected)
    assert [p.window_complete for p in points] == [False, True, True, True, False]


def test_chan_gap_rule_splits_the_derivative():
    split = chan(gaps="split").points
    bridged = chan(gaps="bridge").points
    # The run before the excluded periods ends one-sided instead of reaching across.
    assert math.isclose(split[2].water_oil_ratio_derivative_per_day,
                        (3 - 1) / math.log(25 / 15) / 25)
    assert split[2].water_oil_ratio_derivative_per_day != bridged[2].water_oil_ratio_derivative_per_day


def test_chan_window_needs_data_on_both_sides():
    points = chan_diagnostic(history([1] * 40), history(list(range(40))), clock="calendar",
                             gaps="split", smoothing_decades=0.2).points
    for point in points:
        assert point.window_complete == (point.age_days >= 5 * 10 ** 0.2
                                         and point.age_days <= 395 / 10 ** 0.2)


def test_chan_single_period_has_no_derivative():
    point, = chan_diagnostic(history([1]), history([1]), clock="calendar", gaps="split",
                             smoothing_decades=0).points
    assert point.water_oil_ratio_derivative_per_day is None and not point.window_complete


def test_chan_monthly_rows_from_first_production():
    from wellkit.production_clock import MonthlyReport, prepare_monthly_history

    def monthly(volumes):
        return prepare_monthly_history(
            [MonthlyReport(date(2020, m, 1), date(2020, m + 1, 1), date(2020, m + 1, 1), v, 20)
             for m, v in enumerate(volumes, 1)], start=date(2020, 1, 1), cutoff=date(2020, 4, 1))

    result = chan_diagnostic(monthly([10, 10, 10]), monthly([1, 2, 3]), clock="productive",
                             gaps="split", smoothing_decades=0)
    assert [p.age_days for p in result.points] == [10, 30, 50]


@pytest.mark.parametrize("rejection", CHAN["rejections"], ids=lambda r: r["code"])
def test_chan_rejections(rejection):
    changes = {k: v for k, v in rejection.items() if k != "code"}
    if "smoothing_decades" in changes:
        changes["smoothing"] = changes.pop("smoothing_decades")
    with pytest.raises(WellkitError) as error:
        chan(**changes)
    assert error.value.code == rejection["code"]


def test_chan_rejects_histories_with_removed_or_shifted_periods():
    rows = history([1, 1, 1])
    with pytest.raises(WellkitError) as error:
        chan_diagnostic((rows[0], rows[2]), (rows[0], rows[2]), clock="calendar", gaps="split",
                        smoothing_decades=0)
    assert error.value.code == "invalid_history"
    with pytest.raises(WellkitError) as error:
        chan_diagnostic(rows, history([1, 1, 1], start=date(2021, 1, 1)), clock="calendar",
                        gaps="split", smoothing_decades=0)
    assert error.value.code == "shape_mismatch"


def test_chan_published_figure():
    """Seright 1997, Fig. 14: the plotted WOR' from the plotted WOR."""
    case = CHAN["published"]
    times, ratios, derivatives = zip(*case["rows"])

    def ratio(t):
        for (a, u), (b, v) in zip(zip(times, ratios), zip(times[1:], ratios[1:])):
            if a <= t <= b:
                return u * (t / a) ** (math.log(v / u) / math.log(b / a))
        return None

    water = [None if (r := ratio(10 * k + 5)) is None else 100 * r for k in range(650)]
    result = chan_diagnostic(history([100.0] * 650), history(water), clock="calendar",
                             gaps="split", smoothing_decades=0.05)
    for time, _, printed in case["rows"][1:-1]:
        point = min(result.points, key=lambda p: abs(p.age_days - time))
        assert math.isclose(point.water_oil_ratio_derivative_per_day, printed,
                            rel_tol=case["relative_tolerance"]), time


def test_hall_hand_worked_points_and_exclusions():
    plot = hall()
    case = HALL["hand_worked"]
    assert [[p.elapsed_days, p.cumulative_volume, p.pressure_integral_psi_days]
            for p in plot.points] == case["points"]
    assert [[e.elapsed_days, e.reason] for e in plot.excluded] == case["excluded"]
    assert not any(p.after_omitted_data for p in plot.points)
    omitted = hall(reservoir_pressure_psi="omitted")
    assert [p.pressure_integral_psi_days for p in omitted.points] == case["omitted_reference_integral"]


def test_hall_marks_values_after_missing_data():
    plot = hall(volume=[1000, None, 1000], injecting_days=[10, None, 10],
                pressure_psi=[1100, None, 1100])
    assert [p.after_omitted_data for p in plot.points] == [False, True]
    assert hall_slope(plot, start_volume=0, stop_volume=5000).spans_omitted_data
    assert not hall_slope(hall(), start_volume=0, stop_volume=9000).spans_omitted_data


def test_hall_prior_volume_moves_the_derivative_only():
    plain, prior = hall(), hall(prior_volume=10_000)
    assert [p.cumulative_volume for p in prior.points] == [11000, 13000, 16000]
    assert [p.pressure_integral_psi_days for p in prior.points] \
        == [p.pressure_integral_psi_days for p in plain.points]
    assert math.isclose(prior.points[0].derivative_psi_days, 3000 / math.log(13 / 11))


def test_hall_injecting_days_without_volume_add_pressure_but_no_derivative():
    plot = hall(volume=[1000, 0, 1000], injecting_days=[10, 10, 10],
                pressure_psi=[1100, 1100, 1100])
    assert [p.pressure_integral_psi_days for p in plot.points] == [1000, 2000, 3000]
    assert [p.derivative_psi_days is None for p in plot.points] == [False, True, False]


def test_hall_slope_of_the_hand_worked_window():
    fit = hall_slope(hall(), start_volume=1000, stop_volume=3000)
    assert (fit.slope_psi_days_per_volume, fit.intercept_psi_days) == (1.5, -500)
    assert (fit.point_count, fit.first_volume, fit.last_volume) == (2, 1000, 3000)
    assert fit.rms_residual_psi_days == 0


@pytest.mark.parametrize("rejection", HALL["rejections"], ids=lambda r: r["code"])
def test_hall_rejections(rejection):
    changes = {k: v for k, v in rejection.items() if k != "code"}
    with pytest.raises(WellkitError) as error:
        if "window" in changes:
            start, stop = changes["window"]
            hall_slope(hall(), start_volume=start, stop_volume=stop)
        else:
            hall(**changes)
    assert error.value.code == rejection["code"]


def test_hall_published_field_case():
    """Milne Point J-23A: the report's Hall curve from its plotted rate and pressure."""
    case = HALL["published"]
    volumes, days, pressures = zip(*case["periods"])
    rows = history(list(volumes), days=case["period_days"], active=list(days),
                   start=date.fromisoformat(case["start"]))

    def plot(offset):
        return hall_plot(rows, [None if p is None else p + offset for p in pressures],
                         reservoir_pressure_psi="omitted", prior_volume=0, smoothing_decades=0.1)

    def integral(result, volume):
        points = result.points
        for a, b in zip(points, points[1:]):
            if a.cumulative_volume <= volume <= b.cumulative_volume:
                share = (volume - a.cumulative_volume) / (b.cumulative_volume - a.cumulative_volume)
                return a.pressure_integral_psi_days + share * (
                    b.pressure_integral_psi_days - a.pressure_integral_psi_days)
        raise AssertionError(volume)

    published = dict(case["curve"])
    end = case["fit_volume_bbl"]
    base = plot(0)
    injecting = sum(p.injecting_days for p in base.points if p.cumulative_volume <= end)
    offset = (published[end] - integral(base, end)) / injecting
    fitted = plot(offset)
    for volume, value in published.items():
        if volume >= case["tolerance_from_volume_bbl"]:
            assert math.isclose(integral(fitted, volume), value,
                                rel_tol=case["relative_tolerance"]), volume
    start, stop = case["slope_window_bbl"]
    inside = [(volume, value) for volume, value in case["curve"] if start <= volume <= stop]
    mean_x, mean_y = (sum(column) / len(inside) for column in zip(*inside))
    slope = (sum((x - mean_x) * (y - mean_y) for x, y in inside)
             / sum((x - mean_x) ** 2 for x, _ in inside))
    assert math.isclose(
        hall_slope(fitted, start_volume=start, stop_volume=stop).slope_psi_days_per_volume,
        slope, rel_tol=case["slope_relative_tolerance"])


def test_hall_published_derivative_figure():
    """Arnold 2021, Fig. 5: the plotted derivative from the plotted Hall integral."""
    case = HALL["published_derivative"]
    step = case["step_bbl"]

    def integral(volume):
        for (a, u), (b, v) in zip(case["integral"], case["integral"][1:]):
            if a <= volume <= b:
                return u + (v - u) * (volume - a) / (b - a)
        raise AssertionError(volume)

    count = case["integral"][-1][0] // step
    # One day per step: the pressure-day of a step is the rise of the integral over it.
    plot = hall_plot(history([step] * count, days=1),
                     [integral(step * (k + 1)) - integral(step * k) for k in range(count)],
                     reservoir_pressure_psi="omitted", prior_volume=0, smoothing_decades=0.05)
    points = {point.cumulative_volume: point for point in plot.points}
    for volume, printed in case["derivative"]:
        assert math.isclose(points[volume].derivative_psi_days, printed,
                            rel_tol=case["relative_tolerance"]), volume


def test_producing_clock_survives_shut_ins_and_choke_changes():
    """WOR is (producing days / 100) squared; the total rate changes and the well closes."""
    closed = {12, 13, 14, 30}
    active = [0 if k in closed else 10 for k in range(60)]
    ages, producing = [], 0
    for days in active:
        ages.append(producing + days / 2)
        producing += days

    def run(rates, gaps="bridge", clock="productive"):
        oil = [q * d for q, d in zip(rates, active)]
        water = [o * (age / 100) ** 2 for o, age in zip(oil, ages)]
        return chan_diagnostic(history(oil, active=active), history(water, active=active),
                               clock=clock, gaps=gaps, smoothing_decades=0)

    steady = run([100] * 60)
    choked = run([100 if k < 20 else 40 if k < 40 else 160 for k in range(60)])
    for a, b in zip(steady.points, choked.points):
        assert math.isclose(a.water_oil_ratio, b.water_oil_ratio)
        assert math.isclose(a.water_oil_ratio_derivative_per_day,
                            b.water_oil_ratio_derivative_per_day)
    assert [e.reason for e in choked.excluded] == ["closed"] * 4
    for point in choked.points:
        if point.window_complete and point.age_days > 100:
            assert math.isclose(point.water_oil_ratio_derivative_per_day,
                                2 * point.age_days / 100 ** 2, rel_tol=0.01)
    # On the calendar clock the closed time passes, so the same ratios give lower slopes.
    calendar = run([100] * 60, clock="calendar")
    assert calendar.points[-1].age_days == steady.points[-1].age_days + 40
    # "split" ends the stencil at each shut-in; "bridge" reaches across it.
    split = run([100] * 60, gaps="split")
    assert not split.points[11].window_complete and steady.points[11].window_complete


def test_hall_noise_and_smoothing():
    """The figures the Hall spec quotes for 200 psi of pressure noise."""
    rows = {(noise, smoothing): (derivative, slope)
            for noise, smoothing, derivative, slope in EVALUATION["hall_sweep"]()}
    assert rows[200, 0.0][0] > 0.3 > 0.15 > rows[200, 0.1][0]
    assert rows[200, 0.1][1] < 0.12


def test_closed_forms():
    EVALUATION["check_closed_forms"]()


def test_derivative_informativeness_figures_of_the_guide():
    """The figures the guide quotes: unsmoothed noisy data carry no information."""
    median, wrong_sign = EVALUATION["measure"](EVALUATION["power_law_case"](
        0.5, days=1, noise=0.05, smoothing=0.0))
    assert median > 10 and wrong_sign > 0.4
    median, wrong_sign = EVALUATION["measure"](EVALUATION["power_law_case"](
        0.5, days=1, noise=0.05, smoothing=0.2))
    assert median < 0.25 and wrong_sign < 0.02
