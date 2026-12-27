"""Oil, water and gas properties from correlations or composition.

Field units (degF, psia, RB/scf, cP) name every parameter and result, except
Kestin viscosity and the composition functions, which keep their own units and
name them too. Standard conditions of field-unit gas functions default to
14.65 psia and 60 degF, and standard_z_factor to 1.0: the usual convention,
not a measured value.

One exception to degF: ``pseudocritical_temperature_r`` is in degrees Rankine,
as every source prints it. It only forms a ratio of absolute temperatures::

    temperature_reduced = (temperature_f + 459.67) / pseudocritical_temperature_r
"""
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from fractions import Fraction
from math import isfinite
from warnings import warn

from ._errors import _ValueRejection, _number_text
from ._kernels.pvt.dead_oil import dead_oil_viscosity
from ._kernels.pvt.dilute_gas_mixture_viscosity import (
    DiluteComponent, DiluteViscosity, DiluteViscosityError, binary_dilute_viscosity,
    _number as _viscosity_number,
)
from ._kernels.pvt.first_density_gas_viscosity import (
    FirstDensityViscosity, binary_first_density_viscosity,
)
from ._kernels.pvt.gas_composition_eos import PRComponent, PRGasVolume, PRInteraction
from ._kernels.pvt.gas_composition_state import (
    ComponentMolarMass, gas_state_peng_robinson1976,
)
from ._kernels.pvt.gas_gravity import (
    FreeGasVolumeFactor as _FreeGasVolumeFactor, GasGravityInputError, bg_from_z,
    pseudocritical_mccain,
)
from ._kernels.pvt.gas_sour import (
    SourGasInputError, sour_gas_state, viscosity_elsharkawy2006, viscosity_outside, viscosity_unavailable,
)
from ._kernels.pvt.gas_state import GasStateInputError, gas_state_from_gravity
from ._kernels.pvt.gas_z import z_kareem
from ._kernels.pvt.oil_checked_state import _DATA_RANGES, checked_oil_state
from ._kernels.pvt.oil_equilibrium import (
    BlackOil, OilEquilibriumError, black_oil_fluid, bubblepoint_pressure,
)
from ._kernels.pvt.water import solution_gas_mccain, volumetrics_mccain
from ._kernels.pvt.water_effective_state import effective_state
from ._kernels.pvt.water_state import water_viscosity_kestin

from ._renamed import _renamed_arguments, _renamed_attribute
from ._registry import added_later
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._boundary import public as _public

__stability__ = "stable"

__all__ = [
    "BlackOil", "FreeGasVolumeFactor", "OilState",
    "oil", "oil_bubblepoint",
    "oil_dead_viscosity",
    "WaterState", "WaterEquilibrium", "WaterVolumetrics",
    "water", "water_viscosity_kestin",
    "water_saturated_volumetrics_mccain", "water_solution_gas_mccain",
    "GravityGasState", "PseudocriticalProperties", "GasFormationVolumeFactor",
    "gas_from_gravity", "gas_pseudocritical_mccain", "gas_z_kareem", "gas_volume_factor_from_z",
    "SourGasState", "sour_gas",
    "PRComponent", "PRInteraction", "ComponentMolarMass", "PRGasVolume", "CompositionGasState",
    "gas_from_composition",
    "DiluteComponent", "DiluteLimit", "FirstDensity", "DiluteViscosity", "FirstDensityViscosity",
    "binary_gas_viscosity",
]

for _record_type in (BlackOil, PRComponent, PRInteraction, ComponentMolarMass, PRGasVolume,
                     DiluteComponent, DiluteViscosity, FirstDensityViscosity):
    _record_type.__module__ = __name__
del _record_type

# The correlation water() uses for viscosity, and the range in which water()
# applies it. The public function takes a wider one.
_KESTIN = dict(
    viscosity_model="kestin_khalifa_correia_1981",
    viscosity_temperature_range_c=(20.0, 150.0),
    viscosity_pressure_range_mpa=(1.0, 30.0),
    viscosity_molality_range_mol_kg=(0.0, 5.4),
)

_LEE = dict(
    viscosity_model="lee_gonzalez_eakin_1966",
    viscosity_temperature_range_f=(100.0, 340.0),
    viscosity_pressure_range_psia=(100.0, 8000.0),
    viscosity_molar_mass_range_g_mol=(16.6, 22.31),
)


def _lee_reason(outside, *, temperature_f, pressure_psia, molar_mass_g_mol):
    """Say which values are outside the Lee data, or None when none is."""
    parts = []
    for kernel_name in outside:
        name, value, unit, limits = {
            "pressure_psia": (
                "pressure_psia", pressure_psia, "psia", "viscosity_pressure_range_psia"),
            "temperature_rankine": (
                "temperature_f", temperature_f, "degF", "viscosity_temperature_range_f"),
            "molar_mass_g_mol": (
                "molar_mass_g_mol", molar_mass_g_mol, "g/mol",
                "viscosity_molar_mass_range_g_mol"),
        }[kernel_name]
        low, high = _LEE[limits]
        parts.append(f"{name} = {_number_text(value)} {unit} is outside "
                     f"{_number_text(low)} to {_number_text(high)} {unit}")
    if not parts:
        return None
    return f"{_LEE['viscosity_model']}: " + "; ".join(parts)

# Exact offset between degF and degR. A temperature is converted as the decimal
# number that was written (its shortest repr) and rounded once, so 150.1 degF
# gives the same float as 609.77 degR.
_RANKINE_OFFSET = Fraction(45967, 100)


def _exact(value: float) -> Fraction:
    return Fraction(repr(float(value)))


def _to_rankine(value: float) -> float:
    return float(_exact(value) + _RANKINE_OFFSET)


def _to_fahrenheit(value: float) -> float:
    return float(_exact(value) - _RANKINE_OFFSET)


class _FromRankine(float):
    """A degF value that keeps the degR number passed under its old name."""

    rankine: float


