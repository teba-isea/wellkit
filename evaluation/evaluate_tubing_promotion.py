"""Acceptance cases of ``tubing.tubing_pressure`` and ``operating_points`` through ``wellkit.call``.

Every expectation is printed by a source, stored in ``specs/cases/tubing-flow.json``, or worked out
here by hand, and every result goes through JSON both ways. Run it against the installed package.
"""

import json
import warnings
from datetime import date
from math import cos, isclose, pi, radians
from pathlib import Path

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, dumps, from_dict, loads, to_dict, tubing, well  # noqa: E402

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/tubing-flow.json")
                   .read_text(encoding="utf-8"))
FT3_PER_BBL = 42 * 231 / 1728
GAL_PER_FT3 = 1728 / 231
M3_PER_BBL = 0.158987294928
PA_PER_PSI = 6894.757293168361


def survives(record):
    assert loads(dumps(record)) == record == from_dict(json.loads(json.dumps(to_dict(record))))
    return record


def answer(operation, request):
    wire = json.loads(json.dumps({key: to_dict(value) for key, value in request.items()}))
    return json.loads(json.dumps(call(operation, wire), allow_nan=False))


def run(operation, **request):
    reply = answer(operation, request)
    assert reply["ok"], reply
    assert reply["operation"] == {"id": operation, "contract": 1}
    return survives(from_dict(reply["result"]))


def refused(operation, **request):
    reply = answer(operation, request)
    assert not reply["ok"], reply
    return reply["error"]


def near(computed, printed):
    value, tolerance = printed
    assert abs(computed - value) <= tolerance, (computed, value, tolerance)


def area_ft2(inner_in):
    return pi / 4 * (inner_in / 12)**2


def rate_stb_day(velocity_ft_per_s, inner_in):
    return velocity_ft_per_s * area_ft2(inner_in) * 86400 / FT3_PER_BBL


def pipe(inner_in, length_ft, rise, points, rate, wellhead, roughness_in=0.0, rod_in=0.0):
    """The request for one straight pipe at 100 degF."""
    return {"stations": (tubing.Station(0, 0, 100),
                         tubing.Station(length_ft, length_ft * rise, 100)),
            "sections": (tubing.TubingSection(length_ft, inner_in, roughness_in, rod_in),),
            "fluid": tuple(points), "liquid_rate_stb_day": rate,
            "wellhead_pressure_psia": wellhead, "step_tolerance_psi": 0.001}


def liquid(density, viscosity):
    return [tubing.FluidPoint(100, p, 1, density, viscosity) for p in (1, 1e5)]


def gassy(viscosity, gas_ft3_per_stb, pressure=1000):
    """Liquid with an ideal gas that takes that volume at that pressure."""
    return [tubing.FluidPoint(100, p, 1, 55, viscosity, gas_ft3_per_stb * pressure / p,
                              0.004 * p, 0.015, 30) for p in (0.1 * pressure, 10 * pressure)]


def check_printed_liquid():
    case = CASES["vertical_liquid_well"]
    inner = case["inner_diameter_in"]
    result = run("tubing.tubing_pressure", **pipe(
        inner, case["length_ft"], cos(radians(case["deviation_deg"])),
        liquid(case["density_lb_per_ft3"], case["viscosity_cp"]), case["liquid_rate_stb_day"],
        case["assumed"]["wellhead_pressure_psia"], case["relative_roughness"] * inner))
    near(result.bottom_pressure_psia - result.wellhead_pressure_psia, case["pressure_drop_psi"])
    near(result.profile[0].reynolds, case["reynolds"])

    case = CASES["turbulent_drillpipe"]
    result = run("tubing.tubing_pressure", **pipe(
        case["inner_diameter_in"], case["length_ft"], 1,
        liquid(case["density_lb_per_gal"] * GAL_PER_FT3, case["viscosity_cp"]),
        case["rate_gal_per_min"] * 1440 / 42, 100, case["roughness_in"]))
    near(result.friction_psi, case["friction_psi"])
    near(result.profile[0].reynolds, case["reynolds"])
    # A column of 9 lb/gal over 10,000 ft, by hand.
    assert isclose(result.gravity_psi, 9 * GAL_PER_FT3 * 10000 / 144, rel_tol=1e-9)


