"""Check wellkit.waterflood against a numerical flood and against measured core floods.

Run against the installed package: ``python evaluation/evaluate_linear_waterflood.py``.
The numerical flood moves water through cells with its own arithmetic and no tangent.
"""
import json
from pathlib import Path
import warnings

from wellkit import ExperimentalWarning

warnings.filterwarnings("ignore", category=ExperimentalWarning)
from wellkit.waterflood import RelativePermeabilityPoint, linear_waterflood  # noqa: E402

CASES = json.loads((Path(__file__).resolve().parents[1]
                    / "specs/cases/linear-waterflood.json").read_text(encoding="utf-8"))


def flood(table, initial, oil_cp, water_cp, volumes, *, errors=(0.0, 0.0, 0.0),
          source="measured", oil_factor=1.0, water_factor=1.0):
    return linear_waterflood(
        tuple(RelativePermeabilityPoint(*row) for row in table),
        relative_permeability_source=source, initial_water_saturation=initial,
        free_gas_saturation=0.0, oil_viscosity_cp=oil_cp, water_viscosity_cp=water_cp,
        oil_volume_factor_bbl_per_stb=oil_factor, water_volume_factor_bbl_per_stb=water_factor,
        oil_viscosity_relative_error=errors[0], water_viscosity_relative_error=errors[1],
        relative_permeability_ratio_relative_error=errors[2], pore_volumes_injected=volumes)


def power_law(rows, *, connate_water, residual_oil, oil_end_point, water_end_point, exponent):
    span = 1 - connate_water - residual_oil
    return [(connate_water + span * i / rows, water_end_point * (i / rows) ** exponent,
             oil_end_point * (1 - i / rows) ** exponent) for i in range(rows + 1)]


def numerical_flood(fractional_flow, initial, volumes, cells, steps_per_volume):
    """Oil recovered, in pore volumes, by explicit upstream finite volumes."""
    saturation = [initial] * cells
    step, recovered, results, done = 1 / steps_per_volume, 0.0, [], 0
    for volume in volumes:
        while done < round(volume * steps_per_volume):
            entering = 1.0
            for cell in range(cells):
                leaving = fractional_flow(saturation[cell])
                saturation[cell] += step * cells * (entering - leaving)
                entering = leaving
            recovered += step * (1 - entering)
            done += 1
        results.append(recovered)
    return results


def numerical_check():
    """Largest difference in recovery on a smooth curve, for two grids."""
    law = CASES["oilany"]["power_law"]
    table = power_law(1000, **law)
    connate, span = law["connate_water"], 1 - law["connate_water"] - law["residual_oil"]
    volumes = (0.15, 0.3, 0.5, 1.0)
    rows = []
    for oil_cp in (2.0, 20.0):
        def fractional_flow(saturation, oil_cp=oil_cp):
            x = min(max((saturation - connate) / span, 0.0), 1.0)
            water, oil = law["water_end_point"] * x * x / 0.5, law["oil_end_point"] * (1 - x) ** 2
            return water / (water + oil / oil_cp)
        theory = [point.oil_recovered_pore_volumes.value
                  for point in flood(table, connate, oil_cp, 0.5, volumes).points]
        errors = []
        for cells in (50, 200):
            numbers = numerical_flood(fractional_flow, connate, volumes, cells, cells * 8)
            errors.append(max(abs(a - b) for a, b in zip(theory, numbers)))
        rows.append((oil_cp, *errors))
    return rows


def hot_floods():
    """Predict the hot floods with curves from the cold flood of the same core."""
    data = CASES["stanford"]
    for case in data["hot_floods"]:
        table = data["curves"][case["curves"]]
        volumes = tuple(volume for volume, _ in case["after"])
        result = flood(table, table[0][0], case["viscosity_ratio"], 1.0, volumes)
        after = [point.oil_recovered_pore_volumes.value / measured - 1
                 for point, (_, measured) in zip(result.points, case["after"])]
        yield (case["run"], result.breakthrough_pore_volumes.value, case["breakthrough"],
               min(after), max(after), result)


def main():
    print("Numerical flood, largest recovery difference in pore volumes")
    for oil_cp, coarse, fine in numerical_check():
        print(f"  oil {oil_cp:g} cP: 50 cells {coarse:.4f}, 200 cells {fine:.4f}")
    print("Stanford floods, breakthrough in pore volumes")
    for run, ratio, measured, inferred in CASES["stanford"]["breakthrough"]:
        print(f"  {run}: viscosity ratio {ratio:g}, measured {measured}, theory {inferred}, "
              f"theory over measured {inferred / measured:.2f}")
    print("Hot floods from curves of the cold flood")
    for run, predicted, measured, low, high, result in hot_floods():
        print(f"  {run}: breakthrough {predicted:.3f} against {measured} "
              f"({predicted / measured - 1:+.1%}); later recovery {low:+.1%} to {high:+.1%}; "
              f"front ratio {result.front_mobility_ratio.value:.2f}, {result.recovery_reading}")


if __name__ == "__main__":
    main()