def _from_rankine(value):
    # Accept what the validators accept, subclasses such as numpy.float64 included,
    # so that no number in degR is ever read as degF. They reject everything else.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    try:
        rankine = float(value)
    except OverflowError:
        return value
    if not isfinite(rankine):
        return value
    if rankine <= 0:
        return rankine - 459.67
    result = _FromRankine(_to_fahrenheit(rankine))
    result.rankine = rankine
    return result


def _temperature(value, field, error: type[_ValueRejection]) -> tuple[float, float]:
    """Return a temperature as (degF, degR)."""
    if type(value) is _FromRankine:
        return float(value), value.rankine
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise error("invalid_number", field, value, "a finite real number")
    try:
        fahrenheit = float(value)
    except OverflowError:
        raise error("invalid_number", field, value, "a finite real number") from None
    if not isfinite(fahrenheit):
        raise error("invalid_number", field, value, "a finite real number")
    if _exact(fahrenheit) <= -_RANKINE_OFFSET:
        raise error("invalid_domain", field, fahrenheit, "greater than -459.67")
    return fahrenheit, _to_rankine(fahrenheit)


# Kernel field names that differ from the public ones.
_FIELD_NAMES = {
    "gas_specific_gravity_air": "gas_specific_gravity",
    "bg_rb_scf": "formation_volume_factor_rb_scf",
    "bg_rcf_scf": "formation_volume_factor_rcf_scf",
    "bg_m3_m3": "formation_volume_factor_m3_m3",
    "bw_rb_stb": "formation_volume_factor_rb_stb",
    "cg_per_psi": "compressibility_per_psi",
    "cg_per_kpa": "compressibility_per_kpa",
    "bubble_point_psia": "bubblepoint_pressure_psia",
    "above_pb_compressibility_per_psi": "above_bubblepoint_compressibility_per_psi",
    "gas_volume_factor.bg_rb_scf": "gas_volume_factor.formation_volume_factor_rb_scf",
}


@contextmanager
def _public_names(**rankine: tuple[float, str]) -> Iterator[None]:
    """Report kernel rejections with public names, and temperatures in degF.

    ``temperature_rankine=(degF, limits)`` replaces that kernel field.
    """
    try:
        yield
    except _ValueRejection as error:
        field, value, expected, unit = error.field, error.value, error.expected, error.unit
        if field in rankine:
            field = field.replace("_rankine", "_f")
            value, expected = rankine[error.field]
            unit = None
        elif field.startswith("reference."):
            field = "standard." + field.removeprefix("reference.")
        else:
            field = _FIELD_NAMES.get(field, field)
        if field == error.field:
            raise
        raise type(error)(error.code, field, value, expected, unit=unit) from None


@contextmanager
def _finite_ratio() -> Iterator[None]:
    """Report an unrepresentable Bg as the result, not as the kernel's terms."""
    try:
        yield
    except (GasGravityInputError, GasStateInputError) as error:
        if error.code != "numeric_range" or not isinstance(error.value, tuple):
            raise
        raise type(error)(
            error.code, error.field, float("inf"), "a finite Bg", unit=error.unit) from None


@dataclass(frozen=True, kw_only=True)
class FreeGasVolumeFactor:
    """External dry-gas Bg at a liquid row's pressure and temperature.

    Reservoir bbl of the dry gas at (pressure_psia, temperature_f) per scf of the
    same gas at the standard state. Oil and water states check the row and standard.
    """

    formation_volume_factor_rb_scf: float
    pressure_psia: float
    temperature_f: float
    standard_pressure_psia: float = 14.65
    standard_temperature_f: float = 60.0

    bg_rb_scf = _renamed_attribute("bg_rb_scf", "formation_volume_factor_rb_scf")


FreeGasVolumeFactor.__init__ = _renamed_arguments(  # type: ignore[method-assign]
    bg_rb_scf=("formation_volume_factor_rb_scf", None))(FreeGasVolumeFactor.__init__)


@dataclass(frozen=True, kw_only=True)
class GasFormationVolumeFactor:
    """Gas-law Bg with the state, the Z values and the standard conditions used."""

    pressure_psia: float
    temperature_f: float
    z_factor: float
    standard_pressure_psia: float
    standard_temperature_f: float
    standard_z_factor: float
    formation_volume_factor_rcf_scf: float
    formation_volume_factor_rb_scf: float

    bg_rcf_scf = _renamed_attribute("bg_rcf_scf", "formation_volume_factor_rcf_scf")
    bg_rb_scf = _renamed_attribute("bg_rb_scf", "formation_volume_factor_rb_scf")
    standard_temperature_rankine = _renamed_attribute(
        "standard_temperature_rankine", "standard_temperature_f", _to_rankine)


@dataclass(frozen=True, kw_only=True)
class PseudocriticalProperties:
    """Sutton pseudocritical pressure and temperature of a dry hydrocarbon gas."""

    pseudocritical_pressure_psia: float
    pseudocritical_temperature_r: float

    pressure_psia = _renamed_attribute("pressure_psia", "pseudocritical_pressure_psia")
    temperature_rankine = _renamed_attribute("temperature_rankine", "pseudocritical_temperature_r")


