"""Stable gas by composition: published case and an independent root-stability check.

The oracle works on the dimensional Peng-Robinson isotherm p(v). At fixed
temperature and composition g(gas) - g(liquid) = -integral of (p(v) - p) dv
from the liquid to the gas volume, so no fugacity formula is used.
"""
import json
import subprocess
import sys
from math import log, sqrt

import pytest

from wellkit import WellkitError, fluids

R = 8.31446261815324e-3  # kPa m3/(mol K)

# Chemical Engineering Education 35(2), 2001, pp. 112-113,
# https://journals.flvc.org/cee/article/view/122983/121996
BUTANES = (("nC4", 0.3563, 425.1, 3796.0, 0.200, 58.122),
           ("nC5", 0.6437, 469.7, 3370.0, 0.252, 72.149))


def inputs(rows):
    components = [fluids.PRComponent(n, "hydrocarbon", y, tc, pc, w, "CEE 2001")
                  for n, y, tc, pc, w, _ in rows]
    names = [row[0] for row in rows]
    return dict(
        components=components,
        interactions=[fluids.PRInteraction(a, b, 0.0, "CEE 2001")
                      for i, a in enumerate(names) for b in names[i + 1:]],
        molar_masses=[fluids.ComponentMolarMass(row[0], row[5], "IUPAC") for row in rows])


def solve(rows, pressure_kpa, temperature_k, standard_pressure_kpa=101.325,
          standard_temperature_k=390.0):
    values = inputs(rows)
    return fluids.gas_from_composition(
        values.pop("components"), **values, pressure_kpa=pressure_kpa,
        temperature_k=temperature_k, standard_pressure_kpa=standard_pressure_kpa,
        standard_temperature_k=standard_temperature_k)


def isotherm(rows, temperature):
    """Dimensional a, b and p(v) with the constants the specification states."""
    roots, covolume = [], 0.0
    for _, y, tc, pc, w, _ in rows:
        kappa = 0.37464 + 1.54226 * w - 0.26992 * w * w
        alpha = (1 + kappa * (1 - sqrt(temperature / tc))) ** 2
        roots.append(y * sqrt(0.45724 * (R * tc) ** 2 * alpha / pc))
        covolume += y * 0.07780 * R * tc / pc
    a, b = sum(roots) ** 2, covolume

    def pressure(v):
        return R * temperature / (v - b) - a / (v * v + 2 * b * v - b * b)

    return a, b, pressure


def volumes(rows, pressure_kpa, temperature_k):
    _, b, p = isotherm(rows, temperature_k)
    # p(b+) is huge and p(v) tends to zero, so scan v - b geometrically.
    grid = [b + b * 1e-6 * 1.002 ** i for i in range(12000)]
    found = []
    for low, high in zip(grid, grid[1:]):
        if (p(low) - pressure_kpa) * (p(high) - pressure_kpa) < 0:
            for _ in range(60):
                mid = (low + high) / 2
                if (p(low) - pressure_kpa) * (p(mid) - pressure_kpa) <= 0:
                    high = mid
                else:
                    low = mid
            found.append(low)
    return found


def gas_minus_liquid(rows, pressure_kpa, temperature_k, liquid, gas, steps=4000):
    """Simpson quadrature of -(p(v) - p) dv in ln v."""
    _, _, p = isotherm(rows, temperature_k)
    step = log(gas / liquid) / steps
    total = 0.0
    for i in range(steps + 1):
        v = liquid * (gas / liquid) ** (i / steps)
        weight = 1 if i in (0, steps) else 4 if i % 2 else 2
        total += weight * (p(v) - pressure_kpa) * v
    return -total * step / 3


def test_published_three_root_case_is_solved_on_the_gas_root():
    state = solve(BUTANES, 1100.0, 390.0)
    # Printed Z 0.779438 and v 2297.54 cm3/mol. The page's printed mixture a
    # (20631852) is 0.04 % below the value from its own two pure a values
    # (20640549), which explains 0.02 % in Z.
    assert state.z_factor == pytest.approx(0.779438, rel=3e-4)
    assert state.reservoir.molar_volume_m3_mol * 1e6 == pytest.approx(2297.54, rel=3e-4)
    assert state.reservoir.root_policy == "stable_gas_root"
    found = volumes(BUTANES, 1100.0, 390.0)
    assert len(found) == 3
    assert state.reservoir.molar_volume_m3_mol == pytest.approx(found[-1], rel=1e-9)


