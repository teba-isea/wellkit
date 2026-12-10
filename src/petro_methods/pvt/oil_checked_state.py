"""Documented oil correlations with caller-declared external gas-volume basis."""
from dataclasses import asdict, dataclass
import math

from .oil_equilibrium import OilEquilibriumError, bubblepoint_pressure
from .oil_transport import oil_transport

__all__ = ['OilGasVolumeFactor', 'checked_oil_state']


@dataclass(frozen=True)
class OilGasVolumeFactor:
    """External Bg for the same dry gas at state and standard conditions.

    Units apply to both state and standard metadata; no conversion or EOS is
    inferred. This declaration checks compatibility, not physical provenance.
    """
    value: float
    unit: str
    pressure_psia: float
    temperature_f: float
    standard_pressure_psia: float
    standard_temperature_f: float
    pressure_unit: str
    temperature_unit: str
    volume_basis: str


def _number(value, field):
    if type(value) not in (int, float):
        raise OilEquilibriumError('INVALID_NUMBER', field)
    try:
        result = float(value)
    except OverflowError:
        raise OilEquilibriumError('NON_FINITE_INPUT', field) from None
    if not math.isfinite(result):
        raise OilEquilibriumError('NON_FINITE_INPUT', field)
    return result


def _gas_record(bg, fluid, p):
    if not isinstance(bg, OilGasVolumeFactor):
        raise OilEquilibriumError('INVALID_GAS_VOLUME_FACTOR', 'gas_volume_factor')
    for key, expected in (('unit', 'RB/scf'), ('pressure_unit', 'psia'), ('temperature_unit', 'degF')):
        if getattr(bg, key) != expected:
            raise OilEquilibriumError('UNIT_MISMATCH', 'gas_volume_factor.' + key)
    if bg.volume_basis != 'dry_gas_at_state_over_same_dry_gas_at_standard':
        raise OilEquilibriumError('VOLUME_BASIS_MISMATCH', 'gas_volume_factor.volume_basis')
    record = asdict(bg)
    for key in ('value', 'pressure_psia', 'temperature_f', 'standard_pressure_psia', 'standard_temperature_f'):
        record[key] = _number(record[key], 'gas_volume_factor.' + key)
    if not 0 < record['value'] <= 1:
        raise OilEquilibriumError('OUTSIDE_DOMAIN', 'gas_volume_factor.value')
    for key in ('standard_pressure_psia', 'standard_temperature_f'):
        if record[key] != fluid[key]:
            raise OilEquilibriumError('STANDARD_CONDITION_MISMATCH', 'gas_volume_factor.' + key)
    for key, expected in (('pressure_psia', p), ('temperature_f', fluid['temperature_f'])):
        if record[key] != expected:
            raise OilEquilibriumError('GAS_STATE_MISMATCH', 'gas_volume_factor.' + key)
    return record


def checked_oil_state(fluid: dict, *, pressure_psia, phase: str,
                      gas_volume_factor: OilGasVolumeFactor | None = None) -> dict:
    """Compose #68/#73 through public APIs; check Bg before the lower branch.

    Exact state/basis equality, psia/degF/RB/scf, standard 14.65 psia/60 F.
    Bg is required only below correlated Pb; at Pb co is the right limit.
    Co below Pb includes gas release and is NOT -dlog(Bo)/dp. See the spec
    for synthetic verification, operational intersection and empirical gaps.
    """
    pb = bubblepoint_pressure(fluid)  # Also validates the complete fluid.
    p = _number(pressure_psia, 'pressure_psia')
    if not 130 <= p <= 5000:
        raise OilEquilibriumError('OUTSIDE_DOMAIN', 'pressure_psia')
    if not 100 <= fluid['temperature_f'] <= 175:
        raise OilEquilibriumError('OUTSIDE_DOMAIN', 'temperature_f')
    if pb > 5000:
        raise OilEquilibriumError('OUTSIDE_DOMAIN', 'bubblepoint_pressure_psia')
    expected = ('saturated_oil_with_free_gas' if p < pb else
                'bubblepoint' if p == pb else 'undersaturated_oil')
    if phase != expected:
        raise OilEquilibriumError('PHASE_MISMATCH', 'phase')
    record = None
    kwargs = {}
    if p < pb:
        if gas_volume_factor is None:
            raise OilEquilibriumError('MISSING_GAS_VOLUME_FACTOR', 'gas_volume_factor')
        record = _gas_record(gas_volume_factor, fluid, p)
        kwargs = dict(gas_formation_volume_factor_rb_scf=record['value'], gas_fvf_unit=record['unit'])
    elif gas_volume_factor is not None:
        raise OilEquilibriumError('UNUSED_GAS_VOLUME_FACTOR', 'gas_volume_factor')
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