@dataclass(frozen=True, kw_only=True)
class GravityGasState:
    """Dry sweet gas state from specific gravity (specs/pvt-gas-state.md)."""

    pressure_psia: float
    temperature_f: float
    gas_specific_gravity: float
    air_molar_mass_g_mol: float
    molar_mass_g_mol: float
    pseudocritical_pressure_psia: float
    pseudocritical_temperature_r: float
    pressure_reduced: float
    temperature_reduced: float
    z_factor: float
    dz_dp_per_psi: float
    formation_volume_factor_rcf_scf: float
    formation_volume_factor_rb_scf: float
    density_lbm_ft3: float
    viscosity_cp: float | None
    compressibility_per_psi: float
    standard_pressure_psia: float
    standard_temperature_f: float
    standard_z_factor: float
    viscosity_model: str
    viscosity_temperature_range_f: tuple[float, float]
    viscosity_pressure_range_psia: tuple[float, float]
    viscosity_molar_mass_range_g_mol: tuple[float, float]
    viscosity_unavailable_reason: str | None

    temperature_rankine = _renamed_attribute("temperature_rankine", "temperature_f", _to_rankine)
    gas_specific_gravity_air = _renamed_attribute("gas_specific_gravity_air", "gas_specific_gravity")
    pseudocritical_temperature_rankine = _renamed_attribute(
        "pseudocritical_temperature_rankine", "pseudocritical_temperature_r")
    bg_rcf_scf = _renamed_attribute("bg_rcf_scf", "formation_volume_factor_rcf_scf")
    bg_rb_scf = _renamed_attribute("bg_rb_scf", "formation_volume_factor_rb_scf")
    density_g_cm3 = _renamed_attribute(
        "density_g_cm3", "density_lbm_ft3", lambda rho: rho * .45359237 / (.3048 ** 3) / 1000)
    cg_per_psi = _renamed_attribute("cg_per_psi", "compressibility_per_psi")
    standard_temperature_rankine = _renamed_attribute(
        "standard_temperature_rankine", "standard_temperature_f", _to_rankine)


_VISCOSITY_NOT_RECORDED = "viscosity was not recorded in this record"


@dataclass(frozen=True, kw_only=True)
class SourGasState:
    """State of a gas with CO2, H2S or N2 (contract pvt-sour-gas/v1).

    The pseudocritical values are those after the Wichert and Aziz adjustment.
    ``hydrocarbon_specific_gravity`` is the gravity left once CO2, H2S and N2 are taken
    out. ``viscosity_cp`` is ``None`` where it was not measured, and
    ``viscosity_unavailable_reason`` says why. ``viscosity_outside_checked_data`` names
    what of a given viscosity lies beyond the gases it was compared with. A record saved
    by 0.9.0 holds no viscosity, and its reason says that it was not recorded.
    """

    pressure_psia: float
    temperature_f: float
    gas_specific_gravity: float
    co2_mole_fraction: float
    h2s_mole_fraction: float
    n2_mole_fraction: float
    hydrocarbon_specific_gravity: float
    molar_mass_g_mol: float
    wichert_aziz_adjustment_r: float
    pseudocritical_pressure_psia: float
    pseudocritical_temperature_r: float
    pressure_reduced: float
    temperature_reduced: float
    z_factor: float
    dz_dp_per_psi: float
    formation_volume_factor_rcf_scf: float
    formation_volume_factor_rb_scf: float
    density_lbm_ft3: float
    compressibility_per_psi: float
    standard_pressure_psia: float
    standard_temperature_f: float
    viscosity_cp: float | None = field(
        default=None, metadata=added_later("0.10.0", old_files_mean=None))
    viscosity_model: str | None = field(
        default=None, metadata=added_later("0.10.0", old_files_mean=None))
    viscosity_unavailable_reason: str | None = field(
        default=_VISCOSITY_NOT_RECORDED,
        metadata=added_later("0.10.0", old_files_mean=_VISCOSITY_NOT_RECORDED))
    viscosity_outside_checked_data: tuple[str, ...] = field(
        default=(), metadata=added_later("0.10.0", old_files_mean=()))


@dataclass(frozen=True, kw_only=True)
class OilState:
    """Black-oil state at one pressure (contract pvt-oil-checked-state/v2).

    A None value has its cause in ``viscosity_unavailable_reason`` or
    ``compressibility_unavailable_reason``. ``outside_data_reasons`` names each
    input beyond the data behind Rs, Bo or compressibility, which are still
    returned, and so applies to the density made from Rs and Bo.
    ``data_ranges`` holds the data of every correlation by name.

    ``density_lbm_ft3`` is the reservoir liquid with its dissolved gas (McCain
    1991, eqs. 7-8). Below Pb it leaves out the free gas, so it is not the
    density of the oil and gas mixture. It carries the errors of Rs and Bo.

    ``diagnostics`` may hold ``viscous_oil_may_read_low``: the dead oil is above 20 cP, and there
    the viscosity with gas was low on all 24 oils with a measured dead viscosity, by 32 % on
    average and up to 69 %. It also marks a correlated dead oil: with that of ``oil`` all 9 read
    low, by 64 % on average; with one from Beggs-Robinson 3 of 4 did and one read 408 % high.
    It is None in a file written before 0.8.0, which did not check it.
    ``extrapolated_bubblepoint``: gas gravity above 0.95 or Rsb above 1425 scf/STB,
    beyond Standing's data; see ``oil`` for the measured error.
    """

    phase: str
    pressure_psia: float
    temperature_f: float
    bubblepoint_pressure_psia: float
    solution_gor_scf_stb: float
    formation_volume_factor_rb_stb: float
    density_lbm_ft3: float
    compressibility_per_psi: float | None
    dead_oil_viscosity_cp: float | None
    bubblepoint_viscosity_cp: float | None
    viscosity_cp: float | None
    solution_gor_derivative_scf_stb_per_psi: float
    formation_volume_factor_derivative_rb_stb_per_psi: float | None
    negative_log_formation_volume_factor_derivative_per_psi: float | None
    compressibility_definition: str | None
    compressibility_branch: str | None
    derivative_side: str
    formation_volume_factor_model: str
    viscosity_model: str
    gas_volume_factor: FreeGasVolumeFactor | None
    above_bubblepoint_compressibility_per_psi: float | None
    outside_data_reasons: tuple[str, ...]
    viscosity_unavailable_reason: str | None
    compressibility_unavailable_reason: str | None
    data_ranges: dict[str, dict[str, tuple[float, float]]]
    standard_pressure_psia: float
    standard_temperature_f: float
    contract: str
    diagnostics: tuple[str, ...] | None = field(
        default=None, metadata=added_later("0.8.0", old_files_mean=None))
    bubblepoint_model: str = field(
        default="standing_1947",
        metadata=added_later("0.9.0", old_files_mean="standing_1947"))

    live_oil_viscosity_cp = _renamed_attribute("live_oil_viscosity_cp", "viscosity_cp")
    negative_log_bo_derivative_per_psi = _renamed_attribute(
        "negative_log_bo_derivative_per_psi",
        "negative_log_formation_volume_factor_derivative_per_psi")


