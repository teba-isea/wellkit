"""Explicit dry-gas-volume contract for McCain effective water Cw below Pb."""
from ..._errors import _number_text
from dataclasses import dataclass
from math import isfinite

from .gas_gravity import FreeGasVolumeFactor
from .water import WaterInputError, compressibility_below_bubble_point_mccain
from .water_equilibrium import WaterEquilibrium
from .water_state import liquid_state

__all__ = ['WaterState', 'effective_state']


@dataclass(frozen=True)
class WaterState:
    equilibrium: WaterEquilibrium
    liquid_compressibility_per_psi: float
    compressibility_per_psi: float
    compressibility_kind: str
    viscosity_cp: float
    nacl_molality: float
    bubble_point_psia: float
    gas_volume_factor: FreeGasVolumeFactor | None
    viscosity_basis: str = 'methane_free_nacl_surrogate'


def _finite(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WaterInputError('invalid_number', field, value, 'a finite real number')
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise WaterInputError('invalid_number', field, value, 'a finite real number') from None
    if not isfinite(value):
        raise WaterInputError('invalid_number', field, value, 'a finite real number')
    return value


def _check_bg(bg, t, p):
    if not isinstance(bg, FreeGasVolumeFactor):
        raise WaterInputError(
            'missing_gas_volume_factor', 'gas_volume_factor', bg,
            'a gas volume factor record below the bubble point',
        )
    values = {}
    for field in ('bg_rb_scf', 'temperature_f', 'pressure_psia',
                  'standard_temperature_f', 'standard_pressure_psia'):
        values[field] = _finite(getattr(bg, field), 'gas_volume_factor.'+field)
    if values['bg_rb_scf'] <= 0:
        raise WaterInputError(
            'invalid_domain', 'gas_volume_factor.bg_rb_scf', values['bg_rb_scf'],
            'greater than 0',
        )
    for field, expected in (('standard_temperature_f', 60.), ('standard_pressure_psia', 14.65)):
        if values[field] != expected:
            raise WaterInputError(
                'standard_condition_mismatch', 'gas_volume_factor.'+field, values[field],
                f"{_number_text(expected)} {'psia' if field.endswith('_psia') else '°F'}",
            )
    for field, expected in (('temperature_f', t), ('pressure_psia', p)):
        if values[field] != expected:
            raise WaterInputError(
                'gas_state_mismatch', 'gas_volume_factor.'+field, values[field],
                f"{_number_text(expected)} {'psia' if field.endswith('_psia') else '°F'}",
            )
    return values['bg_rb_scf']


def effective_state(*, temperature_f, pressure_psia, salinity_weight_percent,
                    bubble_point_psia, salinity_basis, viscosity_basis,
                    gas_volume_factor) -> WaterState:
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
        raise WaterInputError(
            'invalid_domain', 'bubble_point_psia', pb,
            f'from 1000 to {_number_text(30/psi_to_mpa)}, inclusive',
        )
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
            raise WaterInputError(
                'unused_gas_volume_factor', 'gas_volume_factor', gas_volume_factor,
                'None at or above the bubble point',
            )
        cw = cl
        kind = 'liquid_right_at_pb' if p == pb else 'liquid_above_pb'
    if not isfinite(cw) or cw <= 0:
        raise WaterInputError('numeric_range', 'compressibility_per_psi', cw, 'finite and greater than 0')
    return WaterState(base.equilibrium, cl, cw, kind, base.viscosity_cp,
                               base.nacl_molality, pb, gas_volume_factor)
