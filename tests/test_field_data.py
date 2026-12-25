"""Data as a client's database gives them: bulk loads, bad rows, absent days and doubtful depths."""

from dataclasses import replace
from datetime import date, timedelta
import re
import warnings

import numpy as np
import pytest

from wellkit import (WellkitError, call, decline, multiphase, production, production_clock as clock,
                     ratio_fit, serialize, series, well)
from wellkit.serialize import _export

from .test_call import REQUESTS

FIRST, LOADED = date(2020, 1, 1), date(2024, 6, 30)


def _month(index):
    return date(2020 + index // 12, index % 12 + 1, 1)


def _reports(count=30, *, released=None, volume=lambda i: 3000 / (1 + 0.05 * i), days=lambda i: 28):
    return [clock.MonthlyReport(_month(i), _month(i + 1), released or _month(i + 1), volume(i), days(i))
            for i in range(count)]


OPTIONS = decline.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 0.05))
DUONG = decline.DuongRateOptions(origin=date(2019, 12, 1), anchor=date(2020, 2, 1),
                                 rate_bounds_bbl_day=(1, 1000), a_bounds=(0.1, 10),
                                 m_bounds=(1.01, 2), method="ordinary")
PERIODS = [series.Period(_month(i), _month(i + 1)) for i in range(24)]


def _fit(reports, **more):
    return decline.fit_monthly_rate_window(reports, history_start=FIRST, cutoff=_month(24), b=0.5,
                                           options=OPTIONS, **more)


def _transformed(reports, **more):
    options = decline.TransformedRateOptions(
        method="ordinary", rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, 0.05))
    return decline.fit_monthly_rate_window(reports, history_start=FIRST, cutoff=_month(24), b=0.5,
                                           options=options, **more)


def _duong(reports, **more):
    with warnings.catch_warnings():  # Duong fits are experimental
        warnings.simplefilter("ignore")
        return decline.fit_monthly_rate_duong(reports, history_start=FIRST, cutoff=_month(24),
                                              options=DUONG, **more)


def _interval_reports(reports):
    return [clock.IntervalReport(r.month, r.through, r.available_on, r.volume, r.active_days)
            for r in reports[:24]]


def _interval(reports, **more):
    return decline.fit_interval_rate(_interval_reports(reports), periods=PERIODS, history_start=FIRST,
                                     cutoff=_month(24), b=0.5, options=OPTIONS, **more)


def _interval_history(reports, **more):
    return clock.prepare_interval_history(_interval_reports(reports), periods=PERIODS, start=FIRST,
                                          cutoff=_month(24), **more)


FITS = [_fit, _transformed, _duong, _interval]


@pytest.mark.parametrize("fit", FITS)
def test_a_bulk_load_fits_like_monthly_releases_with_as_of(fit):
    monthly, bulk = fit(_reports()), fit(_reports(released=LOADED), as_of=LOADED)
    assert bulk.model == monthly.model
    assert bulk.exclusions == monthly.exclusions


@pytest.mark.parametrize("fit", FITS)
def test_a_fit_without_enough_months_says_how_many_were_excluded_and_why(fit):
    reports = _reports(released=LOADED, days=lambda i: None if i < 5 else 28)
    with pytest.raises(WellkitError) as caught:
        fit(reports)
    assert caught.value.code == "insufficient_data"
    message = str(caught.value)
    assert "got 0. Excluded 24: 24 missing_report" in message
    assert f"24 of them have reports released after {_month(24)}" in message and "as_of" in message
    with pytest.raises(WellkitError) as caught:
        fit(_reports(days=lambda i: 28 if i < 2 else None))
    assert "got 2. Excluded 22: 22 " in str(caught.value) and "as_of" not in str(caught.value)


@pytest.mark.parametrize("function", [*FITS, _interval_history])
@pytest.mark.parametrize("wrong", [_month(23), "2024-06-30"])
def test_as_of_is_a_date_on_or_after_the_cutoff(function, wrong):
    with pytest.raises(WellkitError) as caught:
        function(_reports(), as_of=wrong)
    assert (caught.value.code, caught.value.field) == ("invalid_history", "as_of")


@pytest.mark.parametrize("function", [*FITS, _interval_history])
def test_as_of_equal_to_the_cutoff_changes_nothing(function):
    assert function(_reports(), as_of=_month(24)) == function(_reports())


def test_interval_history_uses_releases_through_as_of():
    bulk = _reports(released=LOADED)
    assert {row.exclusion for row in _interval_history(bulk)} == {"missing_report"}
    before = _interval_history(bulk, as_of=LOADED - timedelta(days=1))
    assert {row.exclusion for row in before} == {"missing_report"}
    rows = _interval_history(bulk, as_of=LOADED)
    assert [row.active_rate for row in rows] == [row.active_rate for row in _interval_history(_reports())]


def _compare(reports, **more):
    return decline.compare_monthly_rate_curves(
        reports, history_start=FIRST, test_start=_month(24), test_stop=_month(30),
        candidates=[decline.ArpsRateCandidate(label="half", options=OPTIONS, b=0.5)], **more)


