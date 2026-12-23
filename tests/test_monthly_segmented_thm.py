"""Public API checks for modular monthly fitting and segmented THM."""

from calendar import monthrange
from dataclasses import replace
from datetime import date, datetime
from importlib.metadata import requires
from math import e, exp, inf, nextafter, ulp
import re
import subprocess
import sys

import pytest

from wellkit import WellkitError, call, decline as d, production as p
from wellkit import to_dict


EXPONENTIAL = p.MonthlyExponential(q0_bounds_bbl_day=(1, 150), decline_bounds_per_day=(0, 0.03))
RECIPE = p.THMRecipeP(seed=20261220, perturbation_stddev=1e-6)
AS_OF = date(2024, 6, 30)


def history(*rates):
    return [
        d.MonthlyVolume(date(2024, month, 1), rate * monthrange(2024, month)[1])
        for month, rate in enumerate(rates, 1)
    ]


def forecast(rows, model=EXPONENTIAL, **settings):
    return p.forecast_monthly_modular(rows, model, **{"as_of": AS_OF, "months": 2, **settings})


def test_modular_forecast_docstring_describes_solver_dependencies():
    doc = " ".join(p.forecast_monthly_modular.__doc__.split())
    assert "NumPy and SciPy" in doc
    assert "direct dependencies" in doc
    assert "imported only when a fit is solved" in doc


@pytest.mark.parametrize(("settings", "code", "message"), [
    ({"objective": p.MonthlyObjective(residual="unknown", log_offset_bbl_day=1)},
     "invalid_objective", "residual must be 'linear' or 'log'"),
    ({"objective": p.MonthlyObjective(residual="linear", log_offset_bbl_day=1)},
     "invalid_objective", "residual='linear' requires log_offset_bbl_day=None"),
    ({"window": p.MonthlyWindow(mode="unknown", start=date(2024, 1, 1))},
     "invalid_window", "mode must be 'full', 'manual', or 'first_peak'"),
    ({"window": p.MonthlyWindow(mode="first_peak", start=date(2024, 1, 1))},
     "invalid_window", "start and stop are only supported with mode='manual'"),
])
def test_modular_validation_identifies_the_incompatible_setting(settings, code, message):
    with pytest.raises(WellkitError, match=message) as error:
        forecast(history(20, 15, 10, 5), **settings)
    assert error.value.code == code


def test_wheel_requirements_and_deferred_import(tmp_path):
    dependencies = {re.match(r"^[\w-]+", item)[0]: item for item in requires("wellkit")}
    assert {"numpy", "scipy"} <= dependencies.keys()
    assert 'extra ==' not in dependencies["numpy"]
    assert 'extra ==' not in dependencies["scipy"]
    assert 'extra == "geodesy"' in dependencies["geographiclib"]
    assert dependencies.keys().isdisjoint({"petbox-dca", "decline-curve-analysis"})

    source = """
import sys
import wellkit
from wellkit import decline, production
assert not any(name.partition('.')[0] in {'numpy', 'scipy'} for name in sys.modules)
from datetime import date
rows = [decline.MonthlyVolume(date(2024, 1, 1), 310),
        decline.MonthlyVolume(date(2024, 2, 1), 261)]
result = production.forecast_monthly_modular(
    rows, production.MonthlyExponential(q0_bounds_bbl_day=(1, 30), decline_bounds_per_day=(0, .01)),
    as_of=date(2024, 2, 29), months=1,
)
assert {'numpy', 'scipy'} <= sys.modules.keys()
assert result.forecast[0].volume_bbl > 0
"""
    subprocess.run([sys.executable, "-I", "-c", source], cwd=tmp_path,
                   check=True, capture_output=True, text=True)