def test_the_choice_matches_the_equal_area_integral():
    accepted = refused = 0
    for temperature in (330.0, 360.0, 390.0, 420.0):
        for pressure in range(100, 3001, 100):
            found = volumes(BUTANES, pressure, temperature)
            if len(found) != 3:
                continue
            difference = gas_minus_liquid(
                BUTANES, pressure, temperature, found[0], found[-1])
            try:
                state = solve(BUTANES, float(pressure), temperature,
                              standard_temperature_k=450.0)
            except WellkitError as error:
                assert error.code == "gas_root_not_stable"
                assert difference > 0, (temperature, pressure)
                refused += 1
            else:
                assert difference < 0, (temperature, pressure)
                assert state.reservoir.molar_volume_m3_mol == pytest.approx(found[-1], rel=1e-9)
                accepted += 1
    assert accepted > 10 and refused > 10


def test_unstable_gas_root_says_so_and_that_it_is_not_a_flash():
    with pytest.raises(WellkitError) as caught:
        solve(BUTANES, 1500.0, 390.0)
    assert (caught.value.code, caught.value.field) == ("gas_root_not_stable", "reservoir.root")
    assert "gas root is not the stable one" in str(caught.value)
    assert "not a phase split (flash)" in str(caught.value)


def test_a_single_root_is_returned_even_when_it_is_liquid_like():
    state = solve(BUTANES, 2000.0, 390.0)
    assert state.reservoir.root_policy == "unique_real_root"
    assert state.z_factor < 0.1


def test_standard_conditions_without_a_gas_root_keep_the_reservoir_state():
    state = solve(BUTANES, 1100.0, 390.0, standard_temperature_k=288.15)
    assert state.z_factor == solve(BUTANES, 1100.0, 390.0).z_factor
    assert state.standard is None and state.standard_z_factor is None
    assert state.formation_volume_factor_m3_m3 is None
    assert state.density_kg_m3 > 0 and state.compressibility_per_kpa > 0
    assert state.standard_unavailable_reason.startswith("gas_root_not_stable: standard.root = ")
    assert solve(BUTANES, 1100.0, 390.0).standard_unavailable_reason is None


def test_every_pair_needs_its_interaction_and_the_missing_one_is_named():
    values = inputs(BUTANES)
    values["interactions"] = []
    with pytest.raises(WellkitError, match="missing kij for nC4/nC5") as caught:
        fluids.gas_from_composition(
            values.pop("components"), **values, pressure_kpa=500.0, temperature_k=390.0,
            standard_pressure_kpa=101.325, standard_temperature_k=390.0)
    assert caught.value.code == "missing_pair"


@pytest.mark.parametrize("change, code, field, shown", [
    (dict(y=0.36), "sum_not_one", "reservoir.mole_fraction", "mole_fraction = 1.0037"),
    (dict(y=1.2), "invalid_domain", "reservoir.nC4.mole_fraction", "nC4.mole_fraction = 1.2"),
    (dict(tc=-1.0), "invalid_domain", "reservoir.nC4.critical_temperature_k", "= -1.0 K"),
    (dict(pc=0.0), "invalid_domain", "reservoir.nC4.critical_pressure_kpa", "= 0.0 kPa"),
    (dict(y=10**5000), "invalid_number", "reservoir.mole_fraction", "bit integer"),
])
def test_rejections_name_field_value_unit_and_limit(change, code, field, shown):
    name, y, tc, pc, w, mass = BUTANES[0]
    first = (name, change.get("y", y), change.get("tc", tc), change.get("pc", pc), w, mass)
    with pytest.raises(WellkitError) as caught:
        solve((first, BUTANES[1]), 500.0, 390.0)
    assert (caught.value.code, caught.value.field) == (code, field)
    assert shown in str(caught.value)


@pytest.mark.parametrize("field, pressure, temperature", [
    ("reservoir.pressure_kpa", 0.0, 390.0), ("reservoir.temperature_k", 500.0, -5.0)])
def test_state_rejections_name_the_argument(field, pressure, temperature):
    with pytest.raises(WellkitError) as caught:
        solve(BUTANES, pressure, temperature)
    assert caught.value.field == field


def test_runs_directly_through_call_and_json_without_experimental_warnings(tmp_path):
    code = """
import json, warnings
from wellkit import ExperimentalWarning, call, dumps, fluids, from_dict, loads, to_dict
warnings.simplefilter("error", ExperimentalWarning)
components = [fluids.PRComponent("C1", "hydrocarbon", 1.0, 190.564, 4599.2, 0.01142, "s")]
masses = [fluids.ComponentMolarMass("C1", 16.0428, "s")]
rest = dict(pressure_kpa=5000.0, temperature_k=320.0, standard_pressure_kpa=101.325,
            standard_temperature_k=288.15)
state = fluids.gas_from_composition(components, interactions=[], molar_masses=masses, **rest)
assert loads(dumps(state)) == state
request = dict(rest, components=[to_dict(c) for c in components], interactions=[],
               molar_masses=[to_dict(m) for m in masses])
response = json.loads(json.dumps(call("fluids.gas_from_composition", request)))
assert response["ok"], response
assert from_dict(response["result"]) == state
"""
    result = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
