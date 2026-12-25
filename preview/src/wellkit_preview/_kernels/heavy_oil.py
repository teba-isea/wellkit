"""Heavy and extra-heavy oil: correlations fitted on such oils, each inside its data."""
import math

from .._errors import _ValueRejection, _number_text

# McCain (1991) eq. 52 without salt: the water that oil gravity 60/60 °F refers to.
_WATER_DENSITY_LBM_FT3 = 62.368
# McCain (1991) eq. 7: lbm/ft3 of oil per scf/STB of gas of gravity 1.
_GAS_MASS = .01357

_UNIT = dict(temperature_f='degF', pressure_psia='psia', bubblepoint_pressure_psia='psia',
             solution_gor_scf_stb='scf/STB', stock_tank_api='degAPI',
             gas_specific_gravity='(air = 1)', viscosity_cp='cP')


class OilEquilibriumError(_ValueRejection):
    """Rejected correlation input/state; ``code`` and ``field`` are stable."""


def _number(value, field):
    if type(value) not in (int,float):
        raise OilEquilibriumError('invalid_number',field, value, 'a finite real number')
    try:
        value = float(value)
    except OverflowError:
        raise OilEquilibriumError('invalid_number',field, value, 'a finite real number') from None
    if not math.isfinite(value):
        raise OilEquilibriumError('invalid_number',field, value, 'a finite real number')
    return value


def _positive(value, field):
    if not math.isfinite(value) or value <= 0:
        raise OilEquilibriumError('numeric_range',field, value, 'finite and representable')
    return value


def measured_dead_viscosity(value):
    """A dead-oil viscosity from the caller: finite and positive."""
    value = _number(value, 'dead_oil_viscosity_cp')
    if value <= 0:
        raise OilEquilibriumError('invalid_domain', 'dead_oil_viscosity_cp', value,
                                  'greater than 0', unit='cP')
    return value


EXTRA_HEAVY = 'de_ghetto_1995_extra_heavy'
HEAVY = 'de_ghetto_1995_heavy'

# Extremes of the measured samples of each class; stock_tank_api is the class itself.
# co is printed for both classes together.
_SETS = {
    EXTRA_HEAVY: dict(
        stock_tank_api=(6.0, 10.0), temperature_f=(147.9, 221.7),
        gas_specific_gravity=(0.675, 1.491), solution_gor_scf_stb=(18.82, 486.9),
        bubblepoint_pressure_psia=(249.47, 4021.96), pressure_psia=(249.47, 5519.0),
        dead_oil_viscosity_cp=(116.3, 1386.9), bubblepoint_viscosity_cp=(12.2, 295.9),
        undersaturated_viscosity_cp=(12.6, 354.6), compressibility_per_psi=(3.02e-6, 42.9e-6)),
    HEAVY: dict(
        stock_tank_api=(10.0, 22.3), temperature_f=(131.4, 250.7),
        gas_specific_gravity=(0.714, 1.517), solution_gor_scf_stb=(17.31, 640.25),
        bubblepoint_pressure_psia=(208.86, 3769.59), pressure_psia=(208.86, 7412.0),
        dead_oil_viscosity_cp=(7.7, 438.1), bubblepoint_viscosity_cp=(2.1, 87.7),
        undersaturated_viscosity_cp=(2.4, 126.3), compressibility_per_psi=(3.02e-6, 42.9e-6)),
}
_SHARED = {
    'al_shammasi_1999': dict(
        stock_tank_api=(6.0, 63.7), temperature_f=(74.0, 342.0),
        gas_specific_gravity=(0.51, 3.44), solution_gor_scf_stb=(6.0, 3299.0)),
    'bergman_sutton_2007': dict(
        stock_tank_api=(6.0, 61.7), temperature_f=(63.0, 342.0), solution_gor_scf_stb=(3.0, 6525.0),
        dead_oil_viscosity_cp=(0.21, 4277.0), bubblepoint_viscosity_cp=(0.045, 3285.0)),
}
_UNITS = _UNIT | dict(
    dead_oil_viscosity_cp='cP', bubblepoint_viscosity_cp='cP', undersaturated_viscosity_cp='cP',
    compressibility_per_psi='1/psi')


def _choice(value, field, names):
    if not isinstance(value, str) or value not in names:
        raise OilEquilibriumError('invalid_option', field, value, 'one of ' + ', '.join(names))
    return value


def _reason(correlation, ranges, field, value):
    """Why a value is outside the data of a correlation, or None."""
    low, high = ranges[field]
    if low <= value <= high:
        return None
    side, limit = ('below its lower', low) if value < low else ('above its upper', high)
    unit = _UNITS[field]
    return (f'{correlation}: {field} = {_number_text(value)} {unit} is {side} data limit of '
            f'{_number_text(limit)} {unit}')