def test_missing_solver_error_and_standard_library_curve(tmp_path):
    source = """
import sys
sys.modules["numpy"] = None
sys.modules["scipy"] = None
from datetime import date
from wellkit import WellkitError, decline, production
assert decline.SegmentedTHM(q0_bbl_day=2, decline_per_day=.01, final_b=.5, telf_days=10).volume(0, 30) > 0
try:
    production.forecast_monthly_modular(
        [decline.MonthlyVolume(date(2024, 1, 1), 310), decline.MonthlyVolume(date(2024, 2, 1), 261)],
        production.MonthlyExponential(q0_bounds_bbl_day=(1, 30), decline_bounds_per_day=(0, .01)),
        as_of=date(2024, 2, 29), months=1, fallback="persistence",
    )
except WellkitError as exc:
    assert exc.code == "missing_dependency"
    assert "NumPy and SciPy" in str(exc)
else:
    raise AssertionError("Missing dependencies must be reported")
"""
    subprocess.run([sys.executable, "-I", "-c", source], cwd=tmp_path,
                   check=True, capture_output=True, text=True)


def test_recipe_tied_peak_no_future_and_no_mutation():
    rows = history(75, 105, 105, 89, 86, 78, 0, 73, 68, 63, 65, 59)
    options = {"as_of": date(2024, 12, 31), "months": 3}
    original = rows[:]
    expected = forecast(rows, RECIPE, **options)
    future = d.MonthlyVolume(date(2025, 1, 1), float("nan"), complete=False)
    actual = forecast(iter([future, *reversed(rows), future]), RECIPE, **options)
    assert actual == expected
    assert rows == original
    assert actual.origin_month == date(2024, 2, 1)
    assert actual.origin_offset_days == 14.5
    assert actual.excluded_months == (date(2024, 1, 1),)
    assert actual.zero_months == (date(2024, 7, 1),)
    assert actual.months_since_last_observation == 0
    assert [x.month_end for x in actual.forecast] == [date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 31)]

    # Recover perturbed data from the signed residual and rate at age zero.
    offset = actual.objective.log_offset_bbl_day
    qi = dict(actual.fit.parameters)["q0_bbl_day"]
    rate_used = (qi + offset) * exp(actual.fit.residuals[0]) - offset
    assert rate_used == pytest.approx(105.000023349265, abs=2e-12, rel=0)
    unperturbed = forecast(rows, replace(RECIPE, perturbation_stddev=0), **options)
    qi = dict(unperturbed.fit.parameters)["q0_bbl_day"]
    assert (qi + offset) * exp(unperturbed.fit.residuals[0]) - offset == pytest.approx(105, abs=2e-12, rel=0)


def test_manual_window_and_first_peak_gap_before_window():
    rows = history(10, 10, 100, 93, 80, 75)
    manual = p.MonthlyWindow(mode="manual", start=date(2024, 3, 1), stop=date(2024, 6, 1))
    result = forecast(rows, window=manual)
    assert result.used_months == tuple(row.month for row in rows[2:5])
    assert result.midpoint_days == (0, 30.5, 61)
    assert result.months_since_last_observation == 1
    peak = forecast([rows[0], *rows[2:]], window=p.MonthlyWindow(mode="first_peak"))
    assert peak.used_months == tuple(row.month for row in rows[2:])
    assert peak.excluded_months == (date(2024, 1, 1),)


@pytest.mark.parametrize(("rows", "window", "code"), [
    ([*history(20, 10), *history(20, 10)[1:]], None, "duplicate_month"),
    ([history(20, 10)[0], history(15, 15, 10)[2]], None, "missing_month"),
    ([replace(history(20)[0], complete=False)], None, "partial_month"),
    (history(20, -1), None, "invalid_volume"),
    (history(20, 10), p.MonthlyWindow(mode="manual", start=date(2024, 1, 1), stop=date(2024, 4, 1)),
     "missing_month"),
    (history(20, 10), p.MonthlyWindow(mode="manual", start=date(2024, 1, 1), stop=date(2024, 8, 1)),
     "invalid_window"),
    (history(20, 10), p.MonthlyWindow(mode="full", start=date(2024, 1, 1)), "invalid_window"),
])
def test_invalid_history_never_uses_fallback(rows, window, code):
    with pytest.raises(WellkitError) as error:
        forecast(rows, window=window, fallback="persistence")
    assert error.value.code == code


