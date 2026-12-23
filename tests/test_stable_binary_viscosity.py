"""Stable binary gas viscosity against measured CO2/N2 viscosities.

Measurements and transport inputs: K. Humberg, doctoral thesis, Ruhr-Universitaet
Bochum, 2020, https://doi.org/10.13154/294-7710, Tables 6.1, 6.2, D.20 and D.22.
Table 6.2 prints nitrogen's a1,1 as -7.83691e-6. With it nitrogen's viscosity
misses the thesis's own data by more than half, so -7.83691e-4 is used: our
inferred correction, not a published erratum.
"""
import json
import subprocess
import sys
from math import exp, pi, sqrt

import pytest

from wellkit import WellkitError, fluids

K_B, N_A = 1.380649e-23, 6.02214076e23
M_N2, M_CO2 = 0.0280134, 0.0440095  # kg/mol


def polynomial_nm(coefficients, t):
    return sum(c * t**i for i, c in enumerate(coefficients)) * 1e-9


def chapman_enskog(molar_mass, sigma, t):
    return 5 / 16 * sqrt(pi * molar_mass / N_A * K_B * t) / (pi * sigma**2)


def co_volume(alpha, beta, gamma, t):  # eq. 6.19, m3/mol
    return (alpha + beta * (1 - gamma / t) * exp(gamma / t)) * 1e-6


def viscosity_upa_s(x_n2, t, density_kg_m3=None):
    sigma_1 = polynomial_nm((0.49920, -7.83691e-4, 1.50479e-6, -1.07591e-9), t)
    sigma_2 = polynomial_nm((0.66723, -1.19586e-3, 1.96931e-6, -1.23188e-9), t)
    pair_sigma = (1 - 2.14700e-2) / 2 * (sigma_1 + sigma_2)
    pair_mass = 2 * M_N2 * M_CO2 / (M_N2 + M_CO2)
    rows = [fluids.DiluteComponent("N2", x_n2, M_N2, chapman_enskog(M_N2, sigma_1, t)),
            fluids.DiluteComponent("CO2", 1 - x_n2, M_CO2, chapman_enskog(M_CO2, sigma_2, t))]
    if density_kg_m3 is None:
        model = fluids.DiluteLimit()
    else:
        b_1 = co_volume(167.42, -123.30, 99.84, t)
        b_2 = co_volume(134.46, -85.08, 330.47, t)
        model = fluids.FirstDensity(
            contact_diameters_m=(polynomial_nm((0.26844, 5.30526e-5, 1.30277e-7), t),
                                 polynomial_nm((1.41158, -4.28246e-3, 4.44845e-6), t)),
            pure_co_volumes_m3_per_mol=(b_1, b_2),
            cross_co_volume_m3_per_mol=(b_1 + b_2) / 2,
            molar_density_mol_m3=density_kg_m3 / (x_n2 * M_N2 + (1 - x_n2) * M_CO2))
    return fluids.binary_gas_viscosity(
        rows, interaction_viscosity_pa_s=chapman_enskog(pair_mass, pair_sigma, t),
        cross_section_ratio=1.1, temperature_k=t, model=model).viscosity_pa_s * 1e6


# Table D.22: zero-density values fitted by the author to each measured isotherm
# (x_N2, T in K, viscosity in uPa s).
ZERO_DENSITY = [
    (0.24788, 298.209, 15.686), (0.24788, 373.248, 19.211), (0.24788, 473.342, 23.522),
    (0.24788, 253.180, 13.455), (0.49962, 298.207, 16.468), (0.49962, 373.246, 19.962),
    (0.49962, 473.323, 24.201), (0.49962, 253.169, 14.210), (0.74981, 298.192, 17.169),
    (0.74981, 473.313, 24.682), (0.74981, 253.165, 14.931)]

