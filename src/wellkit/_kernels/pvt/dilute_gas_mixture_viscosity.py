"""Binary first-order kinetic viscosity at zero density, explicit pair inputs."""
from ..._errors import _ValueRejection
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite
from ..._validation import _each


class DiluteViscosityError(_ValueRejection):
    """A rejected binary viscosity calculation."""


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


def _number(value, field, *, positive=True):
    if type(value) not in (int, float):
        raise DiluteViscosityError("invalid_number", field, value, "a finite real number")
    try:
        value = float(value)
    except OverflowError as exc:
        raise DiluteViscosityError("invalid_number", field, value, "a finite real number") from exc
    if not isfinite(value):
        raise DiluteViscosityError("invalid_number", field, value, "a finite real number")
    if positive and value <= 0:
        raise DiluteViscosityError("invalid_domain", field, value, "greater than 0")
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
        raise DiluteViscosityError("unsupported_units", "units",
                                   (temperature_unit, molar_mass_unit, viscosity_unit), "K, kg/mol and Pa·s")
    if composition_basis != 'mole_fraction' or regime != 'zero_density_limit':
        raise DiluteViscosityError("unsupported_basis", "composition_basis",
                                   (composition_basis, regime), "mole_fraction and zero_density_limit")
    temperature = _number(temperature_k,'temperature_k')
    interaction = _number(interaction_viscosity_pa_s,'interaction_viscosity_pa_s')
    ratio = _number(cross_section_ratio,'cross_section_ratio')
    try:
        rows = tuple(components)
    except TypeError as exc:
        raise DiluteViscosityError("invalid_iterable", "components", components, "two components") from exc
    if len(rows) != 2:
        raise DiluteViscosityError("binary_required", "components", len(rows), "exactly 2 components")
    def component(row):
        if type(row) is not DiluteComponent:
            raise DiluteViscosityError("invalid_component", "components", row, "a DiluteComponent")
        if type(row.name) is not str or not row.name.strip():
            raise DiluteViscosityError("invalid_name", "name", row.name, "nonempty text")
        x = _number(row.mole_fraction, 'mole_fraction', positive=False)
        if not 0 <= x <= 1:
            raise DiluteViscosityError("invalid_domain", "mole_fraction", x, "from 0 to 1, inclusive")
        mass = _number(row.molar_mass_kg_per_mol, 'molar_mass_kg_per_mol')
        viscosity = _number(row.viscosity_pa_s, 'viscosity_pa_s')
        return DiluteComponent(row.name,x,mass,viscosity)

    clean = _each(rows, 'components', component)
    first, second = clean
    if first.name == second.name:
        raise DiluteViscosityError("duplicate_name", "name", first.name, "distinct component names")
    # No silent normalization or conversion of percent/mass fractions.
    total_fraction = fsum(row.mole_fraction for row in clean)
    if total_fraction != 1.0:
        raise DiluteViscosityError("sum_not_one", "mole_fraction_sum", total_fraction, "exactly 1")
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
            raise DiluteViscosityError("nonpositive_matrix", "determinant", determinant, "greater than 0")
        exact = (x*x*h22+y*y*h11-2*x*y*h12)/determinant
        try:
            viscosity = float(exact)
        except OverflowError as exc:
            raise DiluteViscosityError(
                "numeric_range", "viscosity_pa_s", exact,
                "finite and positive",
            ) from exc
        if not isfinite(viscosity) or viscosity <= 0:
            raise DiluteViscosityError("numeric_range", "viscosity_pa_s", exact, "finite and positive")
    return DiluteViscosity(viscosity,temperature,tuple(clean),interaction,ratio)