@dataclass(frozen=True, kw_only=True)
class WaterVolumetrics:
    """McCain gas-saturated brine volume factor and densities."""

    formation_volume_factor_rb_stb: float
    density_lbm_ft3: float
    stock_tank_density_lbm_ft3: float
    standard_temperature_f: float
    standard_pressure_psia: float

    bw_rb_stb = _renamed_attribute("bw_rb_stb", "formation_volume_factor_rb_stb")


@dataclass(frozen=True, kw_only=True)
class WaterEquilibrium:
    """Brine volume factor, densities and solution gas at one state."""

    formation_volume_factor_rb_stb: float
    density_lbm_ft3: float
    stock_tank_density_lbm_ft3: float
    solution_gwr_scf_stb: float
    salinity_mg_l: float
    regime: str
    formation_volume_factor_model: str
    standard_temperature_f: float
    standard_pressure_psia: float

    bw_rb_stb = _renamed_attribute("bw_rb_stb", "formation_volume_factor_rb_stb")
    rsw_scf_stb = _renamed_attribute("rsw_scf_stb", "solution_gwr_scf_stb")
    bw_model = _renamed_attribute("bw_model", "formation_volume_factor_model")


@dataclass(frozen=True, kw_only=True)
class WaterState:
    """Checked brine state at one pressure (specs/pvt-water-effective-state.md)."""

    equilibrium: WaterEquilibrium
    liquid_compressibility_per_psi: float
    compressibility_per_psi: float
    compressibility_kind: str
    viscosity_cp: float | None
    nacl_molality: float
    bubblepoint_pressure_psia: float
    gas_volume_factor: FreeGasVolumeFactor | None
    viscosity_basis: str
    viscosity_model: str
    viscosity_temperature_range_c: tuple[float, float]
    viscosity_pressure_range_mpa: tuple[float, float]
    viscosity_molality_range_mol_kg: tuple[float, float]
    viscosity_unavailable_reason: str | None

    bubble_point_psia = _renamed_attribute("bubble_point_psia", "bubblepoint_pressure_psia")


@dataclass(frozen=True, kw_only=True)
class CompositionGasState:
    """Peng-Robinson state at reservoir and standard conditions.

    When the standard conditions have no gas root, ``standard`` and
    ``formation_volume_factor_m3_m3`` are None and
    ``standard_unavailable_reason`` says why.
    """

    reservoir: PRGasVolume
    standard: PRGasVolume | None
    molar_masses: tuple[ComponentMolarMass, ...]
    molar_mass_g_mol: float
    density_kg_m3: float
    formation_volume_factor_m3_m3: float | None
    dz_dp_per_kpa: float
    compressibility_per_kpa: float
    standard_unavailable_reason: str | None

    @property
    def z_factor(self):
        return self.reservoir.z_factor

    @property
    def standard_z_factor(self):
        return None if self.standard is None else self.standard.z_factor

    reference = _renamed_attribute("reference", "standard")
    reference_z_factor = _renamed_attribute("reference_z_factor", "standard_z_factor")
    bg_m3_m3 = _renamed_attribute("bg_m3_m3", "formation_volume_factor_m3_m3")
    cg_per_kpa = _renamed_attribute("cg_per_kpa", "compressibility_per_kpa")


@dataclass(frozen=True, kw_only=True)
class DiluteLimit:
    """Zero-density binary viscosity (Vogel, Bich and Hellmann 2023)."""


@dataclass(frozen=True, kw_only=True)
class FirstDensity:
    """Zero-density viscosity plus the linear first-density correction.

    ``contact_diameters_m`` and ``pure_co_volumes_m3_per_mol`` follow the order
    of ``components``; the co-volume of the unlike pair is given apart.
    """

    contact_diameters_m: tuple[float, float]
    pure_co_volumes_m3_per_mol: tuple[float, float]
    cross_co_volume_m3_per_mol: float
    molar_density_mol_m3: float


def _record(cls, source, **values):
    """Build a public record from a kernel mapping or record, by public field name."""
    old = {new: name for name, new in _FIELD_NAMES.items()}
    for field in fields(cls):
        if field.name not in values:
            name = field.name
            if isinstance(source, dict):
                values[name] = source[name] if name in source else source[old[name]]
            else:
                values[name] = getattr(source, name if hasattr(source, name) else old[name])
    return cls(**values)


def _standard(result):
    conditions = result["standard_conditions"]
    return dict(result, standard_pressure_psia=conditions["pressure_psia"],
                standard_temperature_f=conditions["temperature_f"])


def _free_gas(value):
    """Read the Bg of any public gas record as the kernel row record."""
    if isinstance(value, (FreeGasVolumeFactor, GasFormationVolumeFactor, GravityGasState)):
        return _FreeGasVolumeFactor(
            bg_rb_scf=value.formation_volume_factor_rb_scf,
            pressure_psia=value.pressure_psia, temperature_f=value.temperature_f,
            standard_pressure_psia=value.standard_pressure_psia,
            standard_temperature_f=value.standard_temperature_f)
    return value


def _public_free_gas(record):
    return None if record is None else _record(FreeGasVolumeFactor, record)