def manual(first, stop):
    return p.MonthlyWindow(mode="manual", start=date(2024, first, 1), stop=date(2024, stop, 1))


@pytest.mark.parametrize(("reported", "window", "message"), [
    ((1, 2, 4, 5), None,
     "1 month is missing from the fitted period, 2024-01-01 through 2024-05-01. The first is 2024-03-01"),
    ((1, 3, 6), None,
     "3 months are missing from the fitted period, 2024-01-01 through 2024-06-01. The first is 2024-02-01"),
    ((2, 5), p.MonthlyWindow(mode="first_peak"),
     "2 months are missing from the fitted period, 2024-02-01 through 2024-05-01. The first is 2024-03-01"),
    ((1, 2, 3), manual(1, 6),
     "2 months are missing from the fitted period, 2024-01-01 through 2024-05-01. The first is 2024-04-01"),
    ((3, 5), manual(1, 7),
     "4 months are missing from the fitted period, 2024-01-01 through 2024-06-01. The first is 2024-01-01"),
])
def test_missing_month_message_counts_every_missing_month(reported, window, message):
    rows = [d.MonthlyVolume(date(2024, month, 1), 1000 - month) for month in reported]
    with pytest.raises(WellkitError) as error:
        forecast(rows, window=window)
    assert error.value.code == "missing_month"
    assert str(error.value) == message


@pytest.mark.parametrize(("settings", "code"), [
    ({"zeros": "reject"}, "measured_zero"),
    ({"objective": p.MonthlyObjective(residual="log", log_offset_bbl_day=0)}, "measured_zero"),
    ({"objective": p.MonthlyObjective(residual="log")}, "invalid_objective"),
    ({"objective": p.MonthlyObjective(loss="soft_l1", scale=0)}, "invalid_objective"),
    ({"objective": p.MonthlyObjective(scale=1)}, "invalid_objective"),
    ({"objective": p.MonthlyObjective(log_offset_bbl_day=1)}, "invalid_objective"),
    ({"model": replace(EXPONENTIAL, decline_bounds_per_day=(0, inf))}, "invalid_bounds"),
    ({"model": replace(EXPONENTIAL, q0_bounds_bbl_day=(20, 20))}, "invalid_bounds"),
    ({"model": replace(RECIPE, seed=True)}, "invalid_recipe"),
    ({"model": RECIPE, "zeros": "retain"}, "invalid_recipe"),
    ({"model": RECIPE, "window": p.MonthlyWindow()}, "invalid_recipe"),
    ({"max_nfev": 0}, "invalid_fit_limit"),
    ({"as_of": datetime(2024, 6, 30)}, "invalid_month"),
    ({"as_of": date(2024, 6, 29)}, "invalid_month"),
    ({"months": True}, "invalid_horizon"),
    ({"fallback": "other"}, "invalid_fallback"),
])
def test_invalid_controls_and_zero_handling(settings, code):
    with pytest.raises(WellkitError) as error:
        forecast(history(20, 0, 10, 5), **settings)
    assert error.value.code == code


def test_fit_failure_and_whole_horizon_fallback():
    rows = history(100, 81, 68, 54, 43, 31)
    with pytest.raises(WellkitError, match="status 0") as error:
        forecast(rows, RECIPE, max_nfev=1)
    assert error.value.code == "fit_failed"
    fit = forecast(rows, RECIPE, max_nfev=1, fallback="persistence", as_of=date(2025, 1, 31), months=3)
    assert fit.status == "persistence"
    assert fit.fit is None
    assert fit.last_observed == rows[-1]
    assert fit.months_since_last_observation == 7
    assert fit.failure_code == "fit_failed" and "status 0" in fit.failure_message
    assert [row.volume_bbl for row in fit.forecast] == [28 * 31, 31 * 31, 30 * 31]
    assert fit.forecast[-1].cumulative_bbl == 89 * 31


