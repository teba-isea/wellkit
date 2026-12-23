"""Published and hand-worked cases for the stable segmented and staged decline curves.

"Rfour" is Rfour Energy, "Arps decline: a practical guide", a company web page
with its author's own worked values, not a reviewed article:
https://rfourenergy.com/blog/arps-dca-practical-guide
"Semutang" is Rahaman et al., conference paper on arXiv, Well 5:
https://arxiv.org/abs/2505.12333
Tolerances are half a unit of the last printed digit unless stated.
"""

import subprocess
import sys
from datetime import date
from math import exp, inf, log, nextafter

import pytest

from wellkit import WellkitError, call, dumps, from_dict, loads, to_dict
from wellkit.decline import (
    PLE, SEPD, ArpsProfile, ArpsSegment, Duong, Plateau, ProductionCurve, Ramp, forecast,
)


ORIGIN = date(2001, 1, 1)
YEAR = 365.25
# Rfour states 8 % per year effective; the nominal value per day is -ln(0.92)/365.25.
TERMINAL = -log(0.92) / YEAR


def life(curve, rate):
    """Days until a strictly declining ProductionCurve reaches a rate."""
    low, high = 0.0, 500 * YEAR
    for _ in range(100):
        mid = (low + high) / 2
        low, high = (mid, high) if curve.rate_at_days(mid) > rate else (low, mid)
    return low


def test_rfour_example_2_change_of_b_after_one_year():
    curve = ArpsProfile(ORIGIN, 1000, 3 / YEAR, 2, segments=(ArpsSegment(YEAR, b=0.5),))
    assert curve.rate_at_days(YEAR) == pytest.approx(378, abs=0.5)
    assert curve.cumulative_at_days(curve.time_at_rate(20)) == pytest.approx(696_000, abs=500)


@pytest.mark.parametrize("b, switch_years, eur_bbl, years", [
    (0.5, 21.5, 822_000, 22.5), (0.9, 11.9, 1_326_000, 37.0), (1.3, 8.3, 1_768_000, 42.6),
])
def test_rfour_example_4_terminal_decline(b, switch_years, eur_bbl, years):
    curve = ArpsProfile(ORIGIN, 1000, 0.8 / YEAR, b, terminal_decline_per_day=TERMINAL)
    end = curve.time_at_rate(10)
    assert curve.knots_days[-1] / YEAR == pytest.approx(switch_years, abs=0.05)
    assert end / YEAR == pytest.approx(years, abs=0.05)
    assert curve.cumulative_at_days(end) == pytest.approx(eur_bbl, abs=500)


@pytest.mark.parametrize("b, eur_bbl, years", [(0.9, 1_685_000, 86.2), (1.3, 4_537_000, 381.8)])
def test_rfour_example_4_without_terminal_decline(b, eur_bbl, years):
    curve = ArpsProfile(ORIGIN, 1000, 0.8 / YEAR, b)
    end = curve.time_at_rate(10)
    assert end / YEAR == pytest.approx(years, abs=0.05)
    assert curve.cumulative_at_days(end) == pytest.approx(eur_bbl, abs=500)


@pytest.mark.parametrize("b, switch_years, eur_bbl", [(0.5, 21.5, 822_000), (0.9, 11.9, 1_326_000)])
def test_rfour_example_4_production_curve(b, switch_years, eur_bbl):
    curve = ProductionCurve(ORIGIN, 1000, 0.8 / YEAR, b, terminal_decline_per_day=TERMINAL)
    assert curve.terminal_start_days / YEAR == pytest.approx(switch_years, abs=0.05)
    assert curve.cumulative_at_days(life(curve, 10)) == pytest.approx(eur_bbl, abs=500)


@pytest.mark.parametrize("b, decline, volume, volume_abs, days, days_abs", [
    (0, 0.0134, 197.4, 0.05, 335.13, 0.005),
    # The paper prints 3080; the formula gives 3080.7, so it cut the decimals: 1 MMscf.
    (1, 0.0039, 3080, 1, 22_611, 0.5),
])
def test_semutang_exponential_and_harmonic(b, decline, volume, volume_abs, days, days_abs):
    # Rates in MMscf/day; the arithmetic does not depend on the volume unit.
    curve = ArpsProfile(ORIGIN, 2.6755, decline, b)
    end = curve.time_at_rate(0.03)
    assert end == pytest.approx(days, abs=days_abs)
    assert curve.cumulative_at_days(end) == pytest.approx(volume, abs=volume_abs)