def check_laminar_liquid():
    # 32 mu v L / D^2, for 500 cP at 1 ft/s through 1,000 ft of 3 in, in SI.
    exact = 32 * 0.5 * 0.3048 * 304.8 / (3 * 0.0254)**2 / PA_PER_PSI
    result = run("tubing.tubing_pressure", **pipe(
        3, 1000, 1, liquid(60, 500), rate_stb_day(1, 3), 100))
    assert isclose(result.friction_psi, exact, rel_tol=1e-4), (result.friction_psi, exact)
    assert result.bottom_pressure_low_psia == result.bottom_pressure_psia

    # Around centred rods, the printed product of the Fanning factor and the Reynolds number.
    for ratio, printed in CASES["annulus_laminar"]["rows"]:
        gap_ft = 2 * (1 - ratio) / 12
        rate = rate_stb_day(1, 2) * (1 - ratio**2)
        result = run("tubing.tubing_pressure", **pipe(
            2, 1000, 0, liquid(60, 500), rate, 100, rod_in=2 * ratio))
        fanning = result.friction_psi * 144 * 32.174 * gap_ft / (2 * 60 * 1000)
        near(fanning * result.profile[0].reynolds, (printed, CASES["annulus_laminar"]["tolerance"]))


def check_gas_limits():
    """Inside the evidence there is an answer; one step outside any limit there is none."""
    def request(viscosity=2.0, inner=2.441, liquid_velocity=2.0, gas_velocity=5.0):
        return pipe(inner, 1, 1, gassy(viscosity, FT3_PER_BBL * gas_velocity / liquid_velocity),
                    rate_stb_day(liquid_velocity, inner), 1000)

    assert run("tubing.tubing_pressure", **request()).gas_length_ft == 1
    for field, limit, inside, outside in (
            ("liquid_viscosity", 6.557, {"viscosity": 6.55}, {"viscosity": 6.57}),
            ("inner_diameter", 11.7, {"inner": 11.69}, {"inner": 11.71}),
            ("inner_diameter", 1, {"inner": 1.01}, {"inner": 0.99}),
            ("liquid_velocity", 14.3, {"liquid_velocity": 14.29}, {"liquid_velocity": 14.31}),
            ("gas_velocity", 98, {"gas_velocity": 97.9}, {"gas_velocity": 98.1})):
        run("tubing.tubing_pressure", **request(**inside))
        error = refused("tubing.tubing_pressure", **request(**outside))
        assert (error["code"], error["field"], error["context"]["limit"]) == (
            "outside_gas_evidence", field, limit), error
    # A heavy oil with free gas has no answer, and nothing in the request can ask for one.
    heavy = request(viscosity=2000)
    assert refused("tubing.tubing_pressure", **heavy)["code"] == "outside_gas_evidence"
    assert not answer("tubing.tubing_pressure", {**heavy, "outside_gas_evidence": "report"})["ok"]

    slow = run("tubing.tubing_pressure", **request(liquid_velocity=0.6, gas_velocity=3.4))
    assert slow.diagnostics == ("slow_liquid_under_fast_gas",)
    for safe in ({"liquid_velocity": 0.7, "gas_velocity": 3.4},
                 {"liquid_velocity": 0.6, "gas_velocity": 3.2}):
        assert run("tubing.tubing_pressure", **request(**safe)).diagnostics == ()


def constant_pressure(pressure_psia):
    """An inflow that gives up 1e-9 psi for each STB/d."""
    return well.calibrate_inflow(
        [well.WellTest(date=date(2026, 1, 1), liquid_rate_stb_day=1e9, water_cut=0,
                       bottomhole_pressure_psia=pressure_psia - 1)],
        reservoir_pressure_psia=pressure_psia, bubblepoint_pressure_psia=0,
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)


