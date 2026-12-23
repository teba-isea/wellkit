"""Oil, water and gas properties from correlations or composition."""
from dataclasses import dataclass, fields

from ._kernels.pvt.dilute_gas_mixture_viscosity import (
    DiluteComponent, DiluteViscosity, DiluteViscosityError, binary_dilute_viscosity,
)
from ._kernels.pvt.first_density_gas_viscosity import (
    FirstDensityViscosity, binary_first_density_viscosity,
)
from ._kernels.pvt.gas_composition_eos import PRComponent, PRGasVolume, PRInteraction
from ._kernels.pvt.gas_composition_state import (
    ComponentMolarMass, CompositionGasState, gas_state_peng_robinson1976,
)
from ._kernels.pvt.gas_gravity import (
    FreeGasVolumeFactor, GasFormationVolumeFactor, PseudocriticalProperties,
    bg_from_z, pseudocritical_mccain,
)
from ._kernels.pvt.gas_state import GravityGasState, gas_state_from_gravity
from ._kernels.pvt.gas_z import z_kareem
from ._kernels.pvt.oil_checked_state import checked_oil_state
from ._kernels.pvt.oil_equilibrium import (
    BlackOil, black_oil_fluid, bubblepoint_pressure, oil_equilibrium as _oil_equilibrium, oil_phase,
)
from ._kernels.pvt.water import (
    WaterVolumetrics, solution_gas_mccain, viscosity_mccain, volumetrics_mccain,
)
from ._kernels.pvt.water_effective_state import WaterState, effective_state
from ._kernels.pvt.water_equilibrium import WaterEquilibrium
from ._kernels.pvt.water_state import viscosity_kestin

from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = [
    "BlackOil", "FreeGasVolumeFactor", "OilState", "OilEquilibrium",
    "oil", "oil_bubblepoint", "oil_equilibrium",
    "WaterState", "WaterEquilibrium", "WaterVolumetrics",
    "water", "water_viscosity_mccain", "water_viscosity_kestin",
    "water_saturated_volumetrics_mccain", "water_solution_gas_mccain",
    "GravityGasState", "PseudocriticalProperties", "GasFormationVolumeFactor",
    "gas_from_gravity", "gas_pseudocritical_mccain", "gas_z_kareem", "gas_volume_factor_from_z",
    "PRComponent", "PRInteraction", "ComponentMolarMass", "PRGasVolume", "CompositionGasState",
    "gas_from_composition",
    "DiluteComponent", "DiluteLimit", "FirstDensity", "DiluteViscosity", "FirstDensityViscosity",
    "binary_gas_viscosity",
]

BlackOil.__module__ = __name__


@dataclass(frozen=True, kw_only=True)
class OilState:
    """Checked black-oil state at one pressure (contract pvt-oil-checked-state/v1)."""

    phase: str
    pressure_psia: float
    temperature_f: float
    bubblepoint_pressure_psia: float
    solution_gor_scf_stb: float
    formation_volume_factor_rb_stb: float
    compressibility_per_psi: float
    dead_oil_viscosity_cp: float
    bubblepoint_viscosity_cp: float
    live_oil_viscosity_cp: float
    solution_gor_derivative_scf_stb_per_psi: float
    formation_volume_factor_derivative_rb_stb_per_psi: float
    negative_log_bo_derivative_per_psi: float
    compressibility_definition: str
    compressibility_branch: str
    derivative_side: str
    formation_volume_factor_model: str
    viscosity_model: str
    gas_volume_factor: FreeGasVolumeFactor | None
    standard_pressure_psia: float
    standard_temperature_f: float
    contract: str


@dataclass(frozen=True, kw_only=True)
class OilEquilibrium:
    """Standing Pb, Rs and Bo, with a caller-supplied constant co above Pb."""

    phase: str
    pressure_psia: float
    temperature_f: float
    bubblepoint_pressure_psia: float
    solution_gor_scf_stb: float
    formation_volume_factor_rb_stb: float
    above_pb_compressibility_per_psi: float | None
    correlation: str
    standard_pressure_psia: float
    standard_temperature_f: float


@dataclass(frozen=True, kw_only=True)
class DiluteLimit:
    """Zero-density binary viscosity (Vogel, Bich and Hellmann 2023)."""