def oil_bubblepoint(fluid: BlackOil) -> float:
    """Standing bubblepoint pressure in psia (McCain 1991, eqs. 2-3).

    100-258 degF, 16.5 to under 45 degAPI, gas gravity 0.59-0.95, Rsb 20-1425
    scf/STB, result 130-7000 psia. It is narrower than ``oil``, which takes API to
    57, gas to 1.7 and Rsb to 2200 and marks its answer. A plain
    number cannot carry a mark, so above 258 degF this raises; ``oil`` gives
    ``bubblepoint_pressure_psia`` there, up to 325 degF, and marks it in
    ``outside_data_reasons``.
    """
    temperature = getattr(fluid, "temperature_f", None)
    # A missing or non-finite temperature is left to the common validation.
    if type(temperature) in (int, float) and -1e300 < temperature < 1e300:
        low, high = _DATA_RANGES["standing_1947"]["temperature_f"]
        if not low <= temperature <= high:
            expected = f"from {_number_text(low)} to {_number_text(high)} °F, the data of Standing"
            if temperature > high:
                expected += (". oil() gives bubblepoint_pressure_psia above it, up to 325 °F, "
                             "and marks it in outside_data_reasons")
            raise OilEquilibriumError("invalid_domain", "temperature_f", temperature, expected)
    return bubblepoint_pressure(black_oil_fluid(fluid))


def oil(fluid: BlackOil, *, pressure_psia: float,
        gas_volume_factor: FreeGasVolumeFactor | GasFormationVolumeFactor
        | GravityGasState | None = None,
        above_bubblepoint_compressibility_per_psi: float | None = None,
        dead_oil_viscosity_cp: float | None = None,
        volume_factor_correlation: str | None = None,
        live_viscosity_correlation: str | None = None,
        bubblepoint_pressure_psia: float | None = None,
        bubblepoint_formation_volume_factor_rb_stb: float | None = None,
        above_bubblepoint_viscosity_correlation: str | None = None) -> OilState:
    """Black-oil Pb, Rs, Bo, density, compressibility and viscosity at one pressure.

    100-325 degF, 130-7000 psia and computed Pb, 16.5-57 degAPI, gas gravity
    0.59-1.7 and Rsb 20-2200 scf/STB; standard 14.65 psia and 60 degF.

    Pb and Rs are Standing everywhere (``bubblepoint_model``). Bo at and below Pb
    is Standing when API < 45, gas <= 0.95 and Rsb <= 1425, else Al-Marhoun
    (1992); ``volume_factor_correlation="standing_1947"`` or
    ``"al_marhoun_1992"`` pins one, and ``formation_volume_factor_model`` names
    the one used. The two differ at the edges of that window. Read
    ``outside_data_reasons``. Above gas 0.95 the Standing bubblepoint was about
    20 % off on 106 measured oils, and ``diagnostics`` holds
    ``extrapolated_bubblepoint`` for gas or Rsb beyond Standing's data.
    ``gas_volume_factor`` is only for compressibility below Pb: pass the result of
    ``gas_from_gravity`` or ``gas_volume_factor_from_z`` at the same pressure and
    temperature, or a ``FreeGasVolumeFactor`` with a Bg from elsewhere.
    ``above_bubblepoint_compressibility_per_psi`` holds a measured co constant
    above Pb in place of the Vazquez-Beggs one. ``density_lbm_ft3`` is the oil
    with its dissolved gas, without free gas or water. Viscosity and compressibility are
    None, with a reason, where they alone cannot be given.

    ``dead_oil_viscosity_cp`` replaces the Ng-Egbogah dead oil, also above its
    176 degF. It must be at this ``temperature_f``: nothing can check that.
    Beggs-Robinson and Vazquez-Beggs still apply, each inside its data. From a
    measured dead oil of up to 20 cP the viscosity at the bubblepoint was 6 % low
    on average on 105 oils, with a standard deviation of 41 %. Above 20 cP it was
    low on all 24, and ``diagnostics`` holds ``viscous_oil_may_read_low``.

    ``volume_factor_correlation="mccain_hill_1995"`` takes Bo and density from
    the McCain-Hill oil density. ``live_viscosity_correlation=
    "kartoatmodjo_schmidt_1991"`` replaces Beggs-Robinson at and below Pb. Use it
    with a measured dead oil of up to 22.3 degAPI: with the Ng-Egbogah dead oil it
    was worse. Measured values of this oil tune the state:
    ``bubblepoint_pressure_psia`` replaces Standing's Pb and takes Rs below it from
    Velarde, and ``bubblepoint_formation_volume_factor_rb_stb`` makes Bo at Pb
    that value. See specs/pvt-oil-density.md.

    Above Pb the viscosity is Vazquez-Beggs. More than 2000 psi above Pb, on 36 measured
    heavy oils of 6-21 degAPI and from their measured viscosity at Pb, its mean error was
    23-38 % and it read high; ``diagnostics`` then holds
    ``undersaturated_viscosity_may_read_high`` up to 22.3 degAPI.
    ``above_bubblepoint_viscosity_correlation="bergman_2004"`` erred 5-10 % on the same
    oils. It is answered only from 16.5 to 22.3 degAPI and a viscosity at Pb of 2.1-64 cP,
    where it was tried: no light oil was measured.
    """
    data = black_oil_fluid(fluid)
    with _public_names():
        result = checked_oil_state(
            data, pressure_psia=pressure_psia, gas_volume_factor=_free_gas(gas_volume_factor),
            above_bubblepoint_compressibility_per_psi=above_bubblepoint_compressibility_per_psi,
            dead_oil_viscosity_cp=dead_oil_viscosity_cp,
            volume_factor_correlation=volume_factor_correlation,
            live_viscosity_correlation=live_viscosity_correlation,
            bubblepoint_pressure_psia=bubblepoint_pressure_psia,
            bubblepoint_formation_volume_factor_rb_stb=bubblepoint_formation_volume_factor_rb_stb,
            above_bubblepoint_viscosity_correlation=above_bubblepoint_viscosity_correlation)
    return _record(OilState, _standard(result),
                   gas_volume_factor=_public_free_gas(result["gas_volume_factor"]),
                   negative_log_formation_volume_factor_derivative_per_psi=result[
                       "negative_log_bo_derivative_per_psi"])


