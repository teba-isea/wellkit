"""Explicit composition and uncorrected Kay mixing; see specs/pvt-gas-composition.md."""
from ..._errors import _ValueRejection

from dataclasses import dataclass
import math


class GasCompositionInputError(_ValueRejection):
    """Invalid composition input with stable code and field attributes."""



@dataclass(frozen=True)
class GasComponent:
    name: str
    species_class: str
    mole_fraction: float
    molar_mass_g_mol: float
    critical_pressure_psia: float
    critical_temperature_rankine: float


@dataclass(frozen=True)
class KayMixture:
    used_components: tuple[GasComponent, ...]
    fraction_policy: str
    input_fraction_sum: float
    used_fraction_sum: float
    molar_mass_g_mol: float
    pseudocritical_pressure_psia: float
    pseudocritical_temperature_rankine: float
    hydrocarbon_mole_fraction: float
    co2_mole_fraction: float
    h2s_mole_fraction: float
    n2_mole_fraction: float


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GasCompositionInputError("invalid_number", field, value, 'a finite real number')
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise GasCompositionInputError("invalid_number", field, value, 'a finite real number') from None
    if not math.isfinite(value):
        raise GasCompositionInputError("invalid_number", field, value, 'a finite real number')
    return value


def mix_kay(components, *, fraction_policy: str) -> KayMixture:
    """Return mole-weighted molar mass and uncorrected Kay pseudocriticals.

    All component properties must be supplied in g/mol, absolute psia and °R.
    Fractions are in [0,1]. Mandatory policy: strict retains the inputs if
    abs(sum-1)<=1e-12; normalize explicitly divides every fraction by the sum.
    Neither policy supplies missing components, data or impurity corrections.
    """
    if fraction_policy not in ("strict", "normalize"):
        raise GasCompositionInputError(
            "invalid_policy", "fraction_policy", fraction_policy,
            'strict or normalize',
        )
    try:
        rows = tuple(components)
    except TypeError:
        raise GasCompositionInputError(
            "invalid_components", "components", components,
            'a nonempty iterable of GasComponent',
        ) from None
    if not rows:
        raise GasCompositionInputError(
            "empty_composition", "components", components,
            'a nonempty iterable of GasComponent',
        )
    checked = []
    names = set()
    for index, row in enumerate(rows):
        prefix = f"components[{index}]"
        if not isinstance(row, GasComponent):
            raise GasCompositionInputError("invalid_component", prefix, row, 'a GasComponent')
        if not isinstance(row.name, str) or not row.name or row.name.strip() != row.name:
            raise GasCompositionInputError(
                "invalid_name", prefix+".name", row.name,
                'a nonempty name without surrounding whitespace',
            )
        if row.name in names:
            raise GasCompositionInputError("duplicate_component", prefix+".name", row.name, 'a unique name')
        names.add(row.name)
        if row.species_class not in ("hydrocarbon", "CO2", "H2S", "N2"):
            raise GasCompositionInputError(
                "unsupported_species_class", prefix+".species_class", row.species_class,
                'hydrocarbon, CO2, H2S or N2',
            )
        if row.name in ("CO2", "H2S", "N2") and row.species_class != row.name:
            raise GasCompositionInputError(
                "species_class_mismatch", prefix+".species_class", row.species_class,
                f'the species class {row.name}',
            )
        fields = ("mole_fraction", "molar_mass_g_mol", "critical_pressure_psia",
                  "critical_temperature_rankine")
        values = tuple(_number(getattr(row, field), prefix+"."+field) for field in fields)
        fraction, mass, pc, tc = values
        if not 0.0 <= fraction <= 1.0:
            raise GasCompositionInputError(
                "invalid_domain", prefix+".mole_fraction", fraction,
                'from 0.0 to 1.0, inclusive',
            )
        for field, value in zip(fields[1:], values[1:]):
            if value <= 0.0:
                raise GasCompositionInputError(
                    "invalid_domain", prefix+"."+field, value,
                    'greater than 0.0',
                )
        checked.append(GasComponent(row.name, row.species_class, fraction, mass, pc, tc))
    checked.sort(key=lambda row: row.name)
    total = math.fsum(row.mole_fraction for row in checked)
    if total == 0.0:
        raise GasCompositionInputError(
            "zero_total_fraction", "mole_fraction_sum", total,
            'within 1e-12 of 1 for strict policy and positive for normalization',
        )
    if fraction_policy == "strict" and abs(total-1.0) > 1e-12:
        raise GasCompositionInputError(
            "sum_not_one", "mole_fraction_sum", total,
            'within 1e-12 of 1 for strict policy and positive for normalization',
        )
    used = []
    for row in checked:
        fraction = row.mole_fraction/total if fraction_policy == "normalize" else row.mole_fraction
        if row.mole_fraction > 0.0 and fraction == 0.0:
            raise GasCompositionInputError(
                "unrepresentable_fraction", row.name+".mole_fraction", row.mole_fraction,
                'a representable positive normalized fraction',
            )
        used.append(GasComponent(row.name, row.species_class, fraction, row.molar_mass_g_mol,
                                 row.critical_pressure_psia, row.critical_temperature_rankine))
    used = tuple(used)

    def weighted(field):
        try:
            result = math.fsum(row.mole_fraction*getattr(row, field) for row in used)
        except OverflowError:
            raise GasCompositionInputError(
                "numeric_range", field, tuple(getattr(row, field) for row in used),
                'a representable pseudocritical property',
            ) from None
        if not math.isfinite(result) or result <= 0.0:
            raise GasCompositionInputError("numeric_range", field, result, 'finite and representable')
        return result

    groups = {kind: math.fsum(row.mole_fraction for row in used if row.species_class == kind)
              for kind in ("hydrocarbon", "CO2", "H2S", "N2")}
    return KayMixture(used, fraction_policy, total, math.fsum(r.mole_fraction for r in used),
                      weighted("molar_mass_g_mol"), weighted("critical_pressure_psia"),
                      weighted("critical_temperature_rankine"), groups["hydrocarbon"],
                      groups["CO2"], groups["H2S"], groups["N2"])
