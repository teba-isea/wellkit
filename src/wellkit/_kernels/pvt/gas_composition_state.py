"""Explicit-composition PR gas state; see specs/pvt-gas-composition-state.md."""
from ..._errors import _ValueRejection, _number_text

from dataclasses import dataclass
import math

from .gas_composition_eos import (
    GasCompositionEOSError, PRGasVolume, gas_volume_peng_robinson1976,
)


class GasCompositionStateError(_ValueRejection):
    """Invalid state or data, with stable code and field diagnostics."""



@dataclass(frozen=True)
class ComponentMolarMass:
    name: str
    molar_mass_g_mol: float
    source: str


@dataclass(frozen=True)
class CompositionGasState:
    reservoir: PRGasVolume
    reference: PRGasVolume | None
    molar_masses: tuple[ComponentMolarMass, ...]
    molar_mass_g_mol: float
    density_kg_m3: float
    bg_m3_m3: float | None
    dz_dp_per_kpa: float
    cg_per_kpa: float
    reference_unavailable_reason: str | None = None

    @property
    def z_factor(self):
        return self.reservoir.z_factor

    @property
    def reference_z_factor(self):
        return None if self.reference is None else self.reference.z_factor


def _text(value, field):
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise GasCompositionStateError(
            "invalid_text", field, value,
            'nonempty text without surrounding whitespace',
        )


