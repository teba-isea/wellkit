"""Published and hand-worked cases for the stable decline operations.

"Rfour" is Rfour Energy, "Arps decline: a practical guide", a company technical
page with the author's own worked values, not a peer-reviewed source:
https://rfourenergy.com/blog/arps-dca-practical-guide
"""

import json
import subprocess
import sys
import textwrap
from datetime import date, timedelta
from math import exp, log, sqrt

import pytest

from wellkit import WellkitError, call, decline, dumps, loads, series, to_dict

YEAR = 365.25
ORIGIN = date(2001, 1, 1)


def convert(value, source, target, *, b=0, days=(YEAR, YEAR), units=("fraction", "fraction")):
    return decline.convert_decline(
        value, from_period_days=days[0], to_period_days=days[1], from_convention=source,
        to_convention=target, b=b, from_unit=units[0], to_unit=units[1])


def test_convert_published_values():
    # PetroWiki, "Production forecasting decline curve analysis" (web page):
    # an effective 10 % per year is a nominal 10.54 % per year.
    for effective in ("secant", "tangent"):
        assert convert(10, effective, "nominal", units=("percent", "percent")) == pytest.approx(
            10.54, abs=0.005)
    # Rfour Table 2: nominal 0.80 per year, first year, printed to 0.1 %.
    for b, secant in ((0, 55.1), (0.5, 49.0), (1, 44.4)):
        units = ("fraction", "percent")
        assert convert(0.8, "nominal", "secant", b=b, units=units) == pytest.approx(secant, abs=0.05)
        assert convert(0.8, "nominal", "tangent", b=b, units=units) == pytest.approx(55.1, abs=0.05)


def test_convert_hand_worked_period_change_and_growth():
    # b=1, 50 % secant over 10 days: nominal D*T = 0.5/(1-0.5) = 1.
    # Over 5 days D*T = 0.5, and the loss is 0.5/1.5 = 1/3.
    assert convert(0.5, "secant", "secant", b=1, days=(10, 5)) == pytest.approx(1 / 3)
    # b=2, D*T = 4: loss 1 - (1+8)^(-1/2) = 2/3. Half the period: 1 - 5^(-1/2).
    assert convert(4, "nominal", "secant", b=2) == pytest.approx(2 / 3)
    assert convert(2 / 3, "secant", "secant", b=2, days=(10, 5)) == pytest.approx(1 - 1 / sqrt(5))
    # Growth, b=-1: loss = 1 - (1 - D*T) = D*T, so D*T = -0.5 gains 50 %.
    assert convert(-0.5, "nominal", "secant", b=-1) == pytest.approx(-0.5)
    # Tangent growth: -ln 2 per period doubles the rate, a loss of -1.
    assert convert(-log(2), "nominal", "tangent") == pytest.approx(-1)


def target(total, b, *, q0=1000, history=0, floor=50, bounds=(1e-7, 0.1)):
    return decline.solve_target_eur(
        anchor=ORIGIN, historical_bbl=history, target_total_bbl=total, q0_bbl_day=q0, b=b,
        minimum_rate_bbl_day=floor, decline_bounds_per_day=bounds)


def test_target_eur_rfour_example():
    # Rfour example 3 and Table 5: Di = 0.20 per year, targets printed to 0.001 or 0.01 MMbbl.
    for b, total in ((0, 1.735e6), (0.5, 2.836e6), (1, 5.47e6)):
        result = target(total, b)
        assert result.model.decline_per_day * YEAR == pytest.approx(0.20, abs=5e-4)
    assert target(2.836e6, 0.5).elapsed_days / YEAR == pytest.approx(34.7, abs=0.05)
    assert target(5.47e6, 1).elapsed_days / YEAR == pytest.approx(95, abs=0.5)
    # After three years: 592 bbl/d, 0.843 MMbbl produced, nominal decline 0.154.
    later = target(2.836e6, 0.5, q0=592, history=0.843e6)
    assert later.model.decline_per_day * YEAR == pytest.approx(0.154, abs=5e-4)


def test_target_eur_semutang():
    # Rahaman et al., arXiv 2505.12333, Well 5, in MMscf and days (unit independent).
    common = {"q0": 2.6755, "floor": 0.03, "history": 10941.9205, "bounds": (1e-6, 1)}
    assert target(11139.34587, 0, **common).model.decline_per_day == pytest.approx(0.0134, abs=5e-5)
    harmonic = target(14021.9205, 1, **common)
    assert harmonic.model.decline_per_day == pytest.approx(0.0039, abs=5e-5)
    # (q0/qab - 1)/D with the printed D = 0.0039: the text's 22,611 days.
    assert (2.6755 / 0.03 - 1) / 0.0039 == pytest.approx(22611, abs=1)


