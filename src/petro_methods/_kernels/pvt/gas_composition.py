"""Explicit composition and uncorrected Kay mixing; see specs/pvt-gas-composition.md."""
from ..._errors import PetroMethodsError

from dataclasses import dataclass
import math


class GasCompositionInputError(PetroMethodsError):
    """Invalid composition input with stable code and field attributes."""

    def __init__(self, code, field):
        self.code = code
        self.field = field
        super().__init__(f"{code}: {field}")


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
        raise GasCompositionInputError("INVALID_NUMBER", field)
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise GasCompositionInputError("INVALID_NUMBER", field) from None
    if not math.isfinite(value):
        raise GasCompositionInputError("INVALID_NUMBER", field)
    return value


def mix_kay(components, *, fraction_policy: str) -> KayMixture:
    """Return mole-weighted molar mass and uncorrected Kay pseudocriticals.

    All component properties must be supplied in g/mol, absolute psia and °R.
    Fractions are in [0,1]. Mandatory policy: strict retains the inputs if
    abs(sum-1)<=1e-12; normalize explicitly divides every fraction by the sum.
    Neither policy supplies missing components, data or impurity corrections.
    """
    if fraction_policy not in ("strict", "normalize"):
        raise GasCompositionInputError("INVALID_POLICY", "fraction_policy")
    try:
        rows = tuple(components)
    except TypeError:
        raise GasCompositionInputError("INVALID_COMPONENTS", "components") from None
    if not rows:
        raise GasCompositionInputError("EMPTY_COMPOSITION", "components")
    checked = []
    names = set()
    for index, row in enumerate(rows):
        prefix = f"components[{index}]"
        if not isinstance(row, GasComponent):
            raise GasCompositionInputError("INVALID_COMPONENT", prefix)
        if not isinstance(row.name, str) or not row.name or row.name.strip() != row.name:
            raise GasCompositionInputError("INVALID_NAME", prefix+".name")
        if row.name in names:
            raise GasCompositionInputError("DUPLICATE_COMPONENT", prefix+".name")
        names.add(row.name)
        if row.species_class not in ("hydrocarbon", "CO2", "H2S", "N2"):
            raise GasCompositionInputError("UNSUPPORTED_SPECIES_CLASS", prefix+".species_class")
        if row.name in ("CO2", "H2S", "N2") and row.species_class != row.name:
            raise GasCompositionInputError("SPECIES_CLASS_MISMATCH", prefix+".species_class")
        fields = ("mole_fraction", "molar_mass_g_mol", "critical_pressure_psia",
                  "critical_temperature_rankine")
        values = tuple(_number(getattr(row, field), prefix+"."+field) for field in fields)
        fraction, mass, pc, tc = values
        if not 0.0 <= fraction <= 1.0:
            raise GasCompositionInputError("OUTSIDE_DOMAIN", prefix+".mole_fraction")
        for field, value in zip(fields[1:], values[1:]):
            if value <= 0.0:
                raise GasCompositionInputError("OUTSIDE_DOMAIN", prefix+"."+field)
        checked.append(GasComponent(row.name, row.species_class, fraction, mass, pc, tc))
    checked.sort(key=lambda row: row.name)
    total = math.fsum(row.mole_fraction for row in checked)
    if total == 0.0:
        raise GasCompositionInputError("ZERO_TOTAL_FRACTION", "mole_fraction_sum")
    if fraction_policy == "strict" and abs(total-1.0) > 1e-12:
        raise GasCompositionInputError("SUM_NOT_ONE", "mole_fraction_sum")
    used = []
    for row in checked:
        fraction = row.mole_fraction/total if fraction_policy == "normalize" else row.mole_fraction
        if row.mole_fraction > 0.0 and fraction == 0.0:
            raise GasCompositionInputError("UNREPRESENTABLE_FRACTION", row.name+".mole_fraction")
        used.append(GasComponent(row.name, row.species_class, fraction, row.molar_mass_g_mol,
                                 row.critical_pressure_psia, row.critical_temperature_rankine))
    used = tuple(used)

    def weighted(field):
        try:
            result = math.fsum(row.mole_fraction*getattr(row, field) for row in used)
        except OverflowError:
            raise GasCompositionInputError("UNREPRESENTABLE_RESULT", field) from None
        if not math.isfinite(result) or result <= 0.0:
            raise GasCompositionInputError("UNREPRESENTABLE_RESULT", field)
        return result

    groups = {kind: math.fsum(row.mole_fraction for row in used if row.species_class == kind)
              for kind in ("hydrocarbon", "CO2", "H2S", "N2")}
    return KayMixture(used, fraction_policy, total, math.fsum(r.mole_fraction for r in used),
                      weighted("molar_mass_g_mol"), weighted("critical_pressure_psia"),
                      weighted("critical_temperature_rankine"), groups["hydrocarbon"],
                      groups["CO2"], groups["H2S"], groups["N2"])
