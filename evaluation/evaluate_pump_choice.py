"""Check ``wellkit.pump_choice`` against its own arithmetic and the handbook well."""
import json
from math import isclose, pi
from pathlib import Path

from wellkit import pump_choice, tubing

BOOK = json.loads((Path(__file__).parents[1] / "specs/cases/pump-choice.json").read_text())[
    "handbook"]
BBL, FT, IN, PSI = 0.158987294928, 0.3048, 0.0254, 6894.757293168361
NM_PER_LBF_FT, LB_FT3 = 1.3558179483314004, 16.01846337396014


def discharge_pressure_kpa() -> float:
    """The printed well: liquid column and friction past the rod body and the couplings."""
    body, end = BOOK["rod_body_length_m"], BOOK["rod_body_length_m"] + BOOK["coupling_length_m"]
    psia = BOOK["flowline_pressure_kpa"] * 1000 / PSI
    inner = BOOK["tubing_inner_diameter_mm"] / 1000 / IN
    result = tubing.tubing_pressure(
        (tubing.Station(0, 0, 140), tubing.Station(end / FT, end / FT, 140)),
        tuple(tubing.TubingSection(bottom / FT, inner, 0.0018, rod_diameter_in=rod / 1000 / IN)
              for bottom, rod in ((body, BOOK["rod_diameter_mm"]),
                                  (end, BOOK["coupling_diameter_mm"]))),
        tuple(tubing.FluidPoint(140, pressure, 1.0, BOOK["density_kg_per_m3"] / LB_FT3,
                                BOOK["viscosity_cp"]) for pressure in (psia / 2, 4000)),
        liquid_rate_stb_day=BOOK["rate_m3_per_d"] / BBL, wellhead_pressure_psia=psia,
        step_tolerance_psi=0.01)
    return result.bottom_pressure_psia * PSI / 1000


def grid_gap() -> float:
    worst = 0.0
    for displacement in (0.5, 2.0, 7.0):
        for rate in (50, 600, 2000):
            for efficiency in (0.3, 0.7, 1.0):
                for difference in (0, 800, 2500):
                    fit = pump_choice.check_pumps(
                        (pump_choice.PumpOption("p", displacement, 2000, 300, 1000),),
                        intake_rate_with_diluent_bbl_day=rate, intake_pressure_psia=200,
                        discharge_pressure_psia=200 + difference,
                        efficiency_range=(efficiency, efficiency),
                        friction_share_of_rated_torque=0.2).pumps[0]
                    per_psi = displacement * BBL / 1440 * PSI / (2 * pi) / NM_PER_LBF_FT
                    for found, expected in (
                            (fit.speed_low_rpm, rate / displacement / efficiency),
                            (fit.pump_torque_lbf_ft, per_psi * (difference + 0.2 * 2000))):
                        worst = max(worst, abs(found / expected - 1))
    return worst


if __name__ == "__main__":
    pressure, gap = discharge_pressure_kpa(), grid_gap()
    printed = BOOK["discharge_pressure_kpa"]
    print(f"discharge {pressure:.0f} kPa against {printed} printed; grid gap {gap:.1e}")
    assert isclose(pressure, printed, rel_tol=0.01) and gap < 1e-12