def sensitivity(b, history, **options):
    # Rfour example 3: the points are rebuilt from the printed curve
    # q = 1000 bbl/d, D = 0.20 per year, every 30 days for three years.
    daily = 0.20 / YEAR
    points = tuple(
        decline.RatePoint(ORIGIN + timedelta(days=day),
                          1000 * (exp(-daily * day) if not b else (1 + b * daily * day) ** (-1 / b)))
        for day in range(0, 1096, 30))
    stop = ORIGIN + timedelta(days=1096)
    return points, {
        "start": ORIGIN, "stop": stop, "b_scenarios": (float(b),), "as_of": stop,
        "historical_bbl": history, "minimum_rate_bbl_day": 50,
        "options": decline.RateTimeOptions(
            rate_bounds_bbl_day=(1, 1e5), decline_bounds_per_day=(1e-7, 0.1), **options),
    }


# Table 5 prints history and EUR for b = 0 and 0.5. For b = 1 only the EUR:
# history = (qi/D) ln(1 + D t) = 1000 / (0.2/365.25) * ln(1.6) = 858,345 bbl.
@pytest.mark.parametrize("b, history, eur, tolerance", [
    (0, 0.824e6, 1.735e6, 1000),
    (0.5, 0.843e6, 2.836e6, 1000),
    (1, 858345, 5.47e6, 5000),
])
def test_eur_sensitivity_rfour_example(b, history, eur, tolerance):
    points, arguments = sensitivity(b, history)
    result = decline.eur_sensitivity(points, **arguments)
    assert result.scenarios[0].eur_bbl == pytest.approx(eur, abs=tolerance)
    # The points follow the Arps law exactly, so the fit must return its parameters.
    model = result.scenarios[0].fit.model
    assert model.q0_bbl_day == pytest.approx(1000, rel=1e-7)
    assert model.decline_per_day == pytest.approx(0.20 / YEAR, rel=1e-7)


def requests():
    points, arguments = sensitivity(0.5, 0.843e6)
    return {
        "decline.convert_decline": {
            "value": 0.8, "from_period_days": YEAR, "to_period_days": YEAR,
            "from_convention": "nominal", "to_convention": "secant", "b": 0.5,
            "from_unit": "fraction", "to_unit": "percent"},
        "decline.solve_target_eur": {
            "anchor": ORIGIN, "historical_bbl": 0, "target_total_bbl": 2.836e6,
            "q0_bbl_day": 1000, "b": 0.5, "minimum_rate_bbl_day": 50,
            "decline_bounds_per_day": (1e-7, 0.1)},
        "decline.eur_sensitivity": {"points": points, **arguments},
        "series.bourdet_derivative": {
            "times": (1.0, 2.0, 4.0), "values": (0.0, 1.0, 3.0), "smoothing_decades": 0},
    }


def wire(value):
    # Plain JSON for numbers and text; envelopes for records, dates and tuples of records.
    return json.loads(json.dumps(to_dict(value)))


@pytest.mark.parametrize("operation", sorted(requests()))
def test_call_and_json_round_trip_match_the_direct_result(operation):
    arguments = requests()[operation]
    module, name = operation.split(".")
    function = getattr({"decline": decline, "series": series}[module], name)
    direct = function(**arguments)
    request = {key: value if type(value) in (int, float, str) else wire(value)
               for key, value in arguments.items()}
    response = call(operation, request)
    assert response["ok"], response
    assert response["operation"] == {"id": operation, "contract": 1}
    assert response["result"] == to_dict(direct)
    assert loads(dumps(direct)) == direct


@pytest.mark.parametrize("options", [
    {"method": "soft_l1", "loss_scale_bbl_day": 2.0},
    {"method": "ransac",
     "ransac": decline.RansacControls(seed=1, threshold_bbl_day=1.0, trials=4)},
])
def test_call_rejects_the_experimental_methods(options):
    points, arguments = sensitivity(0.5, 0.843e6, **options)
    request = {key: value if type(value) in (int, float) else wire(value)
               for key, value in {"points": points, **arguments}.items()}
    error = call("decline.eur_sensitivity", request)["error"]
    assert (error["code"], error["field"]) == ("experimental_operation", "options.method")
    assert decline.eur_sensitivity(points, **arguments).scenarios[0].eur_bbl > 0


HUGE = 10 ** 5000


