"""Acceptance checks of blended_decline, the recommended monthly forecast."""

import hashlib
import json
import pickle
import platform
from calendar import monthrange
from datetime import date
from math import exp, expm1, log, log1p, sqrt
from pathlib import Path

import numpy as np
import pytest
import scipy

from wellkit import WellkitError, __version__, call, decline, dumps, from_dict, loads, multiphase, production, ratio_fit, to_dict

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "specs/cases/monthly-blended-decline.json").read_text())
CASES = FIXTURE["cases"]
# The volumes are equal to the bit where they were written. Elsewhere the solver can stop at another point of
# the same minimum: it stops when a step lowers the loss very little. History 193-1 with NumPy 2.4.6 and SciPy
# 1.17.1 ends with 2.1e-7 more relative loss and volumes 2.3e-4 away, and a tight solve from either point
# reaches one minimum. Near a minimum the loss grows with the square of the distance, so volumes move with the
# square root of the excess loss. The largest factor measured over the fixture is 2.2. LOSS_MARGIN is five times
# the largest excess measured, and the volume limit with a curve follows from it.
SAME_MACHINE = FIXTURE["written_on"] == {
    "platform": platform.platform(), "numpy": np.__version__, "scipy": scipy.__version__}
LOSS_MARGIN = 1e-6
TOLERANCE = {"with_curve": 2.2 * sqrt(LOSS_MARGIN), "without_curve": 2e-12}
OPERATION = "production.forecast_monthly_with_fallback"
END = date(2025, 12, 31)
NEW_CODES = ("recent_level_used", "short_history", "recent_start_assumed")


