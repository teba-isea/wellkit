"""Explicit dry-gas-volume contract for McCain effective water Cw below Pb."""
from dataclasses import dataclass
from math import isfinite

from .water import WaterInputError, compressibility_below_bubble_point_mccain
from .water_equilibrium import WaterEquilibrium
from .water_state import liquid_state

__all__ = ['GasVolumeFactor', 'WaterEffectiveState', 'effective_state']


@dataclass(frozen=True)
class GasVolumeFactor:
    """Caller measurement/model at row p/T; metadata is checked by effective_state."""
    value: float
    unit: str
    temperature_f: float
    pressure_psia: float
    standard_temperature_f: float
    standard_pressure_psia: float
    volume_basis: str


@dataclass(frozen=True)
class WaterEffectiveState:
    equilibrium: WaterEquilibrium
    liquid_compressibility_per_psi: float
    compressibility_per_psi: float
    compressibility_kind: str
    viscosity_cp: float
    nacl_molality: float
    bubble_point_psia: float
    gas_volume_factor: GasVolumeFactor | None
    viscosity_basis: str = 'methane_free_nacl_surrogate'


def _finite(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WaterInputError('INVALID_NUMBER', field)
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise WaterInputError('INVALID_NUMBER', field) from None
    if not isfinite(value):
        raise WaterInputError('INVALID_NUMBER', field)
    return value


def _check_bg(bg, t, p):
    if not isinstance(bg, GasVolumeFactor):
        raise WaterInputError('MISSING_GAS_VOLUME_FACTOR', 'gas_volume_factor')
    if bg.unit != 'RB/scf':
        raise WaterInputError('INCOMPATIBLE_UNIT', 'gas_volume_factor.unit')
    if bg.volume_basis != 'dry_gas_at_row_over_standard_dry_gas':
        raise WaterInputError('INCOMPATIBLE_VOLUME_BASIS', 'gas_volume_factor.volume_basis')
    values = {}
    for field in ('value', 'temperature_f', 'pressure_psia',
                  'standard_temperature_f', 'standard_pressure_psia'):
        values[field] = _finite(getattr(bg, field), 'gas_volume_factor.'+field)
    if values['value'] <= 0:
        raise WaterInputError('OUTSIDE_DOMAIN', 'gas_volume_factor.value')
    for field, expected in (('standard_temperature_f', 60.), ('standard_pressure_psia', 14.65)):
        if values[field] != expected:
            raise WaterInputError('INCOMPATIBLE_STANDARD_BASE', 'gas_volume_factor.'+field)
    for field, expected in (('temperature_f', t), ('pressure_psia', p)):
        if values[field] != expected:
            raise WaterInputError('GAS_STATE_MISMATCH', 'gas_volume_factor.'+field)
    return values['value']


def effective_state(*, temperature_f, pressure_psia, salinity_weight_percent,
                    bubble_point_psia, salinity_basis, viscosity_basis,
                    gas_volume_factor) -> WaterEffectiveState:
    """Compose bounded water properties with explicit Bg only for p<Pb.

    T=200–250 F, p/Pb=1000 psia–30 MPa absolute; #79 stock-salinity bounds.
    Below Pb returns Eq60 effective Cw, not derivative of Eq49 saturated Bw.
    On/above Pb requires gas_volume_factor=None and returns #84 liquid Cw.
    Viscosity always requires explicit methane-free NaCl surrogate acceptance.
    """
    t = _finite(temperature_f, 'temperature_f')
    p = _finite(pressure_psia, 'pressure_psia')
    pb = _finite(bubble_point_psia, 'bubble_point_psia')
    psi_to_mpa = .45359237*9.80665/.0254**2/1e6
    if not 1000 <= pb <= 30/psi_to_mpa:
        raise WaterInputError('OUTSIDE_DOMAIN', 'bubble_point_psia')
    # For p<Pb, #84 evaluated at its liquid reference Pb_ref=p provides Eq59
    # liquid component at p, Eq49 volumes at p and gas-free viscosity. This is
    # a mathematical component evaluation, NOT a replacement of physical Pb.
    # McCain p270 explicitly permits Eq59 for the first term in Eq60.
    base = liquid_state(temperature_f=t, pressure_psia=p,
        salinity_weight_percent=salinity_weight_percent,
        bubble_point_psia=min(p, pb), salinity_basis=salinity_basis,
        viscosity_basis=viscosity_basis)
    cl = base.liquid_compressibility_per_psi
    if p < pb:
        bg = _check_bg(gas_volume_factor, t, p)
        cw = compressibility_below_bubble_point_mccain(temperature_f=t,
            pressure_psia=p, salinity_weight_percent=salinity_weight_percent,
            bubble_point_psia=pb, bw_rb_stb=base.equilibrium.bw_rb_stb,
            bg_rb_scf=bg, liquid_compressibility_per_psi=cl)
        kind = 'effective_below_pb'
    else:
        if gas_volume_factor is not None:
            raise WaterInputError('UNUSED_GAS_VOLUME_FACTOR', 'gas_volume_factor')
        cw = cl
        kind = 'liquid_right_at_pb' if p == pb else 'liquid_above_pb'
    if not isfinite(cw) or cw <= 0:
        raise WaterInputError('NONFINITE_RESULT', 'compressibility_per_psi')
    return WaterEffectiveState(base.equilibrium, cl, cw, kind, base.viscosity_cp,
                               base.nacl_molality, pb, gas_volume_factor)