def test_hand_worked_flat_shut_in_and_restart():
    # 100 bbl/d for 10 days = 1000 bbl; 10 days shut in; then 80 bbl/d halving
    # every 10 days gives 80 * 10/ln2 * (1 - 1/2) = 400/ln2 bbl.
    curve = ArpsProfile(ORIGIN, 100, 0, 0, segments=(
        ArpsSegment(10, q0_bbl_day=0),
        ArpsSegment(20, q0_bbl_day=80, decline_per_day=log(2) / 10),
    ))
    assert curve.rate_at_days(15) == 0
    assert curve.rate_at_days(30) == pytest.approx(40)
    assert curve.cumulative_at_days(20) == 1000
    assert curve.cumulative_at_days(30) == pytest.approx(1000 + 400 / log(2))
    assert curve.time_at_rate(40) == pytest.approx(30)


def test_inverse_never_returns_a_knot_where_the_rate_jumps():
    curve = ArpsProfile(ORIGIN, 200, log(2), 0, segments=(
        ArpsSegment(1, q0_bbl_day=5, decline_per_day=0.1),
    ))
    left_limit = ArpsProfile(ORIGIN, 200, log(2), 0).rate_at_days(1)
    target = nextafter(left_limit, inf)
    try:
        day = curve.time_at_rate(target)
    except WellkitError as error:
        assert error.code == "numeric_range"
    else:
        assert day < 1


def test_hand_worked_growth_then_exponential_decline():
    # b = -1 and D = -0.1 give q = 100 (1 + 0.1 t): a trapezoid of 10 days from
    # 100 to 200 bbl/d, 1500 bbl. Then 200 bbl/d halving every 10 days.
    curve = ArpsProfile(ORIGIN, 100, -0.1, -1, segments=(
        ArpsSegment(10, b=0, decline_per_day=log(2) / 10),
    ))
    assert curve.rate_at_days(10) == pytest.approx(200)
    assert curve.cumulative_at_days(10) == pytest.approx(1500)
    assert curve.cumulative_at_days(20) == pytest.approx(1500 + 1000 / log(2))
    with pytest.raises(WellkitError) as error:
        curve.time_at_rate(150)
    assert error.value.code == "ambiguous_rate"


def test_hand_worked_ramp_plateau_and_decline():
    # Ramp 0 to 120 bbl/d in 10 days (triangle, 600 bbl), plateau 5 days
    # (rectangle, 600 bbl), then 120 bbl/d halving every 20 days.
    curve = ProductionCurve(ORIGIN, 120, log(2) / 20, 0, ramp=Ramp(0, 10), plateau=Plateau(5))
    assert curve.decline_start_days == 15
    assert curve.rate_at_days(5) == 60
    assert curve.rate_at_days(35) == pytest.approx(60)
    assert curve.cumulative_at_days(10) == 600
    assert curve.cumulative_at_days(15) == 1200
    assert curve.cumulative_at_days(35) == pytest.approx(1200 + 1200 / log(2))
    # Days 5 to 20: ramp (60 + 120)/2 * 5 = 450, plateau 600, then 5 days of decline.
    decline = 120 * 20 / log(2) * (1 - 2 ** -0.25)
    assert curve.volume_between_days(5, 20) == pytest.approx(1050 + decline)


