"""Documented oil correlations with caller-declared external gas-volume basis."""
from ..._errors import _number_text
import math

from .gas_gravity import FreeGasVolumeFactor
from .oil_equilibrium import OilEquilibriumError, bubblepoint_pressure
from .oil_transport import oil_transport

__all__ = ['checked_oil_state']


def _number(value, field):
    if type(value) not in (int, float):
        raise OilEquilibriumError('invalid_number', field, value, 'a finite real number')
    try:
        result = float(value)
    except OverflowError:
        raise OilEquilibriumError('invalid_number', field, value, 'a finite real number') from None
    if not math.isfinite(result):
        raise OilEquilibriumError('invalid_number', field, value, 'a finite real number')
    return result


def _gas_record(bg, fluid, p):
    if not isinstance(bg, FreeGasVolumeFactor):
        raise OilEquilibriumError(
            'invalid_gas_volume_factor', 'gas_volume_factor', bg,
            'a FreeGasVolumeFactor, GasFormationVolumeFactor or GravityGasState',
        )
    record = {key: _number(getattr(bg, key), 'gas_volume_factor.' + key)
              for key in ('bg_rb_scf', 'pressure_psia', 'temperature_f',
                          'standard_pressure_psia', 'standard_temperature_f')}
    if not 0 < record['bg_rb_scf'] <= 1:
        raise OilEquilibriumError(
            'invalid_domain', 'gas_volume_factor.bg_rb_scf', record['bg_rb_scf'],
            'greater than 0 and at most 1',
        )
    for key in ('standard_pressure_psia', 'standard_temperature_f'):
        if record[key] != fluid[key]:
            raise OilEquilibriumError(
                'standard_condition_mismatch', 'gas_volume_factor.' + key, record[key],
                f"{_number_text(fluid[key])} {'psia' if key.endswith('_psia') else '°F'}",
            )
    for key, expected in (('pressure_psia', p), ('temperature_f', fluid['temperature_f'])):
        if record[key] != expected:
            raise OilEquilibriumError(
                'gas_state_mismatch', 'gas_volume_factor.' + key, record[key],
                f"{_number_text(expected)} {'psia' if key.endswith('_psia') else '°F'}",
            )
    return FreeGasVolumeFactor(**record)


def checked_oil_state(fluid: dict, *, pressure_psia, phase: str,
                      gas_volume_factor: FreeGasVolumeFactor | None = None) -> dict:
    """Compose #68/#73 through public APIs; check Bg before the lower branch.

    Exact state/basis equality, psia/degF/RB/scf, standard 14.65 psia/60 F.
    Bg is required only below correlated Pb; at Pb co is the right limit.
    Co below Pb includes gas release and is NOT -dlog(Bo)/dp. See the spec
    for synthetic verification, operational intersection and empirical gaps.
    """
    pb = bubblepoint_pressure(fluid)  # Also validates the complete fluid.
    p = _number(pressure_psia, 'pressure_psia')
    if not 130 <= p <= 5000:
        raise OilEquilibriumError('invalid_domain', 'pressure_psia', p, 'from 130 to 5000, inclusive')
    if not 100 <= fluid['temperature_f'] <= 175:
        raise OilEquilibriumError(
            'invalid_domain', 'temperature_f', fluid['temperature_f'],
            'from 100 to 175, inclusive',
        )
    if pb > 5000:
        raise OilEquilibriumError('invalid_domain', 'bubblepoint_pressure_psia', pb, 'at most 5000')
    expected = ('saturated_oil_with_free_gas' if p < pb else
                'bubblepoint' if p == pb else 'undersaturated_oil')
    if phase != expected:
        raise OilEquilibriumError('phase_mismatch', 'phase', phase, f'{expected}')
    record = None
    kwargs = {}
    if p < pb:
        if gas_volume_factor is None:
            raise OilEquilibriumError(
                'missing_gas_volume_factor', 'gas_volume_factor', gas_volume_factor,
                'a gas volume factor record below the bubble point and None otherwise',
            )
        record = _gas_record(gas_volume_factor, fluid, p)
        kwargs = dict(gas_formation_volume_factor_rb_scf=record.bg_rb_scf, gas_fvf_unit='RB/scf')
    elif gas_volume_factor is not None:
        raise OilEquilibriumError(
            'unused_gas_volume_factor', 'gas_volume_factor', gas_volume_factor,
            'a gas volume factor record below the bubble point and None otherwise',
        )
    result = oil_transport(fluid, pressure_psia=p, phase=phase, **kwargs)
    bo, rs, co = (result[key] for key in ('formation_volume_factor_rb_stb', 'solution_gor_scf_stb', 'compressibility_per_psi'))
    if p < pb:
        ratio = math.sqrt(fluid['gas_specific_gravity'] / (141.5 / (131.5 + fluid['stock_tank_api'])))
        drs = rs / (.83 * (p + 18.2 * 1.4))
        dbo = .000144 * (rs * ratio + 1.25 * fluid['temperature_f'])**.2 * ratio * drs
        definition = 'martin_effective_with_gas_release'
        side = 'saturated_local'
    else:
        drs, dbo = 0.0, -co * bo
        definition = 'negative_log_bo_derivative_fixed_rsb'
        side = 'undersaturated_right_limit' if p == pb else 'undersaturated_local'
    result.update(contract='pvt-oil-checked-state/v1', gas_volume_factor=record,
                  compressibility_definition=definition, derivative_side=side,
                  solution_gor_derivative_scf_stb_per_psi=drs,
                  formation_volume_factor_derivative_rb_stb_per_psi=dbo,
                  negative_log_bo_derivative_per_psi=-dbo / bo)
    result['units'].update(solution_gor_derivative='scf/STB/psi', formation_volume_factor_derivative='RB/STB/psi')
    return result