def month(index):
    return date(index // 12, index % 12 + 1, 1)


def index(day):
    return day.year * 12 + day.month - 1


def of_case(case):
    first = index(date.fromisoformat(case["first_month"]))
    return [decline.MonthlyVolume(month(first + k), volume)
            for k, volume in enumerate(case["volumes_bbl"]) if volume is not None]


def forecast(history, months=24, as_of=END, **options):
    return production.forecast_monthly_with_fallback(history, as_of=as_of, months=months, **options)


def volumes(result):
    return [row.volume_bbl for row in result.forecast]


def assert_volumes(result, expected_hex, curve):
    expected = [float.fromhex(value) for value in expected_hex]
    if SAME_MACHINE:
        assert volumes(result) == expected
    else:
        assert volumes(result) == pytest.approx(
            expected, rel=TOLERANCE["with_curve" if curve else "without_curve"], abs=0)


def curve_loss(parameters, history):
    """The soft L1 loss of a curve on the calendar-day rates from the first peak, by its own equations."""
    parameters = dict(parameters)
    days = [monthrange(row.month.year, row.month.month)[1] for row in history]
    rates = [row.volume_bbl / length for row, length in zip(history, days)]
    peak = max(range(len(rates)), key=rates.__getitem__)
    curve = decline.SegmentedTHM(
        q0_bbl_day=parameters["q0_bbl_day"], final_b=parameters["final_b"], telf_days=parameters["telf_days"],
        decline_per_day=expm1(-2 * log1p(-parameters["annual_secant"])) / 730.5)
    total = 0.0
    for row, length, rate in zip(history[peak:], days[peak:], rates[peak:]):
        age = (row.month - history[peak].month).days + length / 2 - days[peak] / 2
        residual = log(rate + 1e-6) - log(curve.rate(age) + 1e-6)
        total += 0.35**2 * (sqrt(1 + (residual / 0.35) ** 2) - 1)
    return total


def assert_no_worse_loss(result, reference, history):
    """The curve fits the history as well as that of the file. Another minimum or recipe does not pass."""
    if reference is None:
        assert result.curve_parameters == ()
    else:
        limit = curve_loss(reference, history) * (1 + LOSS_MARGIN) + 1e-12
        assert curve_loss(result.curve_parameters, history) <= limit


def test_the_fixture_covers_what_it_says():
    assert len(CASES) >= 200
    assert {(case["row"], case["curve"]) for case in CASES} == {(row, curve) for row in (0, 1, 2)
                                                                for curve in (False, True)}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_the_volumes_of_the_sealed_test(case):
    history, as_of = of_case(case), date.fromisoformat(case["as_of"])
    for months in (6, 12, 24):
        result = forecast(history, months, as_of)
        assert_volumes(result, case["blend_bbl_hex"][:months], case["curve"])
        start = (as_of.year * 12 + as_of.month) - 59
        window = [row for row in history if row.month.year * 12 + row.month.month >= start]
        assert_no_worse_loss(result, case["blend_curve_parameters"], window)
        assert result.method == "blended_decline"
        assert (result.source == "blend") == case["curve"]
        assert result.source in ("blend", "assumed_decline", "declining_rate")


def stamped_as_saved(data):
    """The expectations were recorded by 0.7.0. Only the version that each nested record names may differ."""
    return json.dumps(data, sort_keys=True).replace(f'"wellkit": "{__version__}"', '"wellkit": "0.7.0"')


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_lease_scaled_is_what_it_was(case):
    history, as_of, former = of_case(case), date.fromisoformat(case["as_of"]), case["lease_scaled"]
    for months in (6, 12, 24):
        result = forecast(history, months, as_of, method="lease_scaled")
        if SAME_MACHINE:
            data = stamped_as_saved(json.loads(dumps(result))["data"]).encode()
            assert hashlib.sha256(data).hexdigest() == former["sha256_of_json_data"][str(months)]
    assert (result.source, list(result.diagnostics)) == (former["source"], former["diagnostics"])
    assert_volumes(result, former["bbl_hex"], former["source"] == "fit")
    assert_no_worse_loss(result, former["curve_parameters"], history)


def flat(first=date(2021, 1, 1), last=100, extra=()):
    """100 bbl/d to October 2025 without March 2024, so there is no curve. ``last`` is the October rate."""
    rates = {month(k): 100 for k in range(index(first), index(date(2025, 10, 1)) + 1)
             if month(k) != date(2024, 3, 1)}
    rates[date(2025, 10, 1)] = last
    return volumes_of(rates | dict(extra))


def volumes_of(rates):
    return [decline.MonthlyVolume(day, rate * monthrange(day.year, day.month)[1]) for day, rate in rates.items()]


ROW_2 = (3077.0021383481394, 2592.675687839277)
ROW_1 = (3021.028376321817, 1668.7694940092674)
ROW_0 = (2985.6151940370623, 1257.4566309121687)
TEN = (298.56151940370626, 125.74566309121687)
HAND = {
    "none": (flat(), ROW_2, ()),
    "last-rate-0": (flat(last=0), ROW_2, ("last_report_zero", "last_month_low", "recent_level_used")),
    "last-rate-40": (flat(last=40), ROW_2, ("last_month_low", "recent_level_used")),
    "last-rate-50": (flat(last=50), (1538.5010691740697, 1296.3378439196385), ("last_month_low",)),
    "48-reports": (flat(date(2021, 10, 1)), ROW_2, ()),
    "47-reports": (flat(date(2021, 11, 1)), ROW_1, ("recent_start_assumed",)),
    "36-reports": (flat(date(2022, 10, 1)), ROW_1, ("recent_start_assumed",)),
    "35-reports": (flat(date(2022, 11, 1)), ROW_0, ("recent_start_assumed",)),
    "two-reports": (volumes_of({date(2025, 9, 1): 20, date(2025, 10, 1): 10}), TEN,
                    ("last_month_low", "short_history", "recent_start_assumed")),
    "one-report": (volumes_of({date(2025, 10, 1): 10}), TEN, ("short_history", "recent_start_assumed")),
    "all-zero": (volumes_of({date(2025, m, 1): 0 for m in range(1, 11)}), (0, 0),
                 ("last_report_zero", "short_history", "recent_start_assumed")),
    "older-month": (flat(extra={date(2020, 12, 1): 1000}), ROW_2, ()),
}


@pytest.mark.parametrize("name", HAND)
def test_hand_worked_cases(name):
    history, ends, codes = HAND[name]
    result = forecast(history)
    assert (volumes(result)[0], volumes(result)[-1]) == pytest.approx(ends, rel=1e-12, abs=0)
    assert result.diagnostics == codes
    assert result.curve_parameters == result.parameters_at_bound == ()
    assert result.fit_failure_code is not None


def test_the_first_hand_case_by_its_equation():
    """100 bbl/d for the 31 days of January 2026, one month into the yearly change of row 2."""
    assert volumes(forecast(flat()))[0] == pytest.approx(100 * 31 * exp(-0.08935584246798628 / 12), rel=1e-12)


def test_only_a_month_older_than_the_window():
    history = volumes_of({date(2020, 12, 1): 1000})
    with pytest.raises(WellkitError, match="2020-12-01") as caught:
        forecast(history)
    assert (caught.value.code, caught.value.field) == ("insufficient_data", "history")
    assert forecast(history, method="lease_scaled").source == "last_rate"


def test_the_window_stops_at_year_one():
    history = [decline.MonthlyVolume(date(1, m, 1), 300) for m in range(1, 4)]
    result = forecast(history, 2, date(1, 3, 31))
    assert len(result.forecast) == 2 and "recent_start_assumed" not in result.diagnostics


# A history with a curve and one without.
FITTED = next(case for case in CASES if case["curve"] and case["row"] == 2)
UNFITTED = next(case for case in CASES if not case["curve"])


@pytest.mark.parametrize("case", [FITTED, UNFITTED], ids=["fit", "no-curve"])
def test_the_horizon(case):
    history, as_of = of_case(case), date.fromisoformat(case["as_of"])
    first = volumes(forecast(history, 24, as_of))
    for months in (25, 60, 120):
        result = forecast(history, months, as_of)
        assert len(result.forecast) == months and volumes(result)[:24] == first
        assert "beyond_tested_horizon" in result.diagnostics
    assert "beyond_tested_horizon" not in forecast(history, 24, as_of).diagnostics
    assert "beyond_tested_horizon" not in forecast(history, 6, as_of, method="lease_scaled").diagnostics
    assert "beyond_tested_horizon" in forecast(history, 7, as_of, method="lease_scaled").diagnostics
    assert forecast(history, 0, as_of).forecast == ()


def error_of(history, **options):
    with pytest.raises(WellkitError) as caught:
        forecast(history, **options)
    return caught.value.to_dict()


@pytest.mark.parametrize("bad", [
    decline.MonthlyVolume(date(2025, 5, 1), 10),
    decline.MonthlyVolume(date(2019, 5, 15), 10),
    decline.MonthlyVolume(date(2025, 11, 15), 10),
    decline.MonthlyVolume(date(2019, 5, 1), -1),
    decline.MonthlyVolume(date(2025, 11, 1), -1),
    decline.MonthlyVolume(date(2019, 5, 1), float("nan")),
    "a row",
], ids=["duplicate", "old-partial", "partial", "old-negative", "negative", "old-nan", "no-record"])
def test_refuses_what_lease_scaled_refuses(bad):
    history = [*flat(), bad]
    assert error_of(history) == error_of(history, method="lease_scaled")


def test_refuses_a_duplicate_month_older_than_the_window():
    history = [*flat(), *[decline.MonthlyVolume(date(2019, 5, 1), 10)] * 2]
    assert error_of(history) == error_of(history, method="lease_scaled")
    assert error_of(history)["code"] == "duplicate_month"


def test_numpy_volumes_give_the_python_result():
    history = of_case(FITTED)
    as_of = date.fromisoformat(FITTED["as_of"])
    wrapped = [decline.MonthlyVolume(row.month, np.int64(row.volume_bbl)) for row in history]
    assert forecast(wrapped, np.int64(24), as_of) == forecast(history, 24, as_of)


@pytest.mark.parametrize("case", [FITTED, UNFITTED], ids=["fit", "no-curve"])
def test_recommended_is_blended_decline_in_python_and_call(case):
    history, as_of = of_case(case), date.fromisoformat(case["as_of"])
    result = forecast(history, 24, as_of)
    assert result == forecast(history, 24, as_of, method="recommended")
    assert result == forecast(history, 24, as_of, method="blended_decline")
    request = {"history": [to_dict(row) for row in history], "as_of": as_of.isoformat(), "months": 24}
    for method in ({}, {"method": "recommended"}, {"method": "blended_decline"}):
        reply = json.loads(json.dumps(call(OPERATION, request | method), allow_nan=False))
        assert reply["operation"] == {"id": OPERATION, "contract": 2}
        assert from_dict(reply["result"]) == result


@pytest.mark.parametrize("case", [FITTED, UNFITTED], ids=["fit", "no-curve"])
def test_the_record_is_saved_and_used_by_the_phase_forecasts(case):
    result = forecast(of_case(case), 24, date.fromisoformat(case["as_of"]))
    assert loads(dumps(result)) == result
    assert pickle.loads(pickle.dumps(result)) == result
    basis = multiphase.GasStandard(14.73, 60)
    oil = multiphase.forecast_oil(result, gor=multiphase.ConstantRatio("GOR", 500.0),
                                  wor=multiphase.ConstantRatio("WOR", 1.0), gas_basis=basis)
    assert [row.oil.volume for row in oil.rows] == pytest.approx(volumes(result))
    start = index(date.fromisoformat(case["as_of"]))
    past = [decline.MonthlyVolume(month(start - 5 + k), 1000.0) for k in range(6)]
    water = [decline.MonthlyVolume(row.month, 1000.0 + 10 * k) for k, row in enumerate(past)]
    fit = ratio_fit.fit_monthly_ratio(ratio_fit.derive_monthly_ratios("WOR", past, water, gas_basis=basis),
                                      domain="time", method="linear")
    projected = ratio_fit.project_monthly_ratios(fit, result, gas_basis=basis, extrapolate=True)
    assert len(projected.values) == 24


@pytest.mark.parametrize("saved", FIXTURE["saved_by_01476ff"])
def test_records_saved_before_the_method_load_the_same(saved):
    result = loads(saved)
    assert result.method == "lease_scaled"
    assert stamped_as_saved(json.loads(dumps(result))["data"]) == stamped_as_saved(json.loads(saved)["data"])


TABLE = """| Months ahead | Median error of a lease | Total error | Total forecast | `lease_scaled`: median / total / bias |
|---:|---:|---:|---:|---:|
| 6 | 29.06 % | 28.65 % | 2.5 % too little | 31.61 / 30.89 / -6.15 % |
| 12 | 34.58 % | 34.05 % | 9.0 % too little | 36.86 / 36.02 / -12.42 % |
| 24 | 40.55 % | 36.36 % | 10.5 % too little | 42.77 / 37.59 / -12.79 % |"""
UPGRADE = ("""**`"recommended"` is now `"blended_decline"`, so default forecasts change.** Pass """
           """`method="lease_scaled"` to keep the former numbers, to the last bit on the same platform, NumPy and """
           """SciPy. Another build of them can stop a curve fit at a slightly different point: in our tests volumes """
           """then differed by up to 0.023 %.""",
           """**If you calibrated `volume_prediction_interval` with the former default, that calibration does not """
           """describe the new forecasts.** Do one of two things. Keep `method="lease_scaled"` in the forecast and """
           """keep your calibration. Or rebuild it: for each past cut-off, run `method="blended_decline"` with only """
           """the reports available then, for the same number of months, and replace `forecast_bbl`. """
           """`observed_bbl` stays. `scale_bbl` stays unless you took it from the forecast. Never mix methods in """
           """one calibration. `result.method` says which one made each forecast, and saving it with the """
           """calibration avoids this next time. Wellkit cannot detect the mix.""")
PAGES = ("docs/python-api/production.md", "docs/production-methods.md")


def words(path):
    """The text without line breaks or quote marks, so that a page can wrap as it likes."""
    return " ".join(line.removeprefix(">").strip() for line in (ROOT / path).read_text().splitlines()).split()


@pytest.mark.parametrize("path", [*PAGES, "specs/monthly-blended-decline.md"])
def test_published_figures(path):
    assert TABLE in (ROOT / path).read_text()


def percent(fraction):
    return f"{100 * fraction:.0f} %"


@pytest.mark.parametrize("path", [*PAGES, "specs/monthly-blended-decline.md"])
def test_illustrative_figures_follow_from_the_table(path):
    new, young, other = FIXTURE["yearly_change_per_row"]
    # An old well read as new: the fallback of each month over the one that the right row gives.
    cut = [exp((new - other) * k / 12) for k in range(1, 25)]
    right = [exp(other * k / 12) for k in range(1, 25)]  # A flat rate, declined by the right row.
    total, last = 1 - sum(a * b for a, b in zip(right, cut)) / sum(right), 1 - cut[-1]
    # A change of row, in month 24. Half of it where an equal curve does not move.
    steps = exp((young - new) * 2) - 1, exp((other - young) * 2) - 1
    text = " ".join(words(path))
    assert (f"24 months come out {percent(total / 2)} lower in total and month 24 comes out "
            f"{percent(last / 2)} lower. Without a curve they come out {round(100 * total)} % and "
            f"{percent(last)} lower.") in text
    assert "36 % a year instead of 8.5 %" in text
    assert f"without a curve then rises {round(100 * steps[0])} % and {percent(steps[1])}." in text
    assert f"half as much, about {round(50 * steps[0])} % and {percent(steps[1] / 2)}," in text


@pytest.mark.parametrize("path", [*PAGES, "CHANGELOG.md"])
def test_upgrade_text(path):
    text = " ".join(words(path))
    for paragraph in UPGRADE:
        assert paragraph in text
