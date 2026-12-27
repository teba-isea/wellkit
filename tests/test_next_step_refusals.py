"""A refusal for an extra-heavy oil says what to do next."""
import pytest

from wellkit import WellkitError, fluids, heavy_oil


def test_heavy_oil_without_a_viscosity_points_to_the_measurement():
    with pytest.raises(WellkitError) as error:
        heavy_oil.state(stock_tank_api=8.5, temperature_f=130, solution_gor_scf_stb=80,
                        gas_specific_gravity=0.65, dead_oil_viscosity_cp=None)
    assert error.value.code == "invalid_viscosity"
    assert "viscosity.fit_temperature" in str(error.value) and "measure" in str(error.value)


def test_black_oil_correlations_point_to_heavy_oil():
    with pytest.raises(WellkitError) as error:
        fluids.oil(fluids.BlackOil(temperature_f=130, stock_tank_api=8.5,
                                   gas_specific_gravity=0.65,
                                   solution_gor_at_bubblepoint_scf_stb=80), pressure_psia=900)
    assert error.value.code == "invalid_domain" and "heavy_oil.state" in str(error.value)