def oil_dead_viscosity(*, stock_tank_api: float, temperature_f: float, correlation: str) -> float:
    """Dead-oil viscosity in cP from the correlation you name.

    ``"beggs_robinson_1975"`` is the only one: 70-295 degF and 16-58 degAPI.
    Outside its data it raises. On 138 measured oils of 16.5-45 degAPI the mean
    absolute error was 46 %, from 77 % low to 522 % high. Up to 22.3 degAPI
    it was low on all 29, by 60 % on average; at 131 degF and colder it was
    unreliable in both directions. Prefer a measured value. ``oil`` and
    ``wellkit_preview.fluids.heavy_oil`` accept either one as ``dead_oil_viscosity_cp``.
    """
    return dead_oil_viscosity(correlation, temperature_f=temperature_f,
                              stock_tank_api=stock_tank_api)


# The 0.6.0 name, outside __all__, kept for one version.
@_renamed_arguments(
    above_pb_compressibility_per_psi=("above_bubblepoint_compressibility_per_psi", None))
def oil_equilibrium(fluid: BlackOil, *, pressure_psia: float,
                    above_bubblepoint_compressibility_per_psi: float | None = None) -> OilState:
    """Deprecated: use ``oil``, which takes the same arguments."""
    # Level 3 passes the argument-renaming wrapper and names the caller.
    warn("oil_equilibrium is deprecated and will be removed in the next minor release; use oil",
         DeprecationWarning, stacklevel=3)
    return oil(fluid, pressure_psia=pressure_psia,
               above_bubblepoint_compressibility_per_psi=above_bubblepoint_compressibility_per_psi)


@_renamed_arguments(bubble_point_psia=("bubblepoint_pressure_psia", None))
def water(*, temperature_f: float, pressure_psia: float, salinity_weight_percent: float,
          bubblepoint_pressure_psia: float,
          gas_volume_factor: FreeGasVolumeFactor | GasFormationVolumeFactor
          | GravityGasState | None = None) -> WaterState:
    """McCain/Osif brine state with Kestin viscosity; Bg is required below Pb only.

    200-250 degF; pressure 1000-10000 psia; Pb 1000-5000 psia; 0-26 wt% NaCl
    with at most 200000 mg/L after conversion. ``viscosity_model`` and the
    ``viscosity_*_range_*`` fields name the viscosity correlation and its range.
    Above its 30 MPa (about 4351 psia) ``viscosity_cp`` is None and
    ``viscosity_unavailable_reason`` says why; for example
    ``water(temperature_f=220, pressure_psia=6000, salinity_weight_percent=10,
    bubblepoint_pressure_psia=3000).viscosity_cp`` is None.
    """
    with _public_names():
        result = effective_state(
            temperature_f=temperature_f, pressure_psia=pressure_psia,
            salinity_weight_percent=salinity_weight_percent,
            bubble_point_psia=bubblepoint_pressure_psia,
            salinity_basis="wt_percent_mccain_stock_density",
            viscosity_basis="methane_free_nacl_surrogate",
            gas_volume_factor=_free_gas(gas_volume_factor))
    state = result.equilibrium
    reason = None
    if result.viscosity_cp is None:
        pressure = float(pressure_psia)
        reason = (f"{_KESTIN['viscosity_model']}: pressure_psia = {_number_text(pressure)} psia "
                  "is above its upper limit of 30 MPa (about 4351.13 psia)")
    return _record(WaterState, result, **_KESTIN, viscosity_unavailable_reason=reason,
                   gas_volume_factor=_public_free_gas(_free_gas(gas_volume_factor)),
                   equilibrium=_record(
                       WaterEquilibrium, state, solution_gwr_scf_stb=state.rsw_scf_stb,
                       formation_volume_factor_model=state.bw_model))


def water_saturated_volumetrics_mccain(*, temperature_f: float, pressure_psia: float,
                                       salinity_weight_percent: float) -> WaterVolumetrics:
    """McCain Bw and density of gas-saturated brine (eqs. 49-52)."""
    with _public_names():
        result = volumetrics_mccain(temperature_f=temperature_f, pressure_psia=pressure_psia,
                                    salinity_weight_percent=salinity_weight_percent,
                                    gas_saturated=True)
    return _record(WaterVolumetrics, result)


@_renamed_arguments(bubble_point_psia=("bubblepoint_pressure_psia", None))
def water_solution_gas_mccain(*, temperature_f: float, pressure_psia: float,
                              salinity_weight_percent: float,
                              bubblepoint_pressure_psia: float) -> float:
    """McCain solution gas-water ratio Rsw in scf/STB (eqs. 53-57)."""
    with _public_names():
        return solution_gas_mccain(temperature_f=temperature_f, pressure_psia=pressure_psia,
                                   salinity_weight_percent=salinity_weight_percent,
                                   bubble_point_psia=bubblepoint_pressure_psia)


@_renamed_arguments(
    gas_specific_gravity_air=("gas_specific_gravity", None),
    temperature_rankine=("temperature_f", _from_rankine),
    standard_temperature_rankine=("standard_temperature_f", _from_rankine))