@pytest.mark.parametrize("function, changes, code, field", [
    ("decline.convert_decline", {"value": HUGE}, "invalid_number", "value"),
    ("decline.convert_decline", {"to_period_days": 0}, "invalid_interval", "to_period_days"),
    ("decline.convert_decline", {"from_convention": "x"}, "invalid_convention", "from_convention"),
    ("decline.convert_decline", {"to_unit": []}, "invalid_unit", "to_unit"),
    ("decline.convert_decline", {"from_convention": "secant", "value": 1.0},
     "invalid_effective", "value"),
    ("decline.solve_target_eur", {"q0_bbl_day": HUGE}, "invalid_number", "q0_bbl_day"),
    ("decline.solve_target_eur", {"anchor": "2001-01-01"}, "invalid_date", "anchor"),
    ("decline.solve_target_eur", {"minimum_rate_bbl_day": 2000},
     "infeasible_target", "minimum_rate_bbl_day"),
    ("decline.solve_target_eur", {"decline_bounds_per_day": (0.1, 0.01)},
     "invalid_bounds", "decline_bounds_per_day"),
    ("decline.eur_sensitivity", {"historical_bbl": -1}, "invalid_eur", "historical_bbl"),
    ("decline.eur_sensitivity", {"as_of": ORIGIN}, "invalid_eur", "as_of"),
    ("decline.eur_sensitivity", {"b_scenarios": (HUGE,)}, "invalid_scenarios",
     "b_scenarios[0]"),
    ("decline.eur_sensitivity", {"b_scenarios": 5}, "invalid_scenarios", "b_scenarios"),
    ("decline.eur_sensitivity", {"points": 5}, "invalid_observation", "points"),
    ("decline.eur_sensitivity", {"points": (1,)}, "invalid_observation", "points[0]"),
    ("decline.eur_sensitivity", {"start": None}, "invalid_window", "start"),
    ("decline.eur_sensitivity", {"options": decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 10), decline_bounds_per_day=(0, 1), loss_scale_bbl_day=1.0)},
     "invalid_options", "options.loss_scale_bbl_day"),
    ("decline.eur_sensitivity", {"options": decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 10), decline_bounds_per_day=(0, 1), method="ransac")},
     "invalid_options", "options.ransac"),
    ("decline.eur_sensitivity", {"options": decline.RateTimeOptions(
        rate_bounds_bbl_day=(1, 10), decline_bounds_per_day=(0, 1), method="ransac",
        ransac=decline.RansacControls(seed=1, threshold_bbl_day=1.0, trials=0))},
     "invalid_options", "options.ransac.trials"),
    ("series.bourdet_derivative", {"values": (1.0, 2.0)}, "invalid_samples", "values"),
    ("series.bourdet_derivative", {"times": (1.0, 1.0, 2.0)}, "invalid_time", "times[1]"),
    ("series.bourdet_derivative", {"values": (0.0, HUGE, 1.0)}, "invalid_samples", "values[1]"),
    ("series.bourdet_derivative", {"smoothing_decades": -1}, "invalid_smoothing",
     "smoothing_decades"),
    ("series.bourdet_derivative", {"times": 5}, "invalid_samples", "times"),
])
def test_rejections_name_the_field(function, changes, code, field):
    module, name = function.split(".")
    arguments = requests()[function] | changes
    with pytest.raises(WellkitError) as caught:
        getattr({"decline": decline, "series": series}[module], name)(**arguments)
    assert (caught.value.code, caught.value.field) == (code, field)


def test_promoted_operations_emit_no_experimental_warning():
    script = textwrap.dedent("""
        import warnings
        from datetime import date, timedelta
        from wellkit import ExperimentalWarning, call, decline, series
        warnings.simplefilter("error", ExperimentalWarning)
        start = date(2024, 1, 1)
        points = [decline.RatePoint(start + timedelta(days=30 * i), 100 * 0.97**i) for i in range(6)]
        decline.convert_decline(0.1, from_period_days=365.25, to_period_days=1,
                                from_convention="nominal", to_convention="secant", b=1,
                                from_unit="fraction", to_unit="fraction")
        decline.solve_target_eur(anchor=start, historical_bbl=0, target_total_bbl=9000,
                                 q0_bbl_day=80, b=0.5, minimum_rate_bbl_day=20,
                                 decline_bounds_per_day=(0.001, 0.03))
        decline.eur_sensitivity(
            points, start=start, stop=date(2024, 7, 1), b_scenarios=(0.5,),
            as_of=date(2024, 7, 1), historical_bbl=1.0, minimum_rate_bbl_day=5.0,
            options=decline.RateTimeOptions(rate_bounds_bbl_day=(1, 1000),
                                            decline_bounds_per_day=(0, 0.1)))
        series.bourdet_derivative((1, 2, 3), (1, 2, 3), smoothing_decades=0)
        assert call("series.bourdet_derivative",
                    {"times": [1, 2], "values": [1, 2], "smoothing_decades": 0})["ok"]
    """)
    result = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
