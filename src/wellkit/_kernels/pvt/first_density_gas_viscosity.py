"""Conditional binary first-density viscosity, with explicit external transport."""
from dataclasses import dataclass
from fractions import Fraction as F
from math import isfinite, pi

from .dilute_gas_mixture_viscosity import (
    DiluteComponent, DiluteViscosityError, _number, binary_dilute_viscosity,
)


@dataclass(frozen=True)
class FirstDensityViscosity:
    viscosity_pa_s: float
    zero_density_viscosity_pa_s: float
    first_density_coefficient_pa_s_m3_per_mol: float
    density_correction_pa_s: float
    molar_density_mol_m3: float
    temperature_k: float
    components: tuple[DiluteComponent, DiluteComponent]
    interaction_viscosity_pa_s: float
    cross_section_ratio: float
    contact_diameters_m: tuple[float, float]
    co_volumes_m3_per_mol: tuple[float, float, float]
    regime: str = 'first_density_expansion'


# Just above the densest low-pressure measurement checked, 660.5 (see the specification).
_MAX_MOLAR_DENSITY = 670


def _positive_tuple(values, size, field):
    if type(values) not in (list,tuple) or len(values) != size:
        raise DiluteViscosityError("invalid_shape", field, values, f"exactly {size} positive numbers")
    return tuple(_number(v, field) for v in values)


def _output(value, field):
    try:
        result = float(value)
    except OverflowError as exc:
        raise DiluteViscosityError("numeric_range", field, value, "a representable result") from exc
    if not isfinite(result) or (value and result == 0):
        raise DiluteViscosityError("numeric_range", field, value, "a representable result")
    return result


def binary_first_density_viscosity(components, *, interaction_viscosity_pa_s,
        cross_section_ratio, contact_diameters_m, co_volumes_m3_per_mol,
        molar_density_mol_m3, temperature_k, temperature_unit, molar_mass_unit,
        viscosity_unit, composition_basis, density_unit, diameter_unit,
        co_volume_unit, regime) -> FirstDensityViscosity:
    """Evaluate eta0+eta1*rho_m, not the full nonlinear Enskog determinant.

    Contact diameters (sigma_chi1,sigma_chi2) and thermal co-volumes
    (b11,b22,b12) are external positive data at the same declared temperature.
    Units: m, m3/mol and mol/m3. Accepted density is 0..670 mol/m3, the
    range checked for CO2/N2; it validates no other species or inputs.
    """
    if (density_unit,diameter_unit,co_volume_unit) != ('mol/m3','m','m3/mol'):
        raise DiluteViscosityError("unsupported_units", "units",
                                   (density_unit, diameter_unit, co_volume_unit), "mol/m³, m and m³/mol")
    if regime != 'first_density_expansion':
        raise DiluteViscosityError("unsupported_basis", "regime", regime, "first_density_expansion")
    rho = _number(molar_density_mol_m3, 'molar_density_mol_m3', positive=False)
    if not 0 <= rho <= _MAX_MOLAR_DENSITY:
        raise DiluteViscosityError(
            "invalid_domain", "molar_density_mol_m3", rho,
            f"from 0 to {_MAX_MOLAR_DENSITY}, inclusive",
        )
    sigmas = _positive_tuple(contact_diameters_m,2,'contact_diameters_m')
    volumes = _positive_tuple(co_volumes_m3_per_mol,3,'co_volumes_m3_per_mol')
    dilute = binary_dilute_viscosity(components,
        interaction_viscosity_pa_s=interaction_viscosity_pa_s,
        cross_section_ratio=cross_section_ratio,temperature_k=temperature_k,
        temperature_unit=temperature_unit,molar_mass_unit=molar_mass_unit,
        viscosity_unit=viscosity_unit,composition_basis=composition_basis,
        regime='zero_density_limit')
    rows = dilute.components
    xs = [F(row.mole_fraction) for row in rows]
    masses = [F(row.molar_mass_kg_per_mol) for row in rows]
    mus = [F(row.viscosity_pa_s) for row in rows]
    sigma = list(map(F,sigmas))
    b11,b22,b12 = map(F,volumes)
    b = [[b11,b12],[b12,b22]]
    na = F(602214076000000000000000)
    zeta = {k:F(pi)*na/6*sum(x*s**k for x,s in zip(xs,sigma)) for k in (2,3)}
    chi = [[zeta[3]+3*sigma[i]*sigma[j]/(sigma[i]+sigma[j])*zeta[2]
            for j in range(2)] for i in range(2)]
    yp = [F(4,5)*xs[i]*sum(masses[j]/(masses[i]+masses[j])*xs[j]*b[i][j]
                          for j in range(2)) for i in range(2)]
    a = F(5,3)/F(dilute.cross_section_ratio)
    c = 2*xs[0]*xs[1]/F(dilute.interaction_viscosity_pa_s)*masses[0]*masses[1]/sum(masses)**2
    h11 = xs[0]**2/mus[0]+c*(a+masses[1]/masses[0])
    h22 = xs[1]**2/mus[1]+c*(a+masses[0]/masses[1])
    h12 = -c*(a-1)
    hp11 = xs[0]**2*chi[0][0]/mus[0]+c*chi[0][1]*(a+masses[1]/masses[0])
    hp22 = xs[1]**2*chi[1][1]/mus[1]+c*chi[0][1]*(a+masses[0]/masses[1])
    hp12 = h12*chi[0][1]
    if not xs[0] or not xs[1]:
        i = 0 if xs[0] else 1
        # Continuous pure limit, even though the absent-component H row is zero.
        coefficient = mus[i]*(F(4,5)*b[i][i]-chi[i][i])
    else:
        determinant = h11*h22-h12*h12
        if determinant <= 0:
            raise DiluteViscosityError("nonpositive_matrix", "determinant", determinant, "greater than 0")
        z0 = (h22*xs[0]-h12*xs[1])/determinant
        z1 = (h11*xs[1]-h12*xs[0])/determinant
        # Derivative of y.T H^-1 y at zero density: no finite differences.
        coefficient = 2*(yp[0]*z0+yp[1]*z1)-(hp11*z0*z0+2*hp12*z0*z1+hp22*z1*z1)
    correction = coefficient*F(rho)
    total = F(dilute.viscosity_pa_s)+correction
    if total <= 0:
        raise DiluteViscosityError("nonpositive_viscosity", "viscosity_pa_s", total, "greater than 0")
    return FirstDensityViscosity(_output(total, "viscosity_pa_s"),dilute.viscosity_pa_s,
        _output(coefficient, "first_density_coefficient_pa_s_m3_per_mol"),
        _output(correction, "density_correction_pa_s"),rho,dilute.temperature_k,rows,
        dilute.interaction_viscosity_pa_s,dilute.cross_section_ratio,sigmas,volumes)