def check_printed_crossings():
    case = CASES["natural_flow"]
    index = case["productivity_index_stb_day_per_psi"]
    # A test above the bubblepoint gives the printed index exactly.
    inflow = run("well.calibrate_inflow", tests=(well.WellTest(
        date=date(2026, 1, 1), liquid_rate_stb_day=200 * index, water_cut=0,
        bottomhole_pressure_psia=case["reservoir_pressure_psia"] - 200),),
        reservoir_pressure_psia=case["reservoir_pressure_psia"],
        bubblepoint_pressure_psia=case["bubblepoint_pressure_psia"],
        reservoir_pressure_uncertainty_psi=0, bottomhole_pressure_uncertainty_psi=0,
        rate_uncertainty_fraction=0)
    near(inflow.max_liquid_rate_stb_day, case["max_rate_stb_day"])
    result = run("tubing.operating_points", inflow=inflow, inflow_to_node_psi=0,
                 outflow=tuple(tubing.OutflowPoint(*row) for row in case["outflow"]),
                 pressure_tolerance_psi=0.01)
    (stable,) = [point for point in result.crossings if point.stability == "stable"]
    near(stable.liquid_rate_stb_day, case["liquid_rate_stb_day"])
    assert result.diagnostics == ()

    case = CASES["pumped_systems"]
    psi_per_m = case["density_kg_per_m3"] * case["gravity_m_per_s2"] / PA_PER_PSI
    bbl_day = 86400 / M3_PER_BBL
    for system in case["systems"]:
        first, last = system["rates_m3_per_s"]
        rates = [first + (last - first) * i / 200 for i in range(201)]
        (rise, loss), (head, slope, curve) = system["system_head"], system["pump_head"]
        outflow = tuple(tubing.OutflowPoint(q * bbl_day, 500 + psi_per_m * (rise + loss * q**2))
                        for q in rates)
        # From the last rate to the first the pump adds more and more.
        pump = tuple(tubing.PumpPoint(added * psi_per_m, q * bbl_day) for q in reversed(rates)
                     if (added := head + slope * q + curve * q**2) >= 0)
        result = run("tubing.operating_points", inflow=constant_pressure(500), outflow=outflow,
                     inflow_to_node_psi=0, pressure_tolerance_psi=0.01, pump=pump)
        (point,) = result.crossings
        near(point.liquid_rate_stb_day / bbl_day, system["rate_m3_per_s"])
        assert point.stability == "stable"


def check_pump_by_hand():
    """The pump input: stock-tank rates, taken as given, with the intake pressure to check them."""
    # Pwf = 2000 - q. The pump gives 600 - dp / 5 bbl/d at the intake, where one stock-tank barrel
    # takes 1.25 bbl, so dp = 3000 - 6.25 q. The tubing needs 2500 + q / 10, intake 300 psi above:
    # 2000 - q - 300 + 3000 - 6.25 q = 2500 + q / 10.
    inflow = well.calibrate_inflow(
        [well.WellTest(date=date(2026, 1, 1), liquid_rate_stb_day=500, water_cut=0.4,
                       bottomhole_pressure_psia=1500)], reservoir_pressure_psia=2000,
        bubblepoint_pressure_psia=0, reservoir_pressure_uncertainty_psi=0,
        bottomhole_pressure_uncertainty_psi=0, rate_uncertainty_fraction=0)
    result = run("tubing.operating_points", inflow=inflow, inflow_to_node_psi=300,
                 outflow=(tubing.OutflowPoint(0, 2500), tubing.OutflowPoint(1000, 2600)),
                 pressure_tolerance_psi=0.01,
                 pump=(tubing.PumpPoint(0, 600 / 1.25), tubing.PumpPoint(3000, 0)))
    (point,) = result.crossings
    rate = 2200 / 7.35
    for computed, by_hand in ((point.liquid_rate_stb_day, rate),
                              (point.oil_rate_stb_day, 0.6 * rate),
                              (point.node_pressure_psia, 1700 - rate),
                              (point.added_pressure_psi, 3000 - 6.25 * rate)):
        assert isclose(computed, by_hand, rel_tol=1e-9), (computed, by_hand)
    assert point.stability == "stable"
    assert result.diagnostics == ("pump_curve_not_corrected",)


def main():
    assert tubing.__stability__ == "stable"
    check_printed_liquid()
    check_laminar_liquid()
    check_gas_limits()
    check_printed_crossings()
    check_pump_by_hand()


if __name__ == "__main__":
    main()
