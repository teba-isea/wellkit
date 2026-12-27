"""Gas by gravity below Ppr 0.2 and down to methane, against reference values we did not compute."""
import json
from pathlib import Path

import pytest

from wellkit import WellkitError, fluids

CASES = json.loads((Path(__file__).parents[1] / "specs/cases/pvt-gas-low-pressure.json").read_text())


@pytest.mark.parametrize("case", CASES["reference_states"])
def test_z_against_a_reference_equation_of_state(case):
    state = fluids.gas_from_gravity(**{k: case[k] for k in (
        "gas_specific_gravity", "pressure_psia", "temperature_f")})
    assert state.z_factor == pytest.approx(case["z_reference"], rel=CASES["tolerance_z_relative"])


@pytest.mark.parametrize("case", CASES["nist_methane_150f"])
def test_methane_density_against_nist(case):
    state = fluids.gas_from_gravity(gas_specific_gravity=16.043 / 28.9647,
                                    pressure_psia=case["pressure_psia"], temperature_f=150)
    assert state.density_lbm_ft3 == pytest.approx(
        case["density_lbm_ft3"], rel=CASES["tolerance_nist_density_relative"])


def test_the_law_tends_to_an_ideal_gas():
    state = fluids.gas_from_gravity(gas_specific_gravity=0.7, pressure_psia=1e-3,
                                    temperature_f=100)
    assert state.z_factor == pytest.approx(1.0, abs=1e-5)
    assert state.compressibility_per_psi == pytest.approx(1000.0, rel=1e-5)


@pytest.mark.parametrize("changes, field", [
    ({"pressure_psia": 0}, "pressure_psia"), ({"pressure_psia": -5}, "pressure_psia"),
    ({"gas_specific_gravity": 0.55}, "gas_specific_gravity")])
def test_refusals(changes, field):
    arguments = dict(gas_specific_gravity=0.7, pressure_psia=50, temperature_f=100)
    with pytest.raises(WellkitError) as error:
        fluids.gas_from_gravity(**dict(arguments, **changes))
    assert error.value.field == field