def gas_from_gravity(*, gas_specific_gravity: float, pressure_psia: float,
                     temperature_f: float, standard_z_factor: float = 1.0,
                     air_molar_mass_g_mol: float = 28.9647,
                     standard_pressure_psia: float = 14.65,
                     standard_temperature_f: float = 60.0) -> GravityGasState:
    """Dry sweet gas Z, Bg, density, Lee viscosity and Cg from specific gravity.

    Z, Bg, density and Cg need gravity 0.553-1.68 (0.554 is pure methane), Ppr above 0 to
    15 and Tpr 1.15-3.
    Viscosity also needs the Lee data: 100-340 degF, 100-8000 psia and molar
    mass 16.6-22.31 g/mol. Outside them ``viscosity_cp`` is None and
    ``viscosity_unavailable_reason`` says why; for example
    ``gas_from_gravity(gas_specific_gravity=0.9, pressure_psia=2000,
    temperature_f=200).viscosity_cp`` is None.
    """
    temperature, rankine = _temperature(temperature_f, "temperature_f", GasStateInputError)
    standard, standard_rankine = _temperature(
        standard_temperature_f, "standard_temperature_f", GasStateInputError)
    with _public_names(), _finite_ratio():
        result = gas_state_from_gravity(
            gas_specific_gravity_air=gas_specific_gravity,
            air_molar_mass_g_mol=air_molar_mass_g_mol, pressure_psia=pressure_psia,
            temperature_rankine=rankine, standard_pressure_psia=standard_pressure_psia,
            standard_temperature_rankine=standard_rankine,
            standard_z_factor=standard_z_factor, dry_sweet_hydrocarbon_gas=True)
    return _record(
        GravityGasState, result, temperature_f=temperature, standard_temperature_f=standard,
        **_LEE, viscosity_unavailable_reason=_lee_reason(
            result.viscosity_outside, temperature_f=temperature,
            pressure_psia=result.pressure_psia, molar_mass_g_mol=result.molar_mass_g_mol),
        pseudocritical_temperature_r=result.pseudocritical_temperature_rankine)


def sour_gas(*, gas_specific_gravity: float, co2_mole_fraction: float, h2s_mole_fraction: float,
             n2_mole_fraction: float, pressure_psia: float, temperature_f: float,
             standard_pressure_psia: float = 14.65,
             standard_temperature_f: float = 60.0) -> SourGasState:
    """Z, Bg, density and Cg of a gas with CO2, H2S or N2 from its gravity.

    ``gas_specific_gravity`` is that of the whole gas, with its CO2, H2S and N2. The
    Wichert and Aziz (1972) adjustment is applied to Sutton's pseudocriticals of the
    hydrocarbon part, and Z comes from Kareem et al. (2016).

    It answers inside the measurements only: CO2 to 0.545, H2S to 0.514, both together
    to 0.557, N2 to 0.252, all three to 0.583, 40-300 degF, 154-7026 psia, Tpr 1.15-3 and
    Ppr 0.2-15. With H2S, ``compressibility_per_psi`` rests on only six points, from a doubtful
    set of measurements. Z was 1.3 % off on average over 805 measured points, within 2.9 % on nine
    in ten, and from 22.6 % low to 6.4 % high at worst. The worst points lie at or below
    100 degF. That doubtful set, methane with H2S, is 5.9 % off on average and up to 13 %.
    Density and Bg follow from Z by the gas law and carry its error. Cg was within 3.3 % of
    80 slopes measured on methane with CO2 or N2, and up to 5.6 % high on the six with H2S.

    Viscosity is Elsharkawy (2006), answered only for CO2 and N2 to 0.10 together, without
    H2S, 16.6-22.31 g/mol and 100-340 degF; otherwise it is ``None`` with the reason. On 72
    measured points of methane with 5 or 10 % N2, or 10 % CO2, at 5000-7000 psia it was 3.4 %
    off on average and at worst 9 %. No gas with ethane or heavier was among them. The result does not say whether liquid drops out,
    and does not cover sulphur, corrosion, hydrates or safety. See
    docs/python-api/fluids.md#sour_gas for the errors.
    """
    temperature, rankine = _temperature(temperature_f, "temperature_f", SourGasInputError)
    standard, standard_rankine = _temperature(
        standard_temperature_f, "standard_temperature_f", SourGasInputError)
    with _public_names(temperature_rankine=(temperature, "from 40 to 300, inclusive")), \
            _finite_ratio():
        result = sour_gas_state(
            gas_specific_gravity_air=gas_specific_gravity, co2_mole_fraction=co2_mole_fraction,
            h2s_mole_fraction=h2s_mole_fraction, n2_mole_fraction=n2_mole_fraction,
            air_molar_mass_g_mol=28.9647, pressure_psia=pressure_psia,
            temperature_rankine=rankine, standard_pressure_psia=standard_pressure_psia,
            standard_temperature_rankine=standard_rankine, standard_z_factor=1.0)
    reason = viscosity_unavailable(result, temperature)
    return _record(
        SourGasState, result, temperature_f=temperature,
        viscosity_cp=None if reason else viscosity_elsharkawy2006(result),
        viscosity_model=None if reason else "elsharkawy_2006",
        viscosity_unavailable_reason=reason,
        viscosity_outside_checked_data=() if reason else viscosity_outside(result, temperature),
        standard_pressure_psia=float(standard_pressure_psia), standard_temperature_f=standard,
        pseudocritical_temperature_r=result.pseudocritical_temperature_rankine)


@_renamed_arguments(gas_specific_gravity_air=("gas_specific_gravity", None))
def gas_pseudocritical_mccain(*, gas_specific_gravity: float) -> PseudocriticalProperties:
    """Sutton pseudocritical pressure and temperature as printed by McCain (eqs. 24-25)."""
    with _public_names():
        result = pseudocritical_mccain(gas_specific_gravity_air=gas_specific_gravity,
                                       dry_hydrocarbon_gas=True)
    return PseudocriticalProperties(
        pseudocritical_pressure_psia=result.pressure_psia,
        pseudocritical_temperature_r=result.temperature_rankine)


def gas_z_kareem(*, pressure_reduced: float, temperature_reduced: float) -> float:
    """Kareem, Iwalewa and Al-Marhoun (2016) explicit Z for a dry hydrocarbon gas."""
    return z_kareem(pressure_reduced=pressure_reduced, temperature_reduced=temperature_reduced,
                    dry_hydrocarbon_gas=True)


@_renamed_arguments(
    temperature_rankine=("temperature_f", _from_rankine),
    standard_temperature_rankine=("standard_temperature_f", _from_rankine))