def _inside(correlation, ranges, field, value, name=None):
    """Refuse a value outside the data. The heavy class excludes 10 degAPI itself."""
    low, high = ranges[field]
    excluded = correlation == HEAVY and field == 'stock_tank_api' and value == low
    if low <= value <= high and not excluded:
        return
    unit = _UNITS[field]
    expected = (f'{"above" if correlation == HEAVY and field == "stock_tank_api" else "from"} '
                f'{_number_text(low)} to {_number_text(high)}, the data of {correlation}')
    if field == 'stock_tank_api' and correlation == HEAVY and value <= low:
        expected += f'. {EXTRA_HEAVY} covers 6 to 10 degAPI'
    if field == 'stock_tank_api' and correlation == EXTRA_HEAVY and value > high:
        expected += f'. {HEAVY} covers above 10 to 22.3 degAPI'
    raise OilEquilibriumError('invalid_domain', name or field, value, expected, unit=unit)


def _dead(correlation, t, api):
    if correlation == EXTRA_HEAVY:
        exponent = 10**(1.90296 - .012619*api - .61748*math.log10(t))
    else:
        exponent = 10**(2.06492 - .0179*api - .70226*math.log10(t))
    return _positive(math.expm1(math.log(10)*exponent), 'dead_oil_viscosity_cp')


def _solution_gor(name, p, t, api, g):
    if name == EXTRA_HEAVY:
        return g * (p/10.7025 * 10**(.0169*api - .00156*t))**1.1128
    return g * p**1.2057/56.434 * 10**(10.9267*api/(t + 459.67))


def _bubblepoint(name, rs, t, api, g):
    """The solution-gas equation of the same set, solved for pressure."""
    if name == EXTRA_HEAVY:
        return 10.7025 * (rs/g)**(1/1.1128) * 10**(.00156*t - .0169*api)
    return (56.434*rs/g * 10**(-10.9267*api/(t + 459.67)))**(1/1.2057)


def _volume_factor(rs, t, oil_gravity, g):
    """Al-Shammasi (1999)."""
    return (1 + 5.53e-7*rs*(t - 60) + .000181*rs/oil_gravity
            + .000449*(t - 60)/oil_gravity + .000206*rs*g/oil_gravity)


def _saturated_viscosity(dead, rs):
    """Bergman and Sutton (2007), equations 4 to 6. Equals the dead oil at Rs = 0."""
    a = 1/(1 + (rs/344.198)**.855344)
    b = .382323 + (1 - .382323)/(1 + (rs/567.953)**.819326)
    return a*dead**b


def _undersaturated(name, at_bubblepoint, dead, p, pb, api):
    if name == EXTRA_HEAVY:
        slope = 10**-2.19 * dead**1.055 * pb**.3132 / 10**(.0099*api)
        return at_bubblepoint - (1 - p/pb)*slope
    return (.9886*at_bubblepoint + .002763*(p - pb)
            * (-.01153*at_bubblepoint**1.7933 + .0316*at_bubblepoint**1.5939))


def _compressibility_k(name, rsb, t, api, g):
    """K of co = K/p."""
    if name == EXTRA_HEAVY:
        return (-889.6 + 3.1374*rsb + 20*t - 627.3*g - 81.4476*api)/1e5
    return (-2841.8 + 2.9646*rsb + 25.5439*t - 1230.5*g + 41.91*api)/1e5


