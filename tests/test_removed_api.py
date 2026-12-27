"""What was removed before 1.0 cannot be used, and every refusal names the replacement."""

import copy
import json
import pickle
import warnings
from datetime import date, timedelta
from importlib import import_module
from pathlib import Path
from typing import get_args

import pytest

import wellkit
from wellkit import _removed, WellkitError, call, decline, from_dict, loads, production, to_dict
from wellkit.production_clock import IntervalReport, MonthlyReport
from wellkit.serialize import _RECORDS, _record_fields
from wellkit.series import Period

from .saved_files import envelope

START = date(2024, 1, 1)
MONTHS = [date(2024 + i // 12, i % 12 + 1, 1) for i in range(15)]
CURVE = decline.Arps(START, 900, 0.004, 0.5)
VOLUMES = [CURVE.volume(a, b) * (1 + 0.01 * (-1)**i) for i, (a, b) in enumerate(zip(MONTHS, MONTHS[1:]))]
MONTHLY = [MonthlyReport(a, b, b, volume, (b - a).days) for a, b, volume in zip(MONTHS, MONTHS[1:], VOLUMES)]
INTERVALS = [IntervalReport(r.month, r.through, r.available_on, r.volume, r.active_days) for r in MONTHLY]
PERIODS = [Period(a, b) for a, b in zip(MONTHS, MONTHS[1:])]
RATES = [decline.RatePoint(START + timedelta(days=day), CURVE.rate(START + timedelta(days=day)))
         for day in range(0, 400, 40)]
TOTALS = [decline.CumulativeTimePoint(point.at, CURVE.volume(START, point.at) if i else 0)
          for i, point in enumerate(RATES)]
HISTORY = [decline.MonthlyVolume(month, volume) for month, volume in zip(MONTHS, VOLUMES)]
BOUNDS = dict(rate_bounds_bbl_day=(1, 5000), decline_bounds_per_day=(0, 0.1))
ORDINARY = decline.RateTimeOptions(**BOUNDS)
SOFT = decline.RateTimeOptions(**BOUNDS, method="soft_l1", loss_scale_bbl_day=20)
RANSAC = decline.RateTimeOptions(**BOUNDS, method="ransac")
TRANSFORMED = decline.TransformedRateOptions(**BOUNDS, method="ordinary")
WINDOW = dict(history_start=START, cutoff=MONTHS[-1])

FALLBACK = "production.forecast_monthly_with_fallback"
NAMES = {
    "production.forecast_monthly_modular": FALLBACK,
    "production.forecast_monthly_assumed_decline": FALLBACK,
    "production.AssumedDeclineForecast": FALLBACK,
    "production.ModularMonthlyForecast": FALLBACK,
    "production.MonthlyExponential": FALLBACK,
    "production.MonthlyFitDiagnostics": FALLBACK,
    "production.MonthlyObjective": FALLBACK,
    "production.MonthlyTHM": FALLBACK,
    "production.MonthlyWindow": FALLBACK,
    "production.THMRecipeP": FALLBACK,
    "production.AverageParts": "method='lease_scaled'",
    "decline.SmoothTHM": "decline.SegmentedTHM",
    "decline.RansacControls": "method='soft_l1' with a declared b",
}


def monthly(**options):
    return decline.fit_monthly_rate_window(MONTHLY, **WINDOW, **options)


def interval(**options):
    return decline.fit_interval_rate(INTERVALS, periods=PERIODS, **WINDOW, **options)


def compare(given=None, **candidate):
    return decline.compare_monthly_rate_curves(
        MONTHLY, history_start=START, test_start=MONTHS[11], test_stop=MONTHS[14],
        candidates=[decline.ArpsRateCandidate(label="one", **candidate)], **(given or {}))


def sensitivity(options):
    return decline.eur_sensitivity(RATES, start=START, stop=MONTHS[-1], b_scenarios=(0.4, 0.6), as_of=MONTHS[-1],
                                   historical_bbl=1e5, minimum_rate_bbl_day=5, options=options)


def cumulative(b):
    return decline.fit_cumulative_time(TOTALS, origin=START, cumulative_origin_bbl=0, basis="surface", b=b,
                                       decline_bounds_per_day=(0, 0.1))


def fallback(**options):
    return production.forecast_monthly_with_fallback(HISTORY, as_of=date(2025, 2, 28), months=2, **options)


@pytest.mark.parametrize("name, replacement", NAMES.items())
def test_a_removed_name_cannot_be_imported_called_or_loaded(name, replacement):
    module, _, export = name.partition(".")
    namespace = getattr(wellkit, module)
    assert export not in namespace.__all__ and export not in dir(namespace)
    with pytest.raises(ImportError, match="was removed") as error:
        getattr(namespace, export)
    assert replacement in str(error.value)

    refusal = call(name, {})["error"]
    assert (refusal["code"], refusal["field"]) == ("removed_api", "operation_id")
    assert replacement in refusal["message"]
    with pytest.raises(WellkitError) as loaded:
        loads(json.dumps(envelope(name, {})))
    assert loaded.value.code == "removed_api" and replacement in str(loaded.value)


@pytest.mark.parametrize("full", [*_removed.NAMES, *_removed.MOVED])
def test_a_from_import_of_a_removed_or_moved_name_says_where_to_go(full):
    module, name = full.split(".")
    with pytest.raises(ImportError) as error:
        exec(f"from wellkit.{module} import {name}", {})
    expected = (f"was removed. Use {_removed.NAMES[full]}" if full in _removed.NAMES
                else f"moved to wellkit_preview.{module}")
    assert expected in str(error.value)


@pytest.mark.parametrize("module", [decline, production])
def test_an_unknown_name_is_an_ordinary_missing_attribute(module):
    assert not hasattr(module, "SmoothTHMs")
    with pytest.raises(AttributeError, match="has no attribute 'SmoothTHMs'"):
        module.SmoothTHMs


@pytest.mark.parametrize("member, replacement", [
    ("detail", "curve_parameters"), ("fitted", "Use source"), ("notice", "source and diagnostics"),
    ("starting_rate_range", "Use method")])
def test_a_removed_member_of_the_forecast_names_its_replacement(member, replacement):
    history = [decline.MonthlyVolume(START, 100)]
    result = production.forecast_monthly_with_fallback(history, as_of=date(2024, 1, 31), months=1)
    with pytest.raises(AttributeError, match=f"{member} of production.MonthlyFallbackForecast was removed") as error:
        getattr(result, member)
    assert replacement in str(error.value)
    assert not hasattr(result, "details")
    assert pickle.loads(pickle.dumps(result)) == copy.copy(result) == result


@pytest.mark.parametrize("field, replacement, run", [
    ("ransac", "'soft_l1' with a declared b", lambda: decline.RateTimeOptions(**BOUNDS, ransac=1)),
    ("options.method", "'soft_l1' with a declared b", lambda: decline.fit_rate_time(RATES, RANSAC, origin=START, b=0.5)),
    ("options.method", "'soft_l1' with a declared b", lambda: sensitivity(RANSAC)),
    ("options.method", "'soft_l1' with a declared b", lambda: monthly(options=RANSAC, b=0.5)),
    ("options.method", "'soft_l1' with a declared b", lambda: interval(options=RANSAC, b=0.5)),
    ("options.method", "'soft_l1' with a declared b", lambda: compare(options=RANSAC, b=0.5)),
    ("options.method", "a declared b, or method='ordinary'",
     lambda: decline.fit_rate_time(RATES, SOFT, origin=START, b_bounds=(0, 1))),
    ("options.method", "a declared b, or method='ordinary'", lambda: monthly(options=SOFT, b_bounds=(0, 1))),
    ("options.method", "a declared b, or method='ordinary'", lambda: interval(options=SOFT, b_bounds=(0, 1))),
    ("options.method", "a declared b, or method='ordinary'", lambda: compare(options=SOFT, b_bounds=(0, 1))),
    ("b_grid", "b_bounds with", lambda: monthly(options=TRANSFORMED, b_grid=(0, 0.5, 1))),
    ("b_grid", "b_bounds with", lambda: compare(options=TRANSFORMED, b_grid=(0, 0.5, 1))),
    ("b", "a declared b, or fit b on rates", lambda: cumulative(None)),
    ("start_rule", "Use start,", lambda: monthly(options=ORDINARY, b=0.5, start_rule="latest_peak")),
    ("start_rule", "Use start,", lambda: compare({"start_rule": "latest_peak"}, options=ORDINARY, b=0.5)),
    *(("method", "method='lease_scaled'", lambda method=method: fallback(method=method))
      for method in ("average", "auto", "fixed")),
    ("starting_rate_range", "method='lease_scaled'", lambda: fallback(starting_rate_range="auto")),
])
def test_a_removed_option_is_refused_with_its_replacement(field, replacement, run):
    with pytest.raises(WellkitError, match="was removed. Use ") as error:
        run()
    assert (error.value.code, error.value.field) == ("removed_api", field)
    assert replacement in str(error.value)


@pytest.mark.parametrize("member", ["detail", "fitted", "starting_rate_range", "notice", "kept_fixed_fit_reason"])
def test_the_forecast_has_no_removed_member(member):
    assert not hasattr(fallback(), member)


@pytest.mark.parametrize("run", [
    lambda: decline.fit_rate_time(RATES, SOFT, origin=START, b=0.5),
    lambda: decline.fit_rate_time(RATES, ORDINARY, origin=START, b_bounds=(0, 1)),
    lambda: sensitivity(SOFT), lambda: cumulative(0.5), lambda: monthly(options=SOFT, b=0.5),
    lambda: monthly(options=ORDINARY, b_bounds=(0, 1), start=MONTHS[2]),
    lambda: interval(options=ORDINARY, b_bounds=(0, 1)), lambda: compare(options=SOFT, b=0.5),
    lambda: monthly(options=TRANSFORMED, b=0.5), lambda: fallback(), lambda: fallback(method="lease_scaled"),
])
def test_the_replacements_are_stable_and_silent(run):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run()


def saved(run, **changes):
    value = to_dict(run())
    return json.dumps(value | {"data": value["data"] | changes})


_SOFT = to_dict(SOFT)


@pytest.mark.parametrize("text, replacement", [
    (saved(fallback, method="average", source="average"), "method='lease_scaled'"),
    (saved(fallback, method="fixed"), "method='lease_scaled'"),
])
def test_a_file_written_with_a_removed_option_is_refused_with_its_replacement(text, replacement):
    with pytest.raises(WellkitError, match="was removed. Use ") as error:
        loads(text)
    assert error.value.code == "removed_api" and replacement in str(error.value)


# Every saved record that holds rate options, with a sample.
HOLDERS = {
    "decline.ArpsRateCandidate": lambda: decline.ArpsRateCandidate(label="one", options=ORDINARY, b=0.5),
    "decline.IntervalRateFit": lambda: interval(options=ORDINARY, b=0.5),
    "decline.MonthlyRateFit": lambda: monthly(options=ORDINARY, b=0.5),
    "decline.RateTimeResidualFit": lambda: decline.fit_rate_time(RATES, ORDINARY, origin=START, b=0.5),
    "decline.WindowedRateTimeFit": lambda: sensitivity(ORDINARY).scenarios[0].fit,
}


def _mentions(annotation, record):
    return annotation is record or any(_mentions(item, record) for item in get_args(annotation))


def test_no_record_with_rate_options_holds_a_robust_fit_of_b():
    assert HOLDERS.keys() == {name for name, record in _RECORDS.items() if any(
        _mentions(hint, decline.RateTimeOptions) for hint in _record_fields(record).values())}
    for name, sample in HOLDERS.items():
        text = saved(sample, options=_SOFT, b_bounds=[0, 1])
        assert json.loads(text)["type"] == name
        nested = to_dict(sensitivity(ORDINARY))
        nested["data"]["scenarios"][0]["data"]["fit"] = json.loads(text)
        for file in (text, json.dumps(nested)):
            with pytest.raises(WellkitError, match="Use a declared b, or method='ordinary' with b_bounds") as error:
                loads(file)
            assert (error.value.code, error.value.field) == ("removed_api", "options.method"), name


EVIDENCE = to_dict(decline.FreeBEvidence(10, 0.01, 0.5, (0.25, 0.75), 0.95, 2))


@pytest.mark.parametrize("sample, field, empty, used, replacement", [
    (HOLDERS["decline.MonthlyRateFit"], "proposed_start", None, "2024-01-01", "start, the first month"),
    (HOLDERS["decline.MonthlyRateFit"], "b_grid", None, [0, 0.5], "b_bounds with"),
    (lambda: cumulative(0.5), "free_b", None, EVIDENCE, "a declared b, or fit b on rates"),
    (lambda: monthly(options=TRANSFORMED, b=0.5).trials[0], "tied", False, True, "b_bounds with"),
    *((HOLDERS[name], field, empty, used, "method='soft_l1' with a declared b")
      for name in ("decline.WindowedRateTimeFit", "decline.RateTimeResidualFit")
      for field, empty, used in (("consensus_indices", None, [0, 1]), ("trials_attempted", 0, 16),
                                 ("hypotheses_solved", 0, 16), ("trials_attempted", 0, False))),
])
def test_a_removed_field_loads_only_with_its_empty_value(sample, field, empty, used, replacement):
    result = sample()
    assert not hasattr(result, field) and field not in to_dict(result)["data"]
    for value in (empty, envelope(type(empty).__name__, empty)):
        assert loads(saved(sample, **{field: value})) == result
    with pytest.raises(WellkitError, match=f"{field} of .* was removed. Use ") as error:
        loads(saved(sample, **{field: used}))
    assert (error.value.code, error.value.field) == ("removed_api", field)
    assert replacement in str(error.value)


def test_the_refusals_are_not_names_of_the_public_modules():
    names = [f"{path.stem}.{name}" for path in Path(wellkit.__file__).parent.glob("[!_]*.py") if path.stem not in _removed.MODULES
             for name, value in vars(import_module(f"wellkit.{path.stem}")).items()
             if not name.startswith("_") and getattr(value, "__module__", None) == "wellkit._removed"]
    assert names == []


def test_field_speed_change_says_that_it_has_no_replacement():
    said = "field.speed_change was removed and has no replacement"
    with pytest.raises(ImportError, match=said):
        from wellkit.field import speed_change  # noqa: F401
    reply = call("field.speed_change", {})
    assert reply["error"]["code"] == "removed_api" and said in reply["error"]["message"]


def test_the_interval_fit_refuses_transformed_rates_by_name():
    options = decline.TransformedRateOptions(**BOUNDS, method="soft_l1", transform_scale=0.1, loss_scale_bbl_day=5)
    reply = call("decline.fit_interval_rate", {
        "reports": [to_dict(row) for row in INTERVALS], "periods": [to_dict(row) for row in PERIODS],
        "history_start": START.isoformat(), "cutoff": MONTHS[-1].isoformat(), "b": 0.5, "options": to_dict(options)})
    assert reply["error"]["code"] == "invalid_options"


@pytest.mark.parametrize("full", _removed.MOVED)
def test_a_moved_name_says_where_it_went(full):
    module, name = full.split(".")
    reply = call(full, {})
    assert reply["error"]["code"] == "removed_api"
    assert f"wellkit_preview.{full}" in reply["error"]["message"]
    with pytest.raises(WellkitError) as error:
        from_dict(envelope(full, {}))
    assert error.value.code == "removed_api" and f"wellkit_preview.{full}" in str(error.value)