def _compare_ratios(reports, **more):
    water = [clock.MonthlyReport(r.month, r.through, r.available_on, r.volume * 0.2, r.active_days)
             for r in reports]
    return ratio_fit.compare_monthly_ratio_fits(
        "WOR", reports, water, history_start=FIRST, test_start=_month(24), test_stop=_month(30),
        gas_basis=multiphase.GasStandard(14.696, 60),
        candidates=[ratio_fit.RatioCandidate(label="line", domain="time", method="linear")], **more)


@pytest.mark.parametrize("compare", [_compare, _compare_ratios])
def test_comparisons_take_one_release_date_for_the_fits_and_the_errors(compare):
    monthly, bulk = compare(_reports()), compare(_reports(released=LOADED), as_of=LOADED)
    assert monthly.outcomes[0].errors is not None
    assert bulk.outcomes[0].errors == monthly.outcomes[0].errors
    # Between the two default limits, as_of would silently drop test months: it is refused.
    with pytest.raises(WellkitError) as caught:
        compare(_reports(), as_of=_month(27))
    assert (caught.value.code, caught.value.field) == ("invalid_history", "as_of")
    assert "test_stop" in str(caught.value)


def test_as_of_works_in_a_json_call():
    reports = _reports(released=LOADED)
    reply = call("decline.fit_monthly_rate_window", {
        "reports": [serialize.to_dict(report) for report in reports], "history_start": "2020-01-01",
        "cutoff": "2022-01-01", "b": 0.5, "options": serialize.to_dict(OPTIONS), "as_of": "2024-06-30"})
    assert serialize.from_dict(reply["result"]) == _fit(reports, as_of=LOADED)


# Refusals name the row and the value.

def _bad(records, index, **values):
    records = list(records)
    records[index] = replace(records[index], **values)
    return records


VOLUMES = [decline.MonthlyVolume(_month(i), 3000 / (1 + 0.05 * i)) for i in range(12)]
POINTS = [decline.RatePoint(_month(i), 100 / (1 + 0.05 * i)) for i in range(12)]
FIXED = decline.RateTimeFixedB(b=0.5, reference_rate_bbl_day=100, rate_bounds_bbl_day=(1, 1000),
                               decline_bounds_per_day=(0, 0.05))


@pytest.mark.parametrize(("operation", "code", "parts"), [
    (lambda: clock.prepare_monthly_history(_bad(_reports(), 3, available_on="2020-05-01"),
                                           start=FIRST, cutoff=_month(24)),
     "invalid_history", ["reports[3]", "'2020-05-01'"]),
    (lambda: _interval_history(_bad(_reports(), 3, available_on=None)),
     "invalid_history", ["reports[3]", "None"]),
    (lambda: decline.fit_rate_time(_bad(POINTS, 3, rate_bbl_day="n/a"), FIXED, origin=FIRST),
     "invalid_number", ["points[3].rate_bbl_day", "'n/a'"]),
    (lambda: decline.fit_rate_time(_bad(POINTS, 3, at="2020-04-01"), FIXED, origin=FIRST),
     "invalid_observation", ["points[3]", "'2020-04-01'"]),
    (lambda: series.moving_reduce([1.0, 2.0, "n/a"], series.Sum(), windows=[(0, 3)], min_points=1,
                                  null_policy="omit"),
     "invalid_value", ["[2]", "'n/a'"]),
    (lambda: multiphase.forecast_oil([*VOLUMES[:3], POINTS[0]], gor=multiphase.ConstantRatio("GOR", 500),
                                     wor=multiphase.ConstantRatio("WOR", 1),
                                     gas_basis=multiphase.GasStandard(14.696, 60)),
     "invalid_primary", ["primary[3]", "RatePoint"]),
    (lambda: well.annulus_pressure(_level(3000), gas=GAS, depth_tvd_ft="5000", intake_tvd_ft=5000,
                                   oil_gradient_psi_per_ft=0.4, effective_oil_fraction=1),
     "invalid_depth", ["depth_tvd_ft", "'5000'"]),
])
def test_a_refusal_names_the_row_and_the_value(operation, code, parts):
    with pytest.raises(WellkitError) as caught:
        operation()
    assert caught.value.code == code
    for part in parts:
        assert part in str(caught.value)


def test_a_refusal_of_saved_data_names_its_path():
    saved = [serialize.to_dict(volume) for volume in VOLUMES]
    saved[3]["data"]["month"] = "2020-04-31"
    reply = call("decline.fit_monthly", {"history": saved, "spec": serialize.to_dict(decline.Exponential())})
    assert reply["error"]["code"] == "invalid_envelope"
    assert "2020-04-31" in reply["error"]["message"] and "history[3].month" in reply["error"]["message"]


# The recommended forecast goes straight into the phase and ratio functions.

RATIOS = dict(gor=multiphase.ConstantRatio("GOR", 500), wor=multiphase.ConstantRatio("WOR", 1),
              gas_basis=multiphase.GasStandard(14.696, 60))


