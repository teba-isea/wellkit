"""Continuous phase forecasts of a SegmentedTHM curve, against printed and independent values.

The printed cases of specs/cases/decline-promotion.json give a rate, and the volume and time until
the curve reaches it. Here that rate is the forecast's limit, so the forecast must stop at the
printed time with the printed volume. The monthly volumes are compared with the closed integral of
each segment in 40-digit decimals, and the volumes under a changing ratio with a Gauss-Legendre
rule on the same rates. Every result comes from ``wellkit.call`` of the installed package.
"""

import json
import runpy
import warnings
from datetime import date
from itertools import pairwise
from math import e
from pathlib import Path

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, decline, from_dict, multiphase, production_clock, to_dict  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "specs/cases/decline-promotion.json").read_text(encoding="utf-8"))
exact_thm = runpy.run_path(str(ROOT / "evaluation/evaluate_decline_promotion.py"))["exact_thm"]
YEAR = 365.25
START = date(2024, 2, 1)
BASIS = multiphase.GasStandard(14.73, 60)
# The forecast integrates each piece numerically to a relative 1e-12.
RELATIVE = 1e-11
# It resolves the time at which a rate is reached to 1e-9 day.
RESOLUTION = 1e-9
# Nodes and weights of the five-point Gauss-Legendre rule on [-1, 1].
GAUSS = ((0.0, 0.5688888888888889), (0.5384693101056831, 0.47862867049936647),
         (-0.5384693101056831, 0.47862867049936647), (0.9061798459386640, 0.23692688505618908),
         (-0.9061798459386640, 0.23692688505618908))


def near(actual, expected, relative=RELATIVE, absolute=0.0):
    """Accept the sum of a relative and an absolute difference."""
    assert abs(actual - expected) <= relative * abs(expected) + absolute, (actual, expected)


def forecast(phase, curve, *, start=START, horizon, first, second, **options):
    """Run one forecast through JSON. ``first`` and ``second`` are GOR and WOR, or CGR and WGR."""
    names, unit = ((("gor", "wor"), "STB/day") if phase == "oil" else (("cgr", "wgr"), "scf/day"))
    reply = call(f"multiphase.forecast_{phase}_continuous", json.loads(json.dumps({
        "primary": to_dict(multiphase.PrimaryCurve(curve, unit, anchor=START)),
        "start": start.isoformat(), "horizon": horizon.isoformat(), "gas_basis": to_dict(BASIS),
        **{name: to_dict(ratio) for name, ratio in zip(names, (first, second), strict=True)},
        **options})))
    assert reply["ok"], reply
    return from_dict(reply["result"])


def constant(kind, value):
    return multiphase.ConstantRatio(kind, value)


def until(curve, limit):
    """Days and volume until an oil forecast reaches a rate."""
    result = forecast("oil", curve, horizon=date(2124, 2, 1), first=constant("GOR", 2),
                      second=constant("WOR", 0), minimum_rate_bbl_day=limit)
    assert result.causes == ("rate",)
    last = result.rows[-1]
    near(last.gas.cumulative, 2 * last.oil.cumulative)
    return result.elapsed_days, last.oil.cumulative


def check_printed_limits():
    case = CASES["thm_workbook"]
    curve = decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=case["q0_bbl_day"], annual_secant=case["annual_secant"],
        initial_b=case["initial_b"], final_b=case["final_b"], telf_days=case["telf_days"],
        terminal=decline.THMHyperbolicTerminal(at_days=case["terminal_years"] * YEAR,
                                               b=case["terminal_b"]))
    for days, rate, thousand_bbl in case["rows"]:
        elapsed, volume = until(curve, rate)
        near(elapsed, days, absolute=RESOLUTION)
        near(volume, 1000 * thousand_bbl, absolute=rate * RESOLUTION)

    case = CASES["terminal_by_age"]
    _, volume = until(decline.SegmentedTHM(
        q0_bbl_day=case["q0_bbl_day"], decline_per_day=case["decline_per_year"] / YEAR,
        initial_b=case["b"], final_b=case["b"], telf_days=30,
        terminal=decline.THMHyperbolicTerminal(at_days=case["terminal_years"] * YEAR,
                                               b=case["terminal_b"])), case["limit_bbl_day"])
    near(volume, case["eur_bbl"], 0, case["eur_rounding"])

    case = CASES["terminal_by_decline"]
    for b, _, eur, years in case["rows"]:
        elapsed, volume = until(decline.SegmentedTHM(
            q0_bbl_day=case["q0_bbl_day"], decline_per_day=case["decline_per_year"] / YEAR,
            initial_b=b, final_b=b, telf_days=30,
            terminal=decline.THMExponentialTerminal(annual_tangent=case["annual_tangent"])),
            case["limit_bbl_day"])
        near(elapsed / YEAR, years, 0, case["years_rounding"])
        near(volume / 1e6, eur, 0, case["eur_rounding_mmbbl"])


