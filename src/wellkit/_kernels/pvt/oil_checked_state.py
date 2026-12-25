"""The public black-oil state: each correlation against the data it was fitted to."""
from ..._errors import _number_text
import math

from .gas_gravity import FreeGasVolumeFactor
from .oil_equilibrium import OilEquilibriumError, _bo, _fluid, _number, _pb, _positive
from .oil_transport import (
    _dead_viscosity, _live_viscosity, _undersaturated_viscosity, _vazquez_beggs_k,
)

__all__ = ['checked_oil_state']

# McCain (1991) eq. 52 without salt: the water that oil gravity 60/60 °F refers to.
_WATER_DENSITY_LBM_FT3 = 62.368
# McCain (1991) eq. 7: lbm/ft3 of oil per scf/STB of gas of gravity 1.
_GAS_MASS = .01357

# Gauge pressures of the sources, as absolute pressures with 14.65 psi.
_DATA_RANGES = {
    'standing_1947': dict(
        temperature_f=(100.0, 258.0), bubblepoint_pressure_psia=(130.0, 7000.0),
        solution_gor_scf_stb=(20.0, 1425.0), stock_tank_api=(16.5, 63.8),
        gas_specific_gravity=(0.59, 0.95)),
    'ng_egbogah_1983': dict(temperature_f=(59.0, 176.0), stock_tank_api=(5.0, 58.0)),
    'beggs_robinson_1975': dict(
        temperature_f=(70.0, 295.0), pressure_psia=(14.65, 5264.65),
        solution_gor_scf_stb=(20.0, 2070.0), stock_tank_api=(16.0, 58.0)),
    'vazquez_beggs_1980_viscosity': dict(
        pressure_psia=(140.65, 9514.65), solution_gor_scf_stb=(9.3, 2199.0),
        stock_tank_api=(15.3, 59.5), gas_specific_gravity=(0.511, 1.351),
        viscosity_cp=(0.117, 148.0)),
    'vazquez_beggs_1980_compressibility': dict(
        pressure_psia=(140.65, 9514.65), solution_gor_scf_stb=(9.3, 2199.0),
        stock_tank_api=(15.3, 59.5), gas_specific_gravity=(0.511, 1.351)),
}
# Above this dead-oil viscosity Beggs-Robinson was low on every measured oil: a choice of
# Wellkit, with its evidence in specs/pvt-dead-oil-viscosity.md.
_VISCOUS_DEAD_OIL_CP = 20.0
_UNIT = dict(temperature_f='degF', pressure_psia='psia', bubblepoint_pressure_psia='psia',
             solution_gor_scf_stb='scf/STB', stock_tank_api='degAPI',
             gas_specific_gravity='(air = 1)', viscosity_cp='cP')


def _outside(correlation, **values):
    """One sentence for each value outside the data of a correlation."""
    reasons = []
    for field, value in values.items():
        bounds = _DATA_RANGES[correlation].get(field)
        if bounds is None or bounds[0] <= value <= bounds[1]:
            continue
        side, limit = ('below its lower', bounds[0]) if value < bounds[0] else ('above its upper', bounds[1])
        unit = _UNIT[field]
        reasons.append(f'{correlation}: {field} = {_number_text(value)} {unit} is {side} '
                       f'data limit of {_number_text(limit)} {unit}')
    return reasons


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


def _measured_dead_viscosity(value):
    """A dead-oil viscosity from the caller: finite and positive."""
    value = _number(value, 'dead_oil_viscosity_cp')
    if value <= 0:
        raise OilEquilibriumError('invalid_domain', 'dead_oil_viscosity_cp', value,
                                  'greater than 0', unit='cP')
    return value