def test_hand_worked_parameter_constructors():
    # D1 = 0.2 and n = 0.5 give the coefficient D1/n = 0.4. At day 4 the exponent
    # is -0.001 * 4 - 0.4 * sqrt(4) = -0.804.
    ple = PLE.from_loss_ratio(anchor=ORIGIN, q0_bbl_day=100, d1_per_day_n=0.2,
                              d_infinity_per_day=0.001, n=0.5)
    assert ple.d_hat_per_day_n == 0.4
    assert ple.rate(date(2001, 1, 5)) == pytest.approx(100 * exp(-0.804))
    # C = 0.2 and n = 0.5 give tau = C**(-1/n) = 25 days. At day 100,
    # (100/25)**0.5 = 2.
    sepd = SEPD.from_power_coefficient(anchor=ORIGIN, q0_bbl_day=100,
                                       coefficient_per_day_n=0.2, n=0.5)
    assert sepd.tau_days == pytest.approx(25)
    assert sepd.rate(date(2001, 4, 11)) == pytest.approx(100 * exp(-2))
    # q1 = 500, a = 1, m = 1.5 at day 4: 4**-1.5 = 1/8 and the exponent is
    # 1/(1 - 1.5) * (4**-0.5 - 1) = -2 * -0.5 = 1, so q = 62.5 e.
    duong = Duong.from_day_one(origin=ORIGIN, q1_bbl_day=500, a=1, m=1.5)
    assert duong.anchor == date(2001, 1, 2)
    assert duong.rate(date(2001, 1, 5)) == pytest.approx(62.5 * exp(1))


@pytest.mark.parametrize("as_of, months, field", [
    (date(2001, 1, 31), 3, "months"), (date(2001, 6, 30), 1, "as_of"), (date(2001, 2, 28), 1, "months"),
])
def test_forecast_past_the_end_names_the_forecast_argument(as_of, months, field):
    curve = ArpsProfile(ORIGIN, 100, 0.01, 1, end_days=60)
    with pytest.raises(WellkitError) as error:
        forecast(curve, as_of=as_of, months=months)
    assert (error.value.code, error.value.field) == ("outside_profile", field)


CURVES = (
    ArpsProfile(ORIGIN, 100, -0.01, -1, segments=(ArpsSegment(20.5, b=1, decline_per_day=0.02),),
                end_days=4000, terminal_decline_per_day=0.001),
    ProductionCurve(ORIGIN, 120, 0.02, 0.5, ramp=Ramp(10, 7.5), plateau=Plateau(4),
                    terminal_decline_per_day=0.001),
    PLE.from_loss_ratio(anchor=ORIGIN, q0_bbl_day=100, d1_per_day_n=0.2,
                        d_infinity_per_day=0.001, n=0.5),
    SEPD.from_power_coefficient(anchor=ORIGIN, q0_bbl_day=100, coefficient_per_day_n=0.2, n=0.5),
    Duong.from_day_one(origin=ORIGIN, q1_bbl_day=500, a=1, m=1.5),
)


@pytest.mark.parametrize("curve", CURVES, ids=lambda curve: type(curve).__name__)
def test_curves_round_trip_and_forecast_through_call(curve):
    assert loads(dumps(curve)) == curve
    response = call("decline.forecast",
                    {"curve": to_dict(curve), "as_of": "2001-01-31", "months": 3})
    assert from_dict(response["result"]) == forecast(curve, as_of=date(2001, 1, 31), months=3)