# Table D.20: measured points (x_N2, T in K, density in kg/m3 from GERG-2008,
# viscosity in uPa s), 419 to 615 mol/m3.
AT_DENSITY = [
    (0.24788, 298.211, 16.791, 15.849), (0.24788, 473.339, 20.543, 23.816),
    (0.24788, 373.246, 19.789, 19.466), (0.49962, 298.208, 17.925, 16.696),
    (0.49962, 473.322, 18.284, 24.438), (0.74981, 298.204, 19.688, 17.438),
    (0.74981, 473.313, 16.194, 24.886)]


@pytest.mark.parametrize("x_n2, t, printed", ZERO_DENSITY)
def test_published_zero_density_viscosity(x_n2, t, printed):
    # The thesis states 0.13 % as its own largest deviation for this fit.
    assert viscosity_upa_s(x_n2, t) == pytest.approx(printed, rel=1.3e-3)


@pytest.mark.parametrize("x_n2, t, density, printed", AT_DENSITY)
def test_published_viscosity_at_density(x_n2, t, density, printed):
    # Within the stated expanded uncertainties of these points, 0.13 to 0.27 %,
    # widened to 0.35 % for the model.
    assert viscosity_upa_s(x_n2, t, density) == pytest.approx(printed, rel=3.5e-3)


def test_the_density_term_is_needed():
    x_n2, t, _, printed = AT_DENSITY[5]
    assert abs(viscosity_upa_s(x_n2, t) / printed - 1) > 0.015


@pytest.mark.parametrize("change, field, shown", [
    (dict(molar_density_mol_m3=671.0), "molar_density_mol_m3", "671.0 mol/m³. Expected from 0 to 670"),
    (dict(pure_co_volumes_m3_per_mol=(4e-5,)), "pure_co_volumes_m3_per_mol", "exactly 2"),
    (dict(pure_co_volumes_m3_per_mol=(4e-5, -1.0)), "pure_co_volumes_m3_per_mol", "-1.0 m³/mol"),
    (dict(cross_co_volume_m3_per_mol=0), "cross_co_volume_m3_per_mol", "greater than 0"),
])
def test_rejections_name_the_public_field(change, field, shown):
    values = dict(contact_diameters_m=(2e-10, 3e-10), pure_co_volumes_m3_per_mol=(4e-5, 6e-5),
                  cross_co_volume_m3_per_mol=5e-5, molar_density_mol_m3=100.0)
    values.update(change)
    rows = [fluids.DiluteComponent("A", 0.25, 0.02, 1e-5),
            fluids.DiluteComponent("B", 0.75, 0.04, 2e-5)]
    with pytest.raises(WellkitError) as caught:
        fluids.binary_gas_viscosity(rows, interaction_viscosity_pa_s=1.5e-5,
                                    cross_section_ratio=1.0, temperature_k=350.0,
                                    model=fluids.FirstDensity(**values))
    assert caught.value.field == field
    assert shown in str(caught.value)


def test_runs_directly_through_call_and_json_without_experimental_warnings(tmp_path):
    code = """
import json, warnings
from wellkit import ExperimentalWarning, call, dumps, fluids, from_dict, loads, to_dict
warnings.simplefilter("error", ExperimentalWarning)
rows = (fluids.DiluteComponent("A", 0.25, 0.02, 1e-5), fluids.DiluteComponent("B", 0.75, 0.04, 2e-5))
common = dict(interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1.0, temperature_k=350)
for model in (fluids.DiluteLimit(), fluids.FirstDensity(
        contact_diameters_m=(2e-10, 3e-10), pure_co_volumes_m3_per_mol=(4e-5, 6e-5),
        cross_co_volume_m3_per_mol=5e-5, molar_density_mol_m3=100.0)):
    result = fluids.binary_gas_viscosity(rows, **common, model=model)
    for value in (model, result):
        assert loads(dumps(value)) == value
    request = dict(common, components=[to_dict(row) for row in rows], model=to_dict(model))
    response = json.loads(json.dumps(call("fluids.binary_gas_viscosity", request)))
    assert response["ok"], response
    assert from_dict(response["result"]) == result
"""
    result = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
