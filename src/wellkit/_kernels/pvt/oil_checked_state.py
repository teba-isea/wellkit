"""The public black-oil state: each correlation against the data it was fitted to."""
from ..._errors import _number_text
import math

from .gas_gravity import FreeGasVolumeFactor
from .oil_density import mccain_hill_density, velarde_solution_gor, velarde_solution_gor_slope
from .oil_equilibrium import OilEquilibriumError, _bo, _fluid, _number, _pb, _positive
from .oil_transport import (
    _dead_viscosity, _live_viscosity, _live_viscosity_kartoatmodjo, _undersaturated_viscosity,
    _bergman_viscosity, _vazquez_beggs_k,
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
    'al_marhoun_1992': dict(
        temperature_f=(75.0, 300.0), bubblepoint_pressure_psia=(15.0, 6641.0),
        solution_gor_scf_stb=(0.0, 3265.0), stock_tank_api=(9.5, 55.9),
        gas_specific_gravity=(0.575, 2.51)),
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
    # The viscosities tried against measurements, not the data it was fitted to.
    'bergman_2004_viscosity': dict(stock_tank_api=(16.5, 22.3), viscosity_cp=(2.1, 64.0)),
    # Named only in a result that used it, as is Al-Marhoun.
    'velarde_1997': dict(
        temperature_f=(74.0, 327.0), bubblepoint_pressure_psia=(70.0, 6700.0),
        solution_gor_scf_stb=(10.0, 1870.0), stock_tank_api=(12.0, 55.0),
        gas_specific_gravity=(0.556, 1.367)),
    'kartoatmodjo_schmidt_1991': dict(
        temperature_f=(75.0, 320.0), solution_gor_scf_stb=(0.0, 2890.0),
        stock_tank_api=(14.4, 58.9)),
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


def _narrow(values):
    """Whether the fluid is in the kernel window, the one Standing answers by default."""
    return (values['stock_tank_api'] < 45 and values['gas_specific_gravity'] <= .95
            and values['solution_gor_at_bubblepoint_scf_stb'] <= 1425)


def _volume_factor_choice(named, values):
    """The caller's correlation, else Standing inside the kernel window and Al-Marhoun outside.

    It depends on the fluid only, so a pressure sweep stays on one correlation.
    """
    if named is None:
        return 'standing_1947' if _narrow(values) else 'al_marhoun_1992'
    if not isinstance(named, str) or named not in (
            'standing_1947', 'al_marhoun_1992', 'mccain_hill_1995'):
        raise OilEquilibriumError(
            'invalid_option', 'volume_factor_correlation', named,
            "None, 'standing_1947', 'al_marhoun_1992' or 'mccain_hill_1995'")
    return named


def _volume_factor(correlation, rs, fluid):
    """Bo at or below Pb and its derivative with respect to Rs."""
    t, g = fluid['temperature_f'], fluid['gas_specific_gravity']
    oil_gravity = 141.5 / (131.5 + fluid['stock_tank_api'])
    if correlation == 'standing_1947':
        ratio = math.sqrt(g / oil_gravity)
        return _bo(rs, fluid), .000144 * (rs*ratio+1.25*t)**.2 * ratio
    slope = .177342e-3 + .220163e-3*g/oil_gravity + 4.292580e-6*(t-60)*(1-oil_gravity)
    bo = 1 + slope*rs + .528707e-3*(t-60)
    return _positive(bo, 'formation_volume_factor_rb_stb'), slope


def _mccain_hill_volume_factor(rs, p, fluid):
    """Bo from the mass balance over the McCain-Hill density."""
    t, g, api = (fluid[key] for key in ('temperature_f', 'gas_specific_gravity', 'stock_tank_api'))
    mass = _WATER_DENSITY_LBM_FT3 * (141.5 / (131.5 + api)) + _GAS_MASS*rs*g
    return _positive(mass / mccain_hill_density(rs, p, t, api, g), 'formation_volume_factor_rb_stb')


def _live_choice(named):
    if named is None:
        return 'beggs_robinson_1975'
    if not isinstance(named, str) or named not in (
            'beggs_robinson_1975', 'kartoatmodjo_schmidt_1991'):
        raise OilEquilibriumError(
            'invalid_option', 'live_viscosity_correlation', named,
            "None, 'beggs_robinson_1975' or 'kartoatmodjo_schmidt_1991'")
    return named


def _above_choice(named):
    if named is None:
        return 'vazquez_beggs_1980'
    if not isinstance(named, str) or named not in ('vazquez_beggs_1980', 'bergman_2004'):
        raise OilEquilibriumError(
            'invalid_option', 'above_bubblepoint_viscosity_correlation', named,
            "None, 'vazquez_beggs_1980' or 'bergman_2004'")
    return named


# Vazquez-Beggs read high above this pressure difference on measured heavy oils.
_FAR_ABOVE_PSI, _HEAVY_API = 2000.0, 22.3


def _measured_bubblepoint(value):
    value = _number(value, 'bubblepoint_pressure_psia')
    if not 130 <= value <= 7000:
        raise OilEquilibriumError('invalid_domain', 'bubblepoint_pressure_psia', value,
                                  'from 130 to 7000, inclusive')
    return value


def _measured_volume_factor(value):
    value = _number(value, 'bubblepoint_formation_volume_factor_rb_stb')
    if not 1 <= value <= 5:
        raise OilEquilibriumError(
            'invalid_domain', 'bubblepoint_formation_volume_factor_rb_stb', value,
            'from 1 to 5, inclusive', unit='RB/STB')
    return value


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
                      dead_oil_viscosity_cp=None, volume_factor_correlation=None,
                      live_viscosity_correlation=None, bubblepoint_pressure_psia=None,
                      bubblepoint_formation_volume_factor_rb_stb=None,
                      above_bubblepoint_viscosity_correlation=None) -> dict:
    """Black-oil Pb, Rs, Bo, density, compressibility and viscosity at one pressure.

    Rs and Bo are refused where no correlation gives them. Compressibility and
    viscosity are None, with a reason, where they alone cannot be given.
    Standard conditions 14.65 psia and 60 degF. See specs/pvt-oil-checked-state.md.
    """
    values = _fluid(fluid, api_high=57, gas_high=1.7, rs_high=2200)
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
    chosen = _volume_factor_choice(volume_factor_correlation, values)
    name = 'standing_eq4_5' if chosen == 'standing_1947' else chosen
    live_choice = _live_choice(live_viscosity_correlation)
    above_choice = _above_choice(above_bubblepoint_viscosity_correlation)
    live_law = (_live_viscosity if live_choice == 'beggs_robinson_1975'
                else _live_viscosity_kartoatmodjo)
    measured_pb = bubblepoint_pressure_psia
    if measured_pb is not None:
        measured_pb = _measured_bubblepoint(measured_pb)
    measured_bo = bubblepoint_formation_volume_factor_rb_stb
    if measured_bo is not None:
        measured_bo = _measured_volume_factor(measured_bo)
    pb = _pb(values) if measured_pb is None else measured_pb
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
    co = co_reason = definition = branch = None
    extra = []

    def modelled(rs_value, pressure):
        if chosen == 'mccain_hill_1995':
            return _mccain_hill_volume_factor(rs_value, pressure, values)
        return _volume_factor(chosen, rs_value, values)[0]

    # A measured Bob moves Bo by its difference from the correlation, in proportion to Rs.
    shift_per_rs = 0.0
    if measured_bo is not None:
        shift_per_rs = (measured_bo - modelled(rsb, pb)) / rsb
        name += '_tuned'

    def volume_factor(rs_value, pressure):
        return _positive(modelled(rs_value, pressure) + shift_per_rs*rs_value,
                         'formation_volume_factor_rb_stb')

    def solution_gor(pressure):
        """Rs at or below the bubblepoint."""
        if measured_pb is not None:
            return _positive(velarde_solution_gor(pressure, pb, rsb, api, g, t),
                             'solution_gor_scf_stb')
        base = (pressure/18.2+1.4)*10**(.0125*api-.00091*t)
        return _positive(g*base**(1/.83), 'solution_gor_scf_stb')

    # A measured Bob too low for this Rsb would make Bo fall as gas dissolves. The test
    # covers every pressure up to Pb, so a sweep is refused or answered as a whole.
    if shift_per_rs < 0 and pb > 130:
        pressures = [130 + i*(pb-130)/50 for i in range(50)] + [pb]
        curve = [volume_factor(rsb if x == pb else solution_gor(x), x) for x in pressures]
        if any(high <= low for low, high in zip(curve, curve[1:])):
            raise OilEquilibriumError(
                'invalid_domain', 'bubblepoint_formation_volume_factor_rb_stb', measured_bo,
                'a value that keeps the volume factor rising with pressure up to the '
                'bubblepoint of this oil', unit='RB/STB')

    if p < pb:
        rs = solution_gor(p)
        if measured_pb is None:
            drs = rs / (.83 * (p + 18.2 * 1.4))
        else:
            drs = _positive(velarde_solution_gor_slope(p, pb, rsb, api, g, t),
                            'solution_gor_derivative_scf_stb_per_psi')
        bo = volume_factor(rs, p)
        if chosen == 'mccain_hill_1995':
            # Backward difference, so that it never crosses the bubblepoint.
            step = p * 1e-5
            slope = None
            dbo = (3*bo - 4*volume_factor(solution_gor(p-step), p-step)
                   + volume_factor(solution_gor(p-2*step), p-2*step)) / (2*step)
        else:
            slope = _volume_factor(chosen, rs, values)[1] + shift_per_rs
            dbo = slope * drs
        derivative = -dbo / bo
        side = 'saturated_local'
        bo_model = name
        if record is None:
            co_reason = ('gas_volume_factor is None: compressibility below the bubble point needs '
                         'the volume factor of the free gas in RB/scf')
        else:
            value = ((record.bg_rb_scf*drs - dbo)/bo if slope is None
                     else (record.bg_rb_scf-slope)*drs/bo)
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
        bob = volume_factor(rsb, pb)
        k = _vazquez_beggs_k(values)
        side = 'undersaturated_right_limit' if p == pb else 'undersaturated_local'
        if supplied is not None:
            co, branch = supplied, 'caller_supplied_constant_eq6'
            bo = _positive(bob*math.exp(-co*(p-pb)), 'formation_volume_factor_rb_stb')
            bo_model = name + '_constant_caller_compressibility_eq6'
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
            # Outside the kernel window a result below 1 is refused. Inside it the number
            # was already published, so it stays.
            if p > pb and bo < 1 and not _narrow(values):
                raise OilEquilibriumError(
                    'missing_compressibility', 'above_bubblepoint_compressibility_per_psi', None,
                    'a value from 0 to 0.001 1/psi: the Vazquez-Beggs compressibility of this '
                    f'fluid gives a volume factor of {_number_text(bo)} RB/STB, below 1')
            integrated = 'integrated_vazquez_beggs_K_over_p'
            if chosen != 'standing_1947':
                integrated = f'{chosen}_{integrated}'
            bo_model = name if p == pb else integrated
        if co is not None:
            definition = 'negative_log_bo_derivative_fixed_rsb'
        # Without a compressibility there is no slope above the bubble point.
        derivative = co
        dbo = None if co is None else -co*bo
    standing_used = measured_pb is None or chosen == 'standing_1947'
    outside = (_outside('standing_1947', temperature_f=t, solution_gor_scf_stb=rs,
                        stock_tank_api=api, gas_specific_gravity=g) if standing_used else [])
    if measured_pb is not None and p < pb:
        outside += _outside('velarde_1997', temperature_f=t, bubblepoint_pressure_psia=pb,
                            solution_gor_scf_stb=rsb, stock_tank_api=api, gas_specific_gravity=g)
    if chosen == 'al_marhoun_1992':
        outside += _outside(chosen, temperature_f=t, bubblepoint_pressure_psia=pb,
                            solution_gor_scf_stb=rs, stock_tank_api=api, gas_specific_gravity=g)
    outside += extra
    # Gas gravity and Rsb that Standing's data do not reach; the other limits are inside them.
    standing = _DATA_RANGES['standing_1947']
    extrapolated = measured_pb is None and (
        g > standing['gas_specific_gravity'][1] or rsb > standing['solution_gor_scf_stb'][1])

    dead = bubble = live = None
    live_reasons = []
    bubble_reasons = [] if supplied_dead is not None else _outside(
        'ng_egbogah_1983', temperature_f=t, stock_tank_api=api)
    if not bubble_reasons:
        dead = _dead_viscosity(t, api) if supplied_dead is None else supplied_dead
        bubble_reasons = _outside(live_choice, temperature_f=t, pressure_psia=pb,
                                  solution_gor_scf_stb=rsb, stock_tank_api=api)
        def with_gas(dissolved):
            """Viscosity with that Rs, or None and the reason."""
            value = live_law(dead, dissolved)
            # Kartoatmodjo-Schmidt has an f**2 term and a negative constant.
            if live_choice == 'kartoatmodjo_schmidt_1991' and not 0 < value <= dead:
                return None, [f'{live_choice}: it gives {_number_text(value)} cP from a dead oil '
                              f'of {_number_text(dead)} cP, and gas in solution leaves a viscosity '
                              'above zero and no higher than that of the dead oil']
            return value, []

        if not bubble_reasons:
            bubble, bubble_reasons = with_gas(rsb)
        if p < pb:
            live_reasons = _outside(live_choice, temperature_f=t, pressure_psia=p,
                                    solution_gor_scf_stb=rs, stock_tank_api=api)
            if not live_reasons:
                live, live_reasons = with_gas(rs)
        elif p == pb:
            live = bubble
        elif bubble is not None and above_choice == 'bergman_2004':
            live_reasons = _outside('bergman_2004_viscosity', stock_tank_api=api,
                                    viscosity_cp=bubble)
            if not live_reasons:
                live = _positive(_bergman_viscosity(bubble, pb, p), 'viscosity_cp')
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

    # The warning was measured on Beggs-Robinson only.
    viscous = (live_choice == 'beggs_robinson_1975' and dead is not None
               and dead > _VISCOUS_DEAD_OIL_CP and (bubble, live) != (None, None))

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
    if above_choice == 'bergman_2004':
        viscosity_model = viscosity_model.replace('vazquez_beggs_eq14_19', 'bergman_2004').replace(
            'vazquez_beggs_eq15_19', 'bergman_2004')
    else:
        del data_ranges['bergman_2004_viscosity']
    if chosen != 'al_marhoun_1992':
        del data_ranges['al_marhoun_1992']
    if measured_pb is None:
        del data_ranges['velarde_1997']
    elif not standing_used:
        del data_ranges['standing_1947']
    if live_choice == 'beggs_robinson_1975':
        del data_ranges['kartoatmodjo_schmidt_1991']
    else:
        del data_ranges['beggs_robinson_1975']
        viscosity_model = viscosity_model.replace(
            'beggs_robinson_live_eq14_17', 'kartoatmodjo_schmidt_live').replace(
            'beggs_robinson_live_eq15_17', 'kartoatmodjo_schmidt_live').replace(
            'beggs_robinson', 'kartoatmodjo_schmidt')
    diagnostics = (('viscous_oil_may_read_low',) if viscous else ()) + (
        ('extrapolated_bubblepoint',) if extrapolated else ()) + (
        ('undersaturated_viscosity_may_read_high',)
        if above_choice == 'vazquez_beggs_1980' and live is not None
        and api <= _HEAVY_API and p - pb > _FAR_ABOVE_PSI else ())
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
        diagnostics=diagnostics,
        bubblepoint_model=('standing_1947' if measured_pb is None
                           else 'caller_supplied_pb_velarde_1997_rs'),
        data_ranges=data_ranges,
        standard_conditions=dict(pressure_psia=14.65, temperature_f=60.0),
        contract='pvt-oil-checked-state/v2')
