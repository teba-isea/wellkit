"""Binary first-order kinetic viscosity at zero density, explicit pair inputs."""
from ..._validation import _iterable
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite


class DiluteViscosityError(PetroMethodsError):
    """Invalid contract/numerical output; .code is stable."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class DiluteComponent:
    name: str
    mole_fraction: float
    molar_mass_kg_per_mol: float
    viscosity_pa_s: float


@dataclass(frozen=True)
class DiluteViscosity:
    viscosity_pa_s: float
    temperature_k: float
    components: tuple[DiluteComponent, DiluteComponent]
    interaction_viscosity_pa_s: float
    cross_section_ratio: float
    regime: str = 'zero_density_limit'


def _number(value, code, *, positive=True):
    if type(value) not in (int, float):
        raise DiluteViscosityError(code)
    try:
        value = float(value)
    except OverflowError as exc:
        raise DiluteViscosityError(code) from exc
    if not isfinite(value) or (positive and value <= 0):
        raise DiluteViscosityError(code)
    return value


def binary_dilute_viscosity(components, *, interaction_viscosity_pa_s,
                           cross_section_ratio, temperature_k, temperature_unit,
                           molar_mass_unit, viscosity_unit, composition_basis,
                           regime) -> DiluteViscosity:
    """Vogel/Bich/Hellmann (2023), equations 13,15,17; no density correction.

    All viscosities and A*12 must be supplied at the declared common temperature
    and zero-density limit. Molar masses replace molecular masses only in ratios.
    This function does not infer species properties, unlike-pair data or phase.
    """
    if (temperature_unit, molar_mass_unit, viscosity_unit) != ('K','kg/mol','Pa*s'):
        raise DiluteViscosityError('unsupported_units')
    if composition_basis != 'mole_fraction' or regime != 'zero_density_limit':
        raise DiluteViscosityError('unsupported_basis')
    temperature = _number(temperature_k,'invalid_temperature')
    interaction = _number(interaction_viscosity_pa_s,'invalid_interaction_viscosity')
    ratio = _number(cross_section_ratio,'invalid_cross_section_ratio')
    rows = tuple(_iterable(components, "components"))
    if len(rows) != 2:
        raise DiluteViscosityError('binary_required')
    clean = []
    for row in rows:
        if type(row) is not DiluteComponent:
            raise DiluteViscosityError('invalid_component')
        if type(row.name) is not str or not row.name.strip():
            raise DiluteViscosityError('invalid_name')
        x = _number(row.mole_fraction,'invalid_fraction',positive=False)
        if not 0 <= x <= 1:
            raise DiluteViscosityError('invalid_fraction')
        mass = _number(row.molar_mass_kg_per_mol,'invalid_molar_mass')
        viscosity = _number(row.viscosity_pa_s,'invalid_viscosity')
        clean.append(DiluteComponent(row.name,x,mass,viscosity))
    first, second = clean
    if first.name == second.name:
        raise DiluteViscosityError('duplicate_name')
    # No silent normalization or conversion of percent/mass fractions.
    if fsum(row.mole_fraction for row in clean) != 1.0:
        raise DiluteViscosityError('fraction_sum')
    if first.mole_fraction == 0:
        viscosity = second.viscosity_pa_s
    elif second.mole_fraction == 0:
        viscosity = first.viscosity_pa_s
    else:
        x, y = Fraction(first.mole_fraction), Fraction(second.mole_fraction)
        m, n = Fraction(first.molar_mass_kg_per_mol), Fraction(second.molar_mass_kg_per_mol)
        u, v = Fraction(first.viscosity_pa_s), Fraction(second.viscosity_pa_s)
        a = Fraction(5,3)/Fraction(ratio)
        c = 2*x*y/Fraction(interaction)*m*n/(m+n)**2
        h11 = x*x/u+c*(a+n/m)
        h22 = y*y/v+c*(a+m/n)
        h12 = -c*(a-1)
        determinant = h11*h22-h12*h12
        # Positive input domain makes H positive definite. Exact rationals avoid
        # cancellation/overflow in the determinant for extreme finite inputs.
        if determinant <= 0:
            raise DiluteViscosityError('nonpositive_matrix')
        exact = (x*x*h22+y*y*h11-2*x*y*h12)/determinant
        try:
            viscosity = float(exact)
        except OverflowError as exc:
            raise DiluteViscosityError('viscosity_range') from exc
        if not isfinite(viscosity) or viscosity <= 0:
            raise DiluteViscosityError('viscosity_range')
    return DiluteViscosity(viscosity,temperature,tuple(clean),interaction,ratio)