def gas_volume_factor_from_z(*, pressure_psia: float, temperature_f: float,
                             z_factor: float, standard_z_factor: float = 1.0,
                             standard_pressure_psia: float = 14.65,
                             standard_temperature_f: float = 60.0) -> GasFormationVolumeFactor:
    """Gas-law Bg of a dry hydrocarbon gas from Z at the state and at standard conditions.

    Bg = z T Psc / (zsc Tsc p), with absolute pressures and T = degF + 459.67.
    Standard conditions are 14.65 psia and 60 degF unless given. z_factor is
    yours. standard_z_factor is 1.0 unless given: the usual convention, not a
    measured value. The result repeats every value used.
    """
    temperature, rankine = _temperature(temperature_f, "temperature_f", GasGravityInputError)
    standard, standard_rankine = _temperature(
        standard_temperature_f, "standard_temperature_f", GasGravityInputError)
    with _public_names(), _finite_ratio():
        result = bg_from_z(pressure_psia=pressure_psia, temperature_rankine=rankine,
                           z_factor=z_factor, standard_pressure_psia=standard_pressure_psia,
                           standard_temperature_rankine=standard_rankine,
                           standard_z_factor=standard_z_factor, dry_hydrocarbon_gas=True)
    return GasFormationVolumeFactor(
        pressure_psia=float(pressure_psia), temperature_f=temperature, z_factor=float(z_factor),
        standard_pressure_psia=result.standard_pressure_psia, standard_temperature_f=standard,
        standard_z_factor=result.standard_z_factor,
        formation_volume_factor_rcf_scf=result.bg_rcf_scf,
        formation_volume_factor_rb_scf=result.bg_rb_scf)


@_renamed_arguments(
    reference_pressure_kpa=("standard_pressure_kpa", None),
    reference_temperature_k=("standard_temperature_k", None))
def gas_from_composition(components: Iterable[PRComponent], *,
                         interactions: Iterable[PRInteraction],
                         molar_masses: Iterable[ComponentMolarMass], pressure_kpa: float,
                         temperature_k: float, standard_pressure_kpa: float,
                         standard_temperature_k: float) -> CompositionGasState:
    """Peng-Robinson (1976) Z, density, Bg and Cg for a homogeneous gas of known composition.

    You state that the fluid is gas. With three roots above B the largest is
    used only when its Gibbs energy is below that of the smallest at the same
    composition; otherwise the call raises ``gas_root_not_stable``. That is not
    a phase split (flash) or a phase-stability test, and a single root can be
    liquid-like. Every pair needs its ``kij``; none is assumed to be zero.

    Measured error of the density: against 8 published methane binary points
    (N2, CO2 or H2S) with kij = 0, 293-313 K and 3.0-8.0 MPa, it is -6.3 % to
    +4.3 % (mean 3.1 %), and 7 of the 8 exceed the measurement uncertainty. See specs/pvt-gas-composition-evidence.md.
    """
    with _public_names():
        result = gas_state_peng_robinson1976(
            components, interactions=interactions, molar_masses=molar_masses,
            pressure_kpa=pressure_kpa, temperature_k=temperature_k,
            reference_pressure_kpa=standard_pressure_kpa,
            reference_temperature_k=standard_temperature_k,
            gas_phase_assumed=True, reference_gas_phase_assumed=True)
    reason = result.reference_unavailable_reason
    return _record(CompositionGasState, result, standard=result.reference,
                   compressibility_per_kpa=result.cg_per_kpa,
                   standard_unavailable_reason=None if reason is None
                   else reason.replace(": reference.", ": standard."))


def _co_volumes(model: FirstDensity) -> tuple:
    """The kernel's (b11, b22, b12), each checked under its public name."""
    pure = model.pure_co_volumes_m3_per_mol
    if type(pure) not in (list, tuple) or len(pure) != 2:
        raise DiluteViscosityError("invalid_shape", "pure_co_volumes_m3_per_mol", pure,
                                   "exactly 2 positive numbers")
    cross = model.cross_co_volume_m3_per_mol
    for value in pure:
        _viscosity_number(value, "pure_co_volumes_m3_per_mol")
    _viscosity_number(cross, "cross_co_volume_m3_per_mol")
    return (*pure, cross)


def binary_gas_viscosity(components: Iterable[DiluteComponent], *,
                         interaction_viscosity_pa_s: float, cross_section_ratio: float,
                         temperature_k: float,
                         model: DiluteLimit | FirstDensity) -> DiluteViscosity | FirstDensityViscosity:
    """Binary gas viscosity from the transport data of any pair, which you supply.

    The equations (Vogel, Bich and Hellmann 2023) hold for any binary gas; no
    species data is built in. Only CO2/N2 was checked against measurements:
    zero density, and densities up to 670 mol/m3 (253-473 K, up to 2 MPa),
    within 0.43 % with the inputs of Humberg's 2020 thesis. Other pairs are
    unchecked. See specs/pvt-first-density-gas-viscosity.md.
    """
    common = dict(interaction_viscosity_pa_s=interaction_viscosity_pa_s,
                  cross_section_ratio=cross_section_ratio, temperature_k=temperature_k,
                  temperature_unit="K", molar_mass_unit="kg/mol", viscosity_unit="Pa*s",
                  composition_basis="mole_fraction")
    if isinstance(model, DiluteLimit):
        return binary_dilute_viscosity(components, regime="zero_density_limit", **common)
    if isinstance(model, FirstDensity):
        return binary_first_density_viscosity(
            components, contact_diameters_m=model.contact_diameters_m,
            co_volumes_m3_per_mol=_co_volumes(model),
            molar_density_mol_m3=model.molar_density_mol_m3, density_unit="mol/m3",
            diameter_unit="m", co_volume_unit="m3/mol", regime="first_density_expansion",
            **common)
    raise DiluteViscosityError("invalid_model", "model", model, "DiluteLimit or FirstDensity")


_public(__name__)


def __getattr__(name):
    _refuse_removed_attribute(__name__, name)