def checked_oil_state(fluid: dict, *, pressure_psia, gas_volume_factor: FreeGasVolumeFactor | None = None,
                      above_bubblepoint_compressibility_per_psi=None,
                      dead_oil_viscosity_cp=None) -> dict:
    """Black-oil Pb, Rs, Bo, density, compressibility and viscosity at one pressure.

    Rs and Bo are refused where no correlation gives them. Compressibility and
    viscosity are None, with a reason, where they alone cannot be given.
    Standard conditions 14.65 psia and 60 degF. See specs/pvt-oil-checked-state.md.
    """
    values = _fluid(fluid)
    p = _number(pressure_psia, 'pressure_psia')
    if not 130 <= p <= 7000:
        raise OilEquilibriumError('invalid_domain', 'pressure_psia', p, 'from 130 to 7000, inclusive')
    supplied = above_bubblepoint_compressibility_per_psi
    if supplied is not None:
        supplied = _number(supplied, 'above_bubblepoint_compressibility_per_psi')
        if not 0 <= supplied <= .001:
            raise OilEquilibriumError(
                'invalid_domain', 'above_bubblepoint_compressibility_per_psi', supplied,
                'from 0 to 0.001, inclusive',
            )
    supplied_dead = dead_oil_viscosity_cp
    if supplied_dead is not None:
        supplied_dead = _measured_dead_viscosity(supplied_dead)
    pb = _pb(values)
    t, api, g, rsb = (values[key] for key in (
        'temperature_f', 'stock_tank_api', 'gas_specific_gravity',
        'solution_gor_at_bubblepoint_scf_stb'))
    phase = ('saturated_oil_with_free_gas' if p < pb else
             'bubblepoint' if p == pb else 'undersaturated_oil')
    if supplied is not None and p <= pb:
        raise OilEquilibriumError(
            'unused_compressibility', 'above_bubblepoint_compressibility_per_psi', supplied,
            'None at or below the bubble point',
        )
    record = None
    if gas_volume_factor is not None:
        if p >= pb:
            raise OilEquilibriumError(
                'unused_gas_volume_factor', 'gas_volume_factor', gas_volume_factor,
                'a gas volume factor record below the bubble point and None otherwise',
            )
        record = _gas_record(gas_volume_factor, values, p)

    oil_gravity = 141.5 / (131.5 + api)
    ratio = math.sqrt(g / oil_gravity)
    co = co_reason = definition = branch = None
    extra = []
    if p < pb:
        base = (p/18.2+1.4)*10**(.0125*api-.00091*t)
        rs = _positive(g*base**(1/.83), 'solution_gor_scf_stb')
        bo = _bo(rs, values)
        drs = rs / (.83 * (p + 18.2 * 1.4))
        c = rs*ratio+1.25*t
        dbo = .000144 * c**.2 * ratio * drs
        derivative = -dbo / bo
        side = 'saturated_local'
        bo_model = 'standing_eq4_5'
        if record is None:
            co_reason = ('gas_volume_factor is None: compressibility below the bubble point needs '
                         'the volume factor of the free gas in RB/scf')
        else:
            value = (record.bg_rb_scf-.000144*c**.2*ratio)*drs/bo
            if value > 0:
                co, definition = value, 'martin_effective_with_gas_release'
                branch = 'martin_saturated_balance_eq10'
            else:
                co_reason = (
                    'martin_saturated_balance: gas_volume_factor.formation_volume_factor_rb_scf = '
                    f'{_number_text(record.bg_rb_scf)} RB/scf gives compressibility_per_psi = '
                    f'{_number_text(value)} 1/psi, which is not positive')
    else:
        rs, drs = rsb, 0.0
        bob = _bo(rsb, values)
        k = _vazquez_beggs_k(values)
        side = 'undersaturated_right_limit' if p == pb else 'undersaturated_local'
        if supplied is not None:
            co, branch = supplied, 'caller_supplied_constant_eq6'
            bo = _positive(bob*math.exp(-co*(p-pb)), 'formation_volume_factor_rb_stb')
            bo_model = 'standing_eq4_5_constant_caller_compressibility_eq6'
        else:
            if k > 0:
                co = k/p
                branch = 'vazquez_beggs_right_limit_eq11' if p == pb else 'vazquez_beggs_local_eq11'
                extra = _outside('vazquez_beggs_1980_compressibility', pressure_psia=p,
                                 solution_gor_scf_stb=rsb, stock_tank_api=api, gas_specific_gravity=g)
            elif p > pb:
                raise OilEquilibriumError(
                    'missing_compressibility', 'above_bubblepoint_compressibility_per_psi', None,
                    'a value from 0 to 0.001 1/psi: the Vazquez-Beggs compressibility of this fluid, '
                    f'{_number_text(k/p)} 1/psi, is not positive',
                )
            else:
                co_reason = (f'vazquez_beggs_1980_compressibility: compressibility_per_psi = '
                             f'{_number_text(k/p)} 1/psi is not positive for this fluid')
            bo = (bob if p == pb else
                  _positive(bob*math.exp(-k*math.log1p((p-pb)/pb)), 'formation_volume_factor_rb_stb'))
            bo_model = 'standing_eq4_5' if p == pb else 'integrated_vazquez_beggs_K_over_p'
        if co is not None:
            definition = 'negative_log_bo_derivative_fixed_rsb'
        # Without a compressibility there is no slope above the bubble point.
        derivative = co
        dbo = None if co is None else -co*bo
    outside = _outside('standing_1947', temperature_f=t, solution_gor_scf_stb=rs) + extra

    dead = bubble = live = None
    live_reasons = []
    bubble_reasons = [] if supplied_dead is not None else _outside(
        'ng_egbogah_1983', temperature_f=t, stock_tank_api=api)
    if not bubble_reasons:
        dead = _dead_viscosity(t, api) if supplied_dead is None else supplied_dead
        bubble_reasons = _outside('beggs_robinson_1975', temperature_f=t, pressure_psia=pb,
                                  solution_gor_scf_stb=rsb, stock_tank_api=api)
        if not bubble_reasons:
            bubble = _live_viscosity(dead, rsb)
        if p < pb:
            live_reasons = _outside('beggs_robinson_1975', temperature_f=t, pressure_psia=p,
                                    solution_gor_scf_stb=rs, stock_tank_api=api)
            if not live_reasons:
                live = _live_viscosity(dead, rs)
        elif p == pb:
            live = bubble
        elif bubble is not None:
            live_reasons = _outside('vazquez_beggs_1980_viscosity', pressure_psia=p,
                                    solution_gor_scf_stb=rsb, stock_tank_api=api,
                                    gas_specific_gravity=g, viscosity_cp=bubble)
            if not live_reasons:
                value = _undersaturated_viscosity(bubble, pb, p)
                live_reasons = _outside('vazquez_beggs_1980_viscosity', viscosity_cp=value)
                if not live_reasons:
                    live = _positive(value, 'viscosity_cp')
    reason = '; '.join(dict.fromkeys(bubble_reasons + live_reasons)) or None

    viscous = dead is not None and dead > _VISCOUS_DEAD_OIL_CP and (bubble, live) != (None, None)

    # Rs stays at Rsb above Pb, so eq. 7 there is eq. 8 with the co that gave Bo.
    density = (_WATER_DENSITY_LBM_FT3*oil_gravity + _GAS_MASS*rs*g) / bo
    viscosity_model = ('ng_egbogah_dead_beggs_robinson_live_eq14_17' if p < pb else
                       'ng_egbogah_beggs_robinson_vazquez_beggs_eq14_19')
    data_ranges = {name: dict(ranges) for name, ranges in _DATA_RANGES.items()}
    if supplied_dead is not None:
        # Ng-Egbogah took no part, so neither its name nor its data are reported.
        viscosity_model = ('caller_supplied_dead_beggs_robinson_live_eq15_17' if p < pb else
                           'caller_supplied_dead_beggs_robinson_vazquez_beggs_eq15_19')
        del data_ranges['ng_egbogah_1983']
    return dict(
        phase=phase, pressure_psia=p, temperature_f=t, bubblepoint_pressure_psia=pb,
        solution_gor_scf_stb=rs, formation_volume_factor_rb_stb=_positive(bo, 'formation_volume_factor_rb_stb'),
        density_lbm_ft3=_positive(density, 'density_lbm_ft3'),
        compressibility_per_psi=co, dead_oil_viscosity_cp=dead, bubblepoint_viscosity_cp=bubble,
        viscosity_cp=live, solution_gor_derivative_scf_stb_per_psi=drs,
        formation_volume_factor_derivative_rb_stb_per_psi=dbo,
        negative_log_bo_derivative_per_psi=derivative,
        compressibility_definition=definition, compressibility_branch=branch, derivative_side=side,
        formation_volume_factor_model=bo_model,
        viscosity_model=viscosity_model,
        gas_volume_factor=record, above_bubblepoint_compressibility_per_psi=supplied,
        outside_data_reasons=tuple(outside), viscosity_unavailable_reason=reason,
        compressibility_unavailable_reason=co_reason,
        diagnostics=('viscous_oil_may_read_low',) if viscous else (),
        data_ranges=data_ranges,
        standard_conditions=dict(pressure_psia=14.65, temperature_f=60.0),
        contract='pvt-oil-checked-state/v2')