@pytest.mark.parametrize("rates", [(0, 0), (50, 40, 30, 70)])
def test_recipe_insufficient_support(rates):
    rows = history(*rates)
    with pytest.raises(WellkitError) as error:
        forecast(rows, RECIPE)
    assert error.value.code == "insufficient_data"
    result = forecast(rows, RECIPE, fallback="persistence")
    assert result.status == "persistence"
    assert result.failure_code == "insufficient_data"
    assert [row.volume_bbl for row in result.forecast] == [31 * rates[-1]] * 2


def test_independent_thm_controls_and_forecast_projection():
    model = p.MonthlyTHM(q0_bounds_bbl_day=(20, 130), annual_secant_bounds=(.01, .8),
                         final_b_bounds=(0, 2), telf_bounds_days=(10, 80))
    result = forecast(history(100, 92, 85, 77, 68, 65), model,
                      objective=p.MonthlyObjective(loss="soft_l1", scale=3))
    params = dict(result.fit.parameters)
    q0, annual = params["q0_bbl_day"], params["annual_secant"]
    curve = d.SegmentedTHM(q0_bbl_day=q0, decline_per_day=((1 - annual) ** -2 - 1) / 730.5,
                           final_b=params["final_b"], telf_days=params["telf_days"])
    age = (date(2024, 7, 1) - result.origin_month).days - result.origin_offset_days
    assert result.forecast[0].volume_bbl == pytest.approx(curve.volume(age, age + 31), rel=2e-12)
    assert result.forecast[0].rate_bbl_day == pytest.approx(curve.rate(age + 31), rel=2e-12)
    for field, limits in (("annual_secant_bounds", (.1, 1)), ("final_b_bounds", (0, 2.1)),
                          ("telf_bounds_days", (0, 10))):
        with pytest.raises(WellkitError) as error:
            forecast(history(100, 92, 85, 77, 68, 65), replace(model, **{field: limits}))
        assert error.value.code == "invalid_bounds"


def test_curve_rejections_and_json_scope():
    params = dict(q0_bbl_day=100, decline_per_day=.002, final_b=1, telf_days=18.25)
    curve = d.SegmentedTHM(**params)
    for name, value in [("q0_bbl_day", False), ("decline_per_day", 0), ("final_b", -ulp(1)),
                        ("final_b", nextafter(2, inf)), ("telf_days", 0), ("telf_days", inf)]:
        with pytest.raises(WellkitError):
            d.SegmentedTHM(**{**params, name: value})
    for day in (True, float("nan"), -1, inf):
        with pytest.raises(WellkitError, match="elapsed days"):
            curve.rate(day)
    for start, stop in [(2, 2), (2, 1)]:
        with pytest.raises(WellkitError) as error:
            curve.volume(start, stop)
        assert error.value.code == "invalid_interval"

    for b in (nextafter(1, 0), nextafter(1, inf)):
        near = d.SegmentedTHM(**{**params, "final_b": b})
        assert near.volume(100, 130) == pytest.approx(curve.volume(100, 130), rel=2e-14)
    assert curve.knots_days == (0, (e - 1) * 18.25, (e + 1) * 18.25)

    with pytest.raises(WellkitError) as error:
        d.effective_to_nominal(.5, interval=365.25, b=2, convention="secant", effective_unit="fraction")
    assert error.value.code == "invalid_b"
    with pytest.raises(WellkitError) as error:
        to_dict(curve)
    assert error.value.code == "unsupported_serialization"
    assert call("production.forecast_monthly_modular", {})["error"]["code"] == "unknown_operation"