def heavy_oil_state(*, temperature_f, stock_tank_api, gas_specific_gravity,
                    solution_gor_at_bubblepoint_scf_stb, pressure_psia, correlation_set,
                    dead_oil_viscosity_cp=None, above_bubblepoint_compressibility_per_psi=None):
    """Heavy-oil properties at one pressure. See specs/pvt-heavy-oil.md."""
    name = _choice(correlation_set, 'correlation_set', _SETS)
    data = _SETS[name]
    t = _number(temperature_f, 'temperature_f')
    api = _number(stock_tank_api, 'stock_tank_api')
    g = _number(gas_specific_gravity, 'gas_specific_gravity')
    rsb = _number(solution_gor_at_bubblepoint_scf_stb, 'solution_gor_at_bubblepoint_scf_stb')
    p = _number(pressure_psia, 'pressure_psia')
    _inside(name, data, 'stock_tank_api', api)
    _inside(name, data, 'temperature_f', t)
    _inside(name, data, 'gas_specific_gravity', g)
    _inside(name, data, 'solution_gor_scf_stb', rsb, 'solution_gor_at_bubblepoint_scf_stb')
    _inside(name, data, 'pressure_psia', p)
    supplied_dead = dead_oil_viscosity_cp
    if supplied_dead is not None:
        supplied_dead = measured_dead_viscosity(supplied_dead)
    supplied_co = above_bubblepoint_compressibility_per_psi
    if supplied_co is not None:
        supplied_co = _number(supplied_co, 'above_bubblepoint_compressibility_per_psi')
        if not 0 <= supplied_co <= .001:
            raise OilEquilibriumError(
                'invalid_domain', 'above_bubblepoint_compressibility_per_psi', supplied_co,
                'from 0 to 0.001, inclusive', unit='1/psi')
    pb = _positive(_bubblepoint(name, rsb, t, api, g), 'bubblepoint_pressure_psia')
    _inside(name, data, 'bubblepoint_pressure_psia', pb)
    if supplied_co is not None and p <= pb:
        raise OilEquilibriumError(
            'unused_compressibility', 'above_bubblepoint_compressibility_per_psi', supplied_co,
            'None at or below the bubble point')

    used, reasons = {'bubblepoint_pressure_psia': name}, {}
    oil_gravity = 141.5/(131.5 + api)

    rs = rsb
    if p < pb:
        rs = _positive(_solution_gor(name, p, t, api, g), 'solution_gor_scf_stb')
        reason = _reason(name, data, 'solution_gor_scf_stb', rs)
        if reason:
            rs, reasons['solution_gor_scf_stb'] = None, reason
        else:
            used['solution_gor_scf_stb'] = name
    else:
        used['solution_gor_scf_stb'] = 'caller_supplied'

    co = None
    if p < pb:
        reasons['compressibility_per_psi'] = (
            f'{name}: compressibility_per_psi is only for oil at or above the bubble point')
    elif supplied_co is not None:
        co, used['compressibility_per_psi'] = supplied_co, 'caller_supplied'
    else:
        k = _compressibility_k(name, rsb, t, api, g)
        reason = _reason(name, data, 'compressibility_per_psi', k/p)
        if reason:
            reasons['compressibility_per_psi'] = reason
        else:
            co, used['compressibility_per_psi'] = k/p, name

    bo = density = None
    if p <= pb:
        cause = reasons.get('solution_gor_scf_stb')
    else:
        cause = reasons.get('compressibility_per_psi')
        if not cause and supplied_co is None:
            # Bo integrates K/p from Pb, where it is largest: that end must be in the data too.
            cause = _reason(name, data, 'compressibility_per_psi', k/pb)
            if cause:
                cause += f', at the bubble point of {_number_text(pb)} psia'
    if cause:
        reasons['formation_volume_factor_rb_stb'] = reasons['density_lbm_ft3'] = cause
    else:
        bo = _volume_factor(rs, t, oil_gravity, g)
        used['formation_volume_factor_rb_stb'] = 'al_shammasi_1999'
        if p > pb:
            bo *= (math.exp(-supplied_co*(p - pb)) if supplied_co is not None
                   else math.exp(-k*math.log1p((p - pb)/pb)))
        density = (_WATER_DENSITY_LBM_FT3*oil_gravity + _GAS_MASS*rs*g)/bo
        used['density_lbm_ft3'] = 'mccain_1991_mass_balance'

    dead = supplied_dead
    used['dead_oil_viscosity_cp'] = 'caller_supplied'
    if dead is None:
        dead, used['dead_oil_viscosity_cp'] = _dead(name, t, api), name

    def saturated(gas):
        shared = _SHARED['bergman_sutton_2007']
        reason = _reason('bergman_sutton_2007', shared, 'dead_oil_viscosity_cp', dead)
        value = None if reason else _saturated_viscosity(dead, gas)
        reason = reason or _reason('bergman_sutton_2007', shared, 'bubblepoint_viscosity_cp', value)
        return (None, reason) if reason else (value, None)

    bubble, bubble_reason = saturated(rsb)
    if bubble_reason:
        reasons['bubblepoint_viscosity_cp'] = bubble_reason
    else:
        used['bubblepoint_viscosity_cp'] = 'bergman_sutton_2007'
    if p <= pb:
        live, reason = ((None, reasons['solution_gor_scf_stb']) if rs is None else saturated(rs))
        model = 'bergman_sutton_2007'
    else:
        live, reason, model = None, bubble_reason, name
        if name == EXTRA_HEAVY:
            reason = reason or _reason(name, data, 'dead_oil_viscosity_cp', dead)
        reason = reason or _reason(name, data, 'bubblepoint_viscosity_cp', bubble)
        if not reason:
            live = _undersaturated(name, bubble, dead, p, pb, api)
            reason = _reason(name, data, 'undersaturated_viscosity_cp', live)
    if reason:
        live, reasons['viscosity_cp'] = None, reason
    else:
        used['viscosity_cp'] = model

    return dict(
        phase=('saturated_oil_with_free_gas' if p < pb else
               'bubblepoint' if p == pb else 'undersaturated_oil'),
        pressure_psia=p, temperature_f=t, stock_tank_api=api, bubblepoint_pressure_psia=pb,
        solution_gor_scf_stb=rs, formation_volume_factor_rb_stb=bo, density_lbm_ft3=density,
        compressibility_per_psi=co, dead_oil_viscosity_cp=dead, bubblepoint_viscosity_cp=bubble,
        viscosity_cp=live, correlation_set=name, correlations=used, unavailable_reasons=reasons,
        data_ranges={key: dict(ranges) for key, ranges in ({name: data} | _SHARED).items()},
        standard_conditions=dict(pressure_psia=14.65, temperature_f=60.0),
        contract='pvt-heavy-oil/v1')