def _positive(value, field, *, unit=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GasCompositionStateError("invalid_number", field, value, 'a finite real number', unit=unit)
    try:
        value = float(value)
    except (ValueError, OverflowError):
        raise GasCompositionStateError("invalid_number", field, value, 'a finite real number', unit=unit) from None
    if not math.isfinite(value):
        raise GasCompositionStateError("invalid_number", field, value, 'a finite real number', unit=unit)
    if value <= 0.0:
        raise GasCompositionStateError("invalid_domain", field, value, 'greater than 0.0', unit=unit)
    return value


def _volume(components, interactions, pressure, temperature, assumed, prefix):
    try:
        return gas_volume_peng_robinson1976(
            components, interactions=interactions, pressure_kpa=pressure,
            temperature_k=temperature, gas_phase_assumed=assumed,
        )
    except GasCompositionEOSError as exc:
        raise GasCompositionStateError(
            exc.code, f"{prefix}.{exc.field}", exc.value,
            exc.expected,
            unit=exc.unit,
        ) from exc


# Refusals that leave the reference state without a gas root, not bad input.
_NO_GAS_ROOT = ("gas_root_not_stable", "ambiguous_root", "ill_conditioned_root")


def _check_conditioning(label, volume):
    az, bz, zz = volume.a_reduced, volume.b_reduced, volume.z_factor
    c1z = az-3.0*bz*bz-2.0*bz
    slope = math.fsum((3.0*zz*zz, 2.0*(bz-1.0)*zz, c1z))
    scale = math.fsum((3.0*zz*zz, abs(2.0*(bz-1.0)*zz), abs(c1z)))
    if slope <= 1e-3*max(1.0, scale):
        raise GasCompositionStateError(
            "ill_conditioned_root", label+".root", slope,
            f'greater than {_number_text(0.001 * max(1.0, scale))}',
        )


def gas_state_peng_robinson1976(components, *, interactions, molar_masses,
                               pressure_kpa, temperature_k,
                               reference_pressure_kpa, reference_temperature_k,
                               gas_phase_assumed, reference_gas_phase_assumed) -> CompositionGasState:
    """Return Z, density, Bg and fixed-T/composition Cg from two PR gas roots.

    Every component needs an explicit molar mass and source. Both states use
    identical fractions, component data and temperature-independent kij.
    Reference pressure/temperature and gas assumptions are mandatory. No
    stability/flash, viscosity model, or empirical sour-gas validation implied.
    A reference state without a gas root leaves reference and Bg as None with
    ``reference_unavailable_reason``; the reservoir state is still returned.
    All pressure is absolute kPa, temperature K, density kg/m³, Bg m³/m³,
    and pressure derivatives kPa^-1.
    """
    try:
        rows, pairs, masses = tuple(components), tuple(interactions), tuple(molar_masses)
    except TypeError:
        raise GasCompositionStateError(
            "invalid_collection", "inputs", (components, interactions, molar_masses),
            'iterable collections',
        ) from None
    state = _volume(rows, pairs, pressure_kpa, temperature_k, gas_phase_assumed, "reservoir")
    reference, reason = None, None
    try:
        reference = _volume(rows, pairs, reference_pressure_kpa, reference_temperature_k,
                            reference_gas_phase_assumed, "reference")
    except GasCompositionStateError as exc:
        if exc.code not in _NO_GAS_ROOT:
            raise
        reason = str(exc)
    by_name = {}
    for row in masses:
        if not isinstance(row, ComponentMolarMass):
            raise GasCompositionStateError(
                "invalid_molar_mass", "molar_masses", row,
                'a ComponentMolarMass',
            )
        _text(row.name, "molar_masses.name")
        _text(row.source, "molar_masses.source")
        if row.name in by_name:
            raise GasCompositionStateError(
                "duplicate_molar_mass", row.name, row.name,
                'a unique component name',
            )
        mass = _positive(row.molar_mass_g_mol, "molar_masses."+row.name, unit="g/mol")
        by_name[row.name] = ComponentMolarMass(row.name, mass, row.source)
    if set(by_name) != {r.name for r in state.components}:
        raise GasCompositionStateError(
            "molar_mass_names_mismatch", "molar_masses", tuple(by_name),
            'one molar mass for each component in the gas state',
        )

    # Both roots need a conditioning margin; the reference affects Bg even
    # though its derivative is not returned.
    _check_conditioning("reservoir", state)
    if reference is not None:
        try:
            _check_conditioning("reference", reference)
        except GasCompositionStateError as exc:
            reference, reason = None, str(exc)
    a, b, z, p = state.a_reduced, state.b_reduced, state.z_factor, state.pressure_kpa
    # F(Z,A,B)=0, A and B proportional to p at fixed T, y and kij.
    c1 = a-3.0*b*b-2.0*b
    fz = math.fsum((3.0*z*z, 2.0*(b-1.0)*z, c1))
    # p*F_p = A*F_A + B*F_B; avoids dividing intermediate terms by p.
    numerator = math.fsum((a*(z-b), b*z*z, -b*(6.0*b+2.0)*z,
                           -a*b, 2.0*b*b, 3.0*b**3))
    p_dz_dp = -numerator/fz
    dz_dp = p_dz_dp/p
    cg = (1.0-p_dz_dp/z)/p
    if not math.isfinite(dz_dp) or (p_dz_dp != 0.0 and dz_dp == 0.0):
        raise GasCompositionStateError("numeric_range", "dz_dp_per_kpa", dz_dp, 'finite and representable')
    if not math.isfinite(cg) or cg <= 0.0:
        raise GasCompositionStateError(
            "nonpositive_compressibility", "cg_per_kpa", cg,
            'finite and greater than 0',
        )
    try:
        mass = math.fsum(r.mole_fraction*by_name[r.name].molar_mass_g_mol for r in state.components)
        density = mass/state.molar_volume_m3_mol/1000.0
        bg = (None if reference is None
              else state.molar_volume_m3_mol/reference.molar_volume_m3_mol)
    except (OverflowError, ZeroDivisionError):
        raise GasCompositionStateError(
            "numeric_range", "mass/density/bg", (state, reference),
            'representable mass, density and Bg',
        ) from None
    for field, value in (("molar_mass_g_mol", mass), ("density_kg_m3", density), ("bg_m3_m3", bg)):
        if value is not None and (not math.isfinite(value) or value <= 0.0):
            raise GasCompositionStateError("numeric_range", field, value, 'finite and representable')
    return CompositionGasState(state, reference, tuple(by_name[n] for n in sorted(by_name)),
                      mass, density, bg, dz_dp, cg, reason)
