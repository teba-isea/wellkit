"""Compare dead-oil viscosity, viscosity with gas and sour-gas Z with two open libraries.

The three libraries get the same cases as ``evaluate_dead_oil.py`` and ``evaluate_sour_gas.py``.
Wellkit does not depend on the other two, so run it in an environment that has them:

    uv run --with pyrestoolbox==3.10.3 --with bluebonnet==0.2.2 \
        python evaluation/compare_fluids.py

pyResToolbox is GPL-3.0 and is only called here.
"""
import statistics
import warnings

from bluebonnet.fluids import gas as blue_gas, oil as blue_oil
from pyrestoolbox import gas as res_gas, oil as res_oil

import evaluate_dead_oil as dead_oil
import evaluate_sour_gas as sour_gas

warnings.simplefilter("ignore")


def show(name, errors):
    values = [100 * error for error in errors]
    print(f"  {name:34s} n {len(values):4d}  mean {statistics.mean(values):+6.1f}  mean absolute "
          f"{statistics.mean(map(abs, values)):5.1f}  {min(values):+6.1f} to {max(values):+6.1f}")


def blue_viscosity(api, t, gor):
    """Viscosity at its own bubblepoint. The gas gravity, not in the samples, only moves that."""
    bubblepoint = blue_oil.pressure_bubblepoint_Standing(t, api, 0.75, gor)
    return float(blue_oil.viscosity_beggs_robinson(t, bubblepoint, api, 0.75, gor))


def viscosities():
    case = dead_oil.DATA["worked_example"]
    api, t, gor = (case[key] for key in ("stock_tank_api", "temperature_f", "solution_gor_scf_stb"))
    own = [computed for computed, _ in dead_oil.worked_example()]
    # Both take the dead oil from Beggs and Robinson and accept no measured value.
    print("Worked example, dead and at bubblepoint, printed 17.44 and 8.24 cP")
    print(f"  Wellkit {own[0]:.3f} {own[1]:.3f}")
    print(f"  pyResToolbox {float(res_oil.oil_viso(1000, api, t, 1000, 0)):.3f} "
          f"{float(res_oil.oil_viso(1000, api, t, 1000, gor)):.3f}")
    # Its bubblepoint has no value for an oil without gas, so it gives no dead oil.
    print(f"  bluebonnet, at bubblepoint only {blue_viscosity(api, t, gor):.3f}")

    names = ("Wellkit, measured dead oil", "Wellkit, Beggs-Robinson dead oil", "pyResToolbox",
             "bluebonnet")
    for title, wanted in (("up to 20 cP", lambda viscosity: viscosity <= 20),
                          ("above 20 cP", lambda viscosity: viscosity > 20)):
        errors = {name: [] for name in names}
        for _, api, t, viscosity, gor, measured in dead_oil.DATA["samples"]["rows"]:
            state = dead_oil.with_gas(viscosity, gor)
            if state is None or state.bubblepoint_viscosity_cp is None or not wanted(viscosity):
                continue
            correlated = dead_oil.with_gas(dead_oil.dead(api, t), gor)
            values = (state.bubblepoint_viscosity_cp, correlated.bubblepoint_viscosity_cp,
                      float(res_oil.oil_viso(1000, api, t, 1000, gor)),
                      blue_viscosity(api, t, gor))
            for name, value in zip(names, values):
                errors[name].append(value / measured - 1)
        print(f"Viscosity at bubblepoint, dead oil {title}")
        for name in names:
            show(name, errors[name])


def blue_z(row):
    """Sutton with Wichert and Aziz, then Dranchuk and Abou-Kassem.

    Its pseudocritical point agrees with the other two. Its Z does not: version 0.2.2 multiplies
    A1 by A2/Tr in the first coefficient, where the published equation adds them.
    """
    fluid = blue_gas.make_nonhydrocarbon_properties(row["n2"], row["h2s"], row["co2"])
    critical = blue_gas.pseudocritical_point_Sutton(row["gravity"], fluid, "dry gas")
    return float(blue_gas.z_factor_DAK(row["temperature"], row["pressure"], *critical))


def z_factors():
    sets = {"table of Wichert": [row for row in sour_gas.wichert() if not row["shifted"]]}
    sets["  above 30 % H2S"] = [row for row in sets["table of Wichert"] if row["h2s"] > 0.3]
    for other in ("co2", "n2", "h2s"):
        sets[f"methane with {other}"] = sour_gas.binary(other)
    for title, rows in sets.items():
        rows = [row for row in rows if row["state"] is not None]
        print(f"Z, {title}")
        show("Wellkit", [row["error"] / 100 for row in rows])
        for name, value in (
                ("pyResToolbox, DAK with Sutton", lambda row: float(res_gas.gas_z(
                    row["pressure"], row["gravity"], row["temperature"], zmethod="DAK",
                    cmethod="SUT", co2=row["co2"], h2s=row["h2s"], n2=row["n2"]))),
                ("bluebonnet, DAK with Sutton", blue_z)):
            show(name, [value(row) / row["z"] - 1 for row in rows])


if __name__ == "__main__":
    viscosities()
    z_factors()
