"""Error of the liquid tubing pressure against measurements, and of its step, on declared cases.

Run against the installed package: ``python evaluation/evaluate_tubing_flow.py``.
The gas traverse is in ``wellkit-preview``: ``preview/evaluation/evaluate_gas_tubing.py``.
"""

import json
from math import exp, log, pi
from pathlib import Path


CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/tubing-flow.json")
                   .read_text(encoding="utf-8"))
M_PER_FT = 0.3048
PA_PER_PSI = 6894.757293168361
FT3_PER_BBL = 5.614583333333333


def area_ft2(inner_in):
    return pi / 4 * (inner_in / 12)**2


def summary(name, errors):
    absolute = [abs(error) for error in errors]
    print(f"  {name:<52} mean {100 * sum(errors) / len(errors):+6.1f} %   mean absolute "
          f"{100 * sum(absolute) / len(errors):5.1f} %   largest {100 * max(absolute):5.1f} %")


def smooth_pipe():
    from wellkit import tubing

    errors = []
    for case in CASES["smooth_pipe"]["surveys"]:
        inner = case["diameter_m"] / M_PER_FT * 12
        velocity = case["velocity_m_per_s"] / M_PER_FT
        fluid = [tubing.FluidPoint(70, p, 1, case["density_kg_per_m3"] / 0.45359237 * M_PER_FT**3,
                                   case["viscosity_pa_s"] * 1000) for p in (1, 1000)]
        result = tubing.tubing_pressure(
            [tubing.Station(0, 0, 70), tubing.Station(10, 0, 70)],
            [tubing.TubingSection(10, inner, 0)], fluid,
            liquid_rate_stb_day=velocity * area_ft2(inner) * 86400 / FT3_PER_BBL,
            wellhead_pressure_psia=100, step_tolerance_psi=1e-6)
        errors.append(result.friction_psi * PA_PER_PSI
                      / (10 * M_PER_FT * case["pressure_drop_pa_per_m"]) - 1)
    print("Turbulent liquid friction")
    summary("18 surveys", errors)
    errors = []
    for ratio, log_reynolds, log_factor in CASES["rough_pipe"]["rows"]:
        inner, viscosity, density = 4.0, 1.0, 62.4
        velocity = 10**log_reynolds * viscosity / (1488.16 * density * inner / 12)
        result = tubing.tubing_pressure(
            [tubing.Station(0, 0, 70), tubing.Station(10, 0, 70)],
            [tubing.TubingSection(10, inner, inner / (2 * ratio))],
            [tubing.FluidPoint(70, p, 1, density, viscosity) for p in (1, 1000)],
            liquid_rate_stb_day=velocity * area_ft2(inner) * 86400 / FT3_PER_BBL,
            wellhead_pressure_psia=100, step_tolerance_psi=1e-6)
        drop = density * velocity**2 * 10 / (2 * 32.174 * inner / 12) / 144
        errors.append(result.friction_psi / drop / (10**log_factor / 100) - 1)
    summary("sand-coated pipe, fully rough, 5", errors)


def heavy_oil_steps():
    """Synthetic heavy oil and diluent, liquid only: the step, and what a rod string adds."""
    from wellkit import tubing

    def viscosity(temperature):
        return exp(log(9000) + (log(700) - log(9000)) * (temperature - 95) / 50)

    fluid = [tubing.FluidPoint(t, p, 1.02, 60.5, viscosity(t)) for t in (95, 145)
             for p in (50, 8000)]
    stations = [tubing.Station(0, 0, 95), tubing.Station(1500, 1500, 113),
                tubing.Station(4500, 3300, 145)]
    # Viscosity is exponential in length on each leg, so the friction has a closed form.
    mean = 0.0
    for top, bottom, length in ((95, 113, 1500), (113, 145, 3000)):
        mean += length * (viscosity(top) - viscosity(bottom)) / log(
            viscosity(top) / viscosity(bottom))
    velocity = 300 * 1.02 * FT3_PER_BBL / 86400 / area_ft2(3.5)
    # 32 mu v L / D^2, with 1 cP = 0.001 Pa s.
    exact = 32 * mean / 1000 * velocity * M_PER_FT**2 / (3.5 * 0.0254)**2 / PA_PER_PSI
    print("Synthetic heavy oil, 300 STB/d, 3.5 in")
    for tolerance in (1.0, 0.01):
        result = tubing.tubing_pressure(
            stations, [tubing.TubingSection(4500, 3.5, 0.002)], fluid, liquid_rate_stb_day=300,
            wellhead_pressure_psia=150, step_tolerance_psi=tolerance)
        actual = abs(result.friction_psi - exact)
        print(f"  tolerance {tolerance:g} psi: friction {result.friction_psi:.3f} psi, reported "
              f"step error {result.step_error_psi:.2g} psi, true error {actual:.2g} psi")
        assert actual <= tolerance
    rods = tubing.tubing_pressure(
        stations, [tubing.TubingSection(4500, 3.5, 0.002, 1.0)], fluid, liquid_rate_stb_day=300,
        wellhead_pressure_psia=150, step_tolerance_psi=0.01)
    print(f"  with a centred rod of 1 in: friction {rods.friction_psi:.1f} psi, "
          f"{rods.friction_psi / exact:.2f} times")


if __name__ == "__main__":
    smooth_pipe()
    heavy_oil_steps()