def test_the_phase_forecast_takes_the_recommended_forecast():
    forecast = production.forecast_monthly_with_fallback(VOLUMES, as_of=date(2020, 12, 31), months=6)
    months = [decline.MonthlyVolume(row.month_end.replace(day=1), row.volume_bbl) for row in forecast.forecast]
    assert len(months) == 6
    expected = multiphase.forecast_oil(months, **RATIOS)
    assert multiphase.forecast_oil(forecast, **RATIOS) == expected
    reply = call("multiphase.forecast_oil", {
        "primary": serialize.to_dict(forecast), **{key: serialize.to_dict(value) for key, value in RATIOS.items()}})
    assert serialize.from_dict(reply["result"]) == expected


def test_the_ratio_projection_takes_the_recommended_forecast():
    forecast = production.forecast_monthly_with_fallback(VOLUMES, as_of=date(2020, 12, 31), months=6)
    months = [decline.MonthlyVolume(row.month_end.replace(day=1), row.volume_bbl) for row in forecast.forecast]
    water = [replace(volume, volume_bbl=volume.volume_bbl * (0.2 + 0.01 * i))
             for i, volume in enumerate(VOLUMES)]
    fit = ratio_fit.fit_monthly_ratio(ratio_fit.derive_monthly_ratios("WOR", VOLUMES, water, gas_basis=RATIOS["gas_basis"]),
                                      domain="time", method="linear")
    project = {"gas_basis": RATIOS["gas_basis"], "extrapolate": True}
    assert (ratio_fit.project_monthly_ratios(fit, forecast, **project)
            == ratio_fit.project_monthly_ratios(fit, months, **project))


# Depths.

GAS = well.AnnulusGas(0.7, 80, 150, 6000)


def _level(depth):
    return well.FluidLevel(date=date(2024, 1, 1), level_tvd_ft=depth, depth_datum="KB", casing_pressure_psi=100,
                           casing_pressure_basis="gauge", atmospheric_pressure_psia=14.7)


@pytest.mark.parametrize(("level", "codes"), [(5000, ()), (5001, ("level_below_intake",))])
def test_a_level_below_the_intake_is_marked(level, codes):
    result = well.annulus_pressure(_level(level), gas=GAS, depth_tvd_ft=4500, intake_tvd_ft=5000,
                                   oil_gradient_psi_per_ft=0.4, effective_oil_fraction=1)
    assert result.diagnostics == codes
    assert result.pressure_psia == pytest.approx(114.7 + result.gas_column_psi)


def test_count_against_the_days_of_the_period_finds_absent_days():
    """The check that docs/python-api/series.md gives."""
    january = series.Period(date(2024, 1, 1), date(2024, 2, 1))
    days = [(date(2024, 1, 1) + timedelta(days=i), 10.0) for i in range(31)]

    def incomplete(rows):
        reduced = series.reduce_periods(rows, series.Sum(), periods=[january], min_points=1,
                                        null_policy="propagate")
        return [r.value for r in reduced], [
            r.period.start for r in reduced if r.count < (r.period.stop - r.period.start).days]

    assert incomplete(days) == ([310.0], [])
    assert incomplete(days[:20]) == ([200.0], [january.start])
    assert incomplete([*days[:30], (days[30][0], None)]) == ([None], [january.start])


@pytest.mark.parametrize("name,argument,place", [
    ("patterns.assign_monthly", "months", "months[0]"),
    ("spatial.contours", "levels", "levels[0]"),
    ("sweep.fronts", "times", "times[0]"),
    ("reservoir.aquifer_response", "times_d", "times_d[0]"),
])
def test_a_refused_item_of_a_list_is_named_by_its_position(name, argument, place):
    request = dict(REQUESTS[name])
    values = list(request[argument])
    request[argument] = type(request[argument])(["x", *values[1:]])
    with pytest.raises(WellkitError, match=re.escape(place)):
        _export(name)(**request)


def test_the_exclusion_count_leaves_out_rows_outside_the_window():
    with pytest.raises(WellkitError) as refused:
        decline.fit_monthly_rate_window(
            _reports(days=lambda i: None if i == 11 else 28), history_start=FIRST, cutoff=_month(30),
            start=_month(10), stop=_month(12),
            options=decline.RateTimeOptions(rate_bounds_bbl_day=(1, 1000), decline_bounds_per_day=(0, .1),
                                            method="ordinary"), b=0.5)
    assert "Excluded 1: 1 missing_exposure" in str(refused.value)
    assert "outside_window" not in str(refused.value)


def test_a_wrong_row_is_named_by_position_and_type():
    with pytest.raises(WellkitError) as refused:
        multiphase.forecast_oil(**{**REQUESTS["multiphase.forecast_oil"], "primary": [(FIRST, 123456.0)]})
    assert "got tuple" in str(refused.value) and "123456" not in str(refused.value)


def test_an_array_in_a_field_for_one_number_reaches_the_record_as_it_was_given():
    """0.7.0 accepted a one-element array in some of these fields; turning it into a list would not."""
    name = "diagnostics.hall_plot"
    request = dict(REQUESTS[name])
    first, *rest = request["injection_history"]
    given = replace(first, elapsed_days=np.array([first.elapsed_days]))
    plain_answer = _export(name)(**request)
    assert _export(name)(**{**request, "injection_history": [given, *rest]}) == plain_answer