def test_stable_curves_and_constructors_do_not_warn():
    code = """
import warnings
from datetime import date
from wellkit import ExperimentalWarning, call, dumps, loads, to_dict
warnings.simplefilter("error", ExperimentalWarning)
from wellkit import decline as d

origin = date(2001, 1, 1)
curves = [
    d.ArpsProfile(origin, 100, 0.01, 1, segments=(d.ArpsSegment(5, b=0.5),)),
    d.ProductionCurve(origin, 100, 0.01, 0.5, ramp=d.Ramp(0, 3), plateau=d.Plateau(2)),
    d.PLE.from_loss_ratio(anchor=origin, q0_bbl_day=10, d1_per_day_n=0.1,
                          d_infinity_per_day=0, n=0.5),
    d.SEPD.from_power_coefficient(anchor=origin, q0_bbl_day=10, coefficient_per_day_n=0.1, n=0.5),
    d.Duong.from_day_one(origin=origin, q1_bbl_day=10, a=1, m=2),
]
curves[0].diagnostics_at_days(1), curves[0].time_at_rate(50), curves[0].cumulative_at_days(9)
for curve in curves:
    assert loads(dumps(curve)) == curve
    assert d.forecast(curve, as_of=date(2001, 1, 31), months=1)
    assert call("decline.forecast",
                {"curve": to_dict(curve), "as_of": "2001-01-31", "months": 1})["ok"]
for curve in curves[2:]:
    try:
        curve.rate_at_age(2)
    except ExperimentalWarning:
        pass
    else:
        raise AssertionError("fractional ages stay experimental")
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_thm_curves_still_have_no_calendar_forecast():
    from wellkit.decline import SegmentedTHM
    curve = SegmentedTHM(q0_bbl_day=10, decline_per_day=0.01, final_b=0.5, telf_days=30)
    with pytest.raises(WellkitError) as error:
        forecast(curve, as_of=date(2001, 1, 31), months=1)
    assert error.value.code == "invalid_time"


@pytest.mark.parametrize("build, code, field", [
    (lambda: ArpsProfile(ORIGIN, -1, 0.1, 1), "invalid_model", "q0_bbl_day"),
    (lambda: ArpsProfile(ORIGIN, 0, 0.1, 0), "invalid_model", "decline_per_day"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, -1), "invalid_model", "b"),
    (lambda: ArpsProfile(ORIGIN, 1, -0.1, 0), "invalid_model", "end_days"),
    (lambda: ArpsProfile(ORIGIN, 10**5000, 0.1, 1), "invalid_model", "q0_bbl_day"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1, segments=[]), "invalid_transition", "segments"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1, segments=(None,)), "invalid_transition",
     "segments[0]"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1, segments=(ArpsSegment(2), ArpsSegment(2))),
     "invalid_transition", "segments[1].at_days"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1, terminal_decline_per_day=1),
     "invalid_terminal_decline", "terminal_decline_per_day"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1).rate(date(2000, 1, 1)), "before_anchor", "at"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1).rate_at_days(-1), "invalid_time", "elapsed_days"),
    (lambda: ProductionCurve(ORIGIN, 1, 0.1, 1, ramp=Ramp(2, 1)), "invalid_ramp",
     "ramp.initial_rate_bbl_day"),
    (lambda: ProductionCurve(ORIGIN, 1, 0.1, 1, plateau=3), "invalid_plateau", "plateau"),
    (lambda: ProductionCurve(ORIGIN, 1, 0.1, 0, terminal_decline_per_day=0.01),
     "invalid_terminal_decline", "terminal_decline_per_day"),
    (lambda: ProductionCurve(ORIGIN, 1, 0.1, 1).rate_at_days(-1), "invalid_time",
     "elapsed_days"),
    (lambda: ProductionCurve(ORIGIN, 1, 0.1, 1).rate(date(2000, 1, 1)), "before_anchor", "at"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1).volume_between_days(-1, 5), "invalid_time", "start"),
    (lambda: ArpsProfile(ORIGIN, 1, 0.1, 1, end_days=3).volume_between_days(0, 5),
     "outside_profile", "stop"),
    (lambda: ProductionCurve("2001", 1, 0.1, 1), "invalid_date", "anchor"),
    (lambda: PLE("2001", 1, 1, 0, 0.5), "invalid_date", "anchor"),
    (lambda: SEPD(None, 1, 1, 0.5), "invalid_date", "anchor"),
    (lambda: Duong(ORIGIN, ORIGIN, 1, 1, 2), "invalid_model", "anchor"),
    (lambda: Duong(None, ORIGIN, 1, 1, 2), "invalid_date", "origin"),
    (lambda: PLE.from_loss_ratio(anchor=ORIGIN, q0_bbl_day=1, d1_per_day_n=-1,
                                 d_infinity_per_day=0, n=0.5), "invalid_number", "d1_per_day_n"),
    (lambda: SEPD.from_power_coefficient(anchor=ORIGIN, q0_bbl_day=1, coefficient_per_day_n=1,
                                         n=2), "invalid_model", "n"),
    (lambda: Duong.from_day_one(origin=ORIGIN, q1_bbl_day=-1, a=1, m=2), "invalid_number",
     "q1_bbl_day"),
])
def test_rejections_name_the_field(build, code, field):
    with pytest.raises(WellkitError) as error:
        build()
    assert (error.value.code, error.value.field) == (code, field)