@dataclass(frozen=True, kw_only=True)
class FirstDensity:
    """Zero-density viscosity plus the linear first-density correction."""

    contact_diameters_m: tuple[float, float]
    co_volumes_m3_per_mol: tuple[float, float, float]
    molar_density_mol_m3: float


def _record(cls, values):
    return cls(**{field.name: values[field.name] for field in fields(cls)})


def _standard(result):
    conditions = result["standard_conditions"]
    return dict(result, standard_pressure_psia=conditions["pressure_psia"],
                standard_temperature_f=conditions["temperature_f"])


def oil_bubblepoint(fluid: BlackOil) -> float:
    """Standing bubblepoint pressure in psia (McCain 1991, eqs. 2-3)."""
    return bubblepoint_pressure(black_oil_fluid(fluid))


def oil(fluid: BlackOil, *, pressure_psia: float,
        gas_volume_factor: FreeGasVolumeFactor | None = None) -> OilState:
    """Checked black-oil Rs, Bo, co and viscosities; Bg is required below Pb only."""
    data = black_oil_fluid(fluid)
    result = checked_oil_state(data, pressure_psia=pressure_psia,
                               phase=oil_phase(data, pressure_psia),
                               gas_volume_factor=gas_volume_factor)
    return _record(OilState, _standard(result))


def oil_equilibrium(fluid: BlackOil, *, pressure_psia: float,
                    above_pb_compressibility_per_psi: float | None = None) -> OilEquilibrium:
    """Standing Rs and Bo over 100-325 degF; co is required above Pb only."""
    data = black_oil_fluid(fluid)
    result = _oil_equilibrium(data, pressure_psia=pressure_psia,
                              phase=oil_phase(data, pressure_psia),
                              above_pb_compressibility_per_psi=above_pb_compressibility_per_psi)
    return _record(OilEquilibrium, dict(
        _standard(result), above_pb_compressibility_per_psi=(
            None if result["compressibility_source"] is None else float(above_pb_compressibility_per_psi))))


def water(*, temperature_f: float, pressure_psia: float, salinity_weight_percent: float,
          bubble_point_psia: float,
          gas_volume_factor: FreeGasVolumeFactor | None = None) -> WaterState:
    """McCain/Osif brine state with Kestin viscosity; Bg is required below Pb only."""
    return effective_state(
        temperature_f=temperature_f, pressure_psia=pressure_psia,
        salinity_weight_percent=salinity_weight_percent, bubble_point_psia=bubble_point_psia,
        salinity_basis="wt_percent_mccain_stock_density",
        viscosity_basis="methane_free_nacl_surrogate", gas_volume_factor=gas_volume_factor)


def water_viscosity_mccain(*, temperature_f: float, pressure_psia: float,
                           salinity_weight_percent: float, bubble_point_psia: float) -> float:
    """McCain brine viscosity in cP for liquid at or above the supplied Pb."""
    return viscosity_mccain(temperature_f=temperature_f, pressure_psia=pressure_psia,
                            salinity_weight_percent=salinity_weight_percent,
                            bubble_point_psia=bubble_point_psia)


def water_viscosity_kestin(*, temperature_c: float, pressure_mpa: float,
                           nacl_molality: float) -> float:
    """Kestin (1981) methane-free NaCl brine viscosity in cP."""
    return viscosity_kestin(temperature_c=temperature_c, pressure_mpa=pressure_mpa,
                            nacl_molality=nacl_molality)


def water_saturated_volumetrics_mccain(*, temperature_f: float, pressure_psia: float,
                                       salinity_weight_percent: float) -> WaterVolumetrics:
    """McCain Bw and density of gas-saturated brine (eqs. 49-52)."""
    return volumetrics_mccain(temperature_f=temperature_f, pressure_psia=pressure_psia,
                              salinity_weight_percent=salinity_weight_percent,
                              gas_saturated=True)


def water_solution_gas_mccain(*, temperature_f: float, pressure_psia: float,
                              salinity_weight_percent: float, bubble_point_psia: float) -> float:
    """McCain solution gas-water ratio Rsw in scf/STB (eqs. 53-57)."""
    return solution_gas_mccain(temperature_f=temperature_f, pressure_psia=pressure_psia,
                               salinity_weight_percent=salinity_weight_percent,
                               bubble_point_psia=bubble_point_psia)