# Knots at 34.4, 74.4 and 100 days, so three months cross all of them.
SHAPE = dict(annual_secant=0.7, telf=20, bs=(2, 0.8), terminal_days=100, terminal_b=0.3)


def shaped(rate, *, terminal=True):
    """The curve, and its independent rate and cumulative at an age."""
    # Without a terminal, the independent one starts long after every forecast here has ended.
    shape = SHAPE if terminal else SHAPE | {"terminal_days": 10_000}
    curve = decline.SegmentedTHM.from_annual_secant(
        q0_bbl_day=rate, annual_secant=SHAPE["annual_secant"], final_b=SHAPE["bs"][1],
        telf_days=SHAPE["telf"], terminal=decline.THMHyperbolicTerminal(
            at_days=SHAPE["terminal_days"], b=SHAPE["terminal_b"]) if terminal else None)
    return curve, lambda days: exact_thm(days, q0=rate, **shape)


def under_line(state, left, right, per_day, older_days):
    """Integral of rate times ``per_day * (age + older_days)``, split at the knots."""
    knots = (e - 1) * SHAPE["telf"], (e + 1) * SHAPE["telf"], SHAPE["terminal_days"]
    total = 0.0
    for low, high in pairwise((left, *(knot for knot in knots if left < knot < right), right)):
        panel = (high - low) / 8
        for index in range(8):
            middle = low + (index + 0.5) * panel
            for node, weight in GAUSS:
                age = middle + node * panel / 2
                total += weight * panel / 2 * float(state(age)[0]) * per_day * (age + older_days)
    return total


def check_months(*, terminal):
    curve, state = shaped(1000, terminal=terminal)
    gas_curve, gas_state = shaped(2_000_000, terminal=terminal)
    starts = date(2024, 2, 1), date(2024, 3, 1)
    horizon, days = date(2024, 7, 1), (0, 29, 60, 90, 121, 151)
    # GOR = 10 scf/STB for each day of age, and age starts 31 days before the curve.
    growing = multiphase.PowerRatio("GOR", date(2024, 1, 1), 50, 500, 1, 1)
    for first, start in enumerate(starts):
        oil = forecast("oil", curve, start=start, horizon=horizon, first=growing,
                       second=constant("WOR", 0.5), availability=0.8)
        gas = forecast("gas", gas_curve, start=start, horizon=horizon,
                       first=constant("CGR", 4), second=constant("WGR", 1))
        assert oil.causes == gas.causes == ("horizon",)
        for months, row, gas_row in zip(pairwise(days[first:]), oil.rows, gas.rows, strict=True):
            volume, gas_volume = (float(curve_state(months[1])[1] - curve_state(months[0])[1])
                                  for curve_state in (state, gas_state))
            near(row.oil.volume, 0.8 * volume)
            near(row.water.volume, 0.4 * volume)
            near(row.gas.volume, 0.8 * under_line(state, *months, 10, 31))
            near(gas_row.gas.volume, gas_volume)
            near(gas_row.condensate.volume, 4 * gas_volume / 1e6)
            near(gas_row.water.volume, gas_volume / 1e6)


def check_clocks():
    """Ten days off from day 30: the curve loses them, or waits at the age it had reached."""
    curve, state = shaped(1000)
    outage = (production_clock.Interruption(date(2024, 3, 2), date(2024, 3, 12)),)
    calendar = float(state(30)[1] + state(60)[1] - state(40)[1])
    for clock, expected in (
            (production_clock.ForecastClock("calendar", interruptions=outage), calendar),
            (production_clock.ForecastClock("productive", interruptions=outage,
                                            primary_active_days=0), float(state(50)[1]))):
        result = forecast("oil", curve, horizon=date(2024, 4, 1), first=constant("GOR", 2),
                          second=constant("WOR", 0), clock=to_dict(clock))
        near(result.rows[-1].oil.cumulative, expected)


def check_refusals():
    curve, _ = shaped(1000)
    primary = to_dict(multiphase.PrimaryCurve(curve, "STB/day", anchor=START))
    request = {"start": "2024-01-01", "horizon": "2024-03-01", "gas_basis": to_dict(BASIS),
               "gor": to_dict(constant("GOR", 2)), "wor": to_dict(constant("WOR", 0))}
    early = call("multiphase.forecast_oil_continuous", request | {"primary": primary})
    assert (early["error"]["code"], early["error"]["field"]) == ("before_anchor", "start")
    primary["data"]["curve"] = {"wellkit": "0", "type": "decline.SmoothTHM", "data": {}}
    smooth = call("multiphase.forecast_oil_continuous", request | {"primary": primary})
    assert smooth["error"]["code"] == "experimental_operation"


def main():
    check_printed_limits()
    check_months(terminal=True)
    check_months(terminal=False)
    check_clocks()
    check_refusals()


if __name__ == "__main__":
    main()