def gas_from_gravity(*, gas_specific_gravity_air: float, air_molar_mass_g_mol: float,
                     pressure_psia: float, temperature_rankine: float,
                     standard_pressure_psia: float, standard_temperature_rankine: float,
                     standard_z_factor: float) -> GravityGasState:
    """Dry sweet gas Z, Bg, density, Lee viscosity and Cg from specific gravity."""
    return gas_state_from_gravity(
        gas_specific_gravity_air=gas_specific_gravity_air,
        air_molar_mass_g_mol=air_molar_mass_g_mol, pressure_psia=pressure_psia,
        temperature_rankine=temperature_rankine, standard_pressure_psia=standard_pressure_psia,
        standard_temperature_rankine=standard_temperature_rankine,
        standard_z_factor=standard_z_factor, dry_sweet_hydrocarbon_gas=True)


def gas_pseudocritical_mccain(*, gas_specific_gravity_air: float) -> PseudocriticalProperties:
    """Sutton pseudocritical pressure and temperature as printed by McCain (eqs. 23-24)."""
    return pseudocritical_mccain(gas_specific_gravity_air=gas_specific_gravity_air,
                                 dry_hydrocarbon_gas=True)


def gas_z_kareem(*, pressure_reduced: float, temperature_reduced: float) -> float:
    """Kareem, Iwalewa and Al-Marhoun (2016) explicit Z for a dry hydrocarbon gas."""
    return z_kareem(pressure_reduced=pressure_reduced, temperature_reduced=temperature_reduced,
                    dry_hydrocarbon_gas=True)


def gas_volume_factor_from_z(*, pressure_psia: float, temperature_rankine: float,
                             z_factor: float, standard_pressure_psia: float,
                             standard_temperature_rankine: float,
                             standard_z_factor: float) -> GasFormationVolumeFactor:
    """Gas-law Bg from supplied Z at the state and at the standard state."""
    return bg_from_z(pressure_psia=pressure_psia, temperature_rankine=temperature_rankine,
                     z_factor=z_factor, standard_pressure_psia=standard_pressure_psia,
                     standard_temperature_rankine=standard_temperature_rankine,
                     standard_z_factor=standard_z_factor, dry_hydrocarbon_gas=True)


def gas_from_composition(components, *, interactions, molar_masses, pressure_kpa: float,
                         temperature_k: float, reference_pressure_kpa: float,
                         reference_temperature_k: float) -> CompositionGasState:
    """Peng-Robinson (1976) Z, density, Bg and Cg for a homogeneous gas of known composition."""
    return gas_state_peng_robinson1976(
        components, interactions=interactions, molar_masses=molar_masses,
        pressure_kpa=pressure_kpa, temperature_k=temperature_k,
        reference_pressure_kpa=reference_pressure_kpa,
        reference_temperature_k=reference_temperature_k,
        gas_phase_assumed=True, reference_gas_phase_assumed=True)


def binary_gas_viscosity(components, *, interaction_viscosity_pa_s: float,
                         cross_section_ratio: float, temperature_k: float,
                         model: DiluteLimit | FirstDensity) -> DiluteViscosity | FirstDensityViscosity:
    """Binary gas viscosity from external pure and pair transport data."""
    common = dict(interaction_viscosity_pa_s=interaction_viscosity_pa_s,
                  cross_section_ratio=cross_section_ratio, temperature_k=temperature_k,
                  temperature_unit="K", molar_mass_unit="kg/mol", viscosity_unit="Pa*s",
                  composition_basis="mole_fraction")
    if isinstance(model, DiluteLimit):
        return binary_dilute_viscosity(components, regime="zero_density_limit", **common)
    if isinstance(model, FirstDensity):
        return binary_first_density_viscosity(
            components, contact_diameters_m=model.contact_diameters_m,
            co_volumes_m3_per_mol=model.co_volumes_m3_per_mol,
            molar_density_mol_m3=model.molar_density_mol_m3, density_unit="mol/m3",
            diameter_unit="m", co_volume_unit="m3/mol", regime="first_density_expansion",
            **common)
    raise DiluteViscosityError("invalid_model")


_warn_on_experimental_exports(__name__)
