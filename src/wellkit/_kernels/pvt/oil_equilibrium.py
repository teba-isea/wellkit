"""Partial black-oil equilibrium: McCain (1991), Standing equations 2–6."""
from ..._errors import _ValueRejection, _number_text

from dataclasses import dataclass
import math


class OilEquilibriumError(_ValueRejection):
    """Rejected correlation input/state; ``code`` and ``field`` are stable."""



_UNITS = dict(pressure='psia', temperature='degF', solution_gor='scf/STB',
              formation_volume_factor='RB/STB', gas_gravity='air=1',
              oil_gravity='API', compressibility='1/psi')
_FIELDS = {'fluid_kind','temperature_f','stock_tank_api','gas_specific_gravity',
           'solution_gor_at_bubblepoint_scf_stb','standard_pressure_psia',
           'standard_temperature_f','units'}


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


def _fluid(fluid, *, api_high=None, gas_high=.95, rs_high=1425):
    """Validate the mapping. ``api_high`` None is the kernels' own limit, 16.5 <= API < 45."""
    if not isinstance(fluid,dict) or set(fluid) != _FIELDS:
        raise OilEquilibriumError('invalid_fluid','fluid', fluid, 'a black-oil property mapping')
    if fluid['fluid_kind'] != 'black_oil':
        raise OilEquilibriumError('unsupported_fluid','fluid_kind', fluid['fluid_kind'], 'black_oil')
    if fluid['units'] != _UNITS:
        raise OilEquilibriumError('unit_mismatch','units', fluid['units'], f'{_UNITS}')
    keys = ('temperature_f','stock_tank_api','gas_specific_gravity',
            'solution_gor_at_bubblepoint_scf_stb','standard_pressure_psia','standard_temperature_f')
    result = {key:_number(fluid[key],key) for key in keys}
    if result['standard_pressure_psia'] != 14.65 or result['standard_temperature_f'] != 60:
        raise OilEquilibriumError(
            'standard_condition_mismatch',
            'standard_conditions',
            (result['standard_pressure_psia'], result['standard_temperature_f']),
            '14.65 psia and 60 °F',
        )
    for key,lo,hi in (('temperature_f',100,325),('stock_tank_api',16.5,api_high or 45),
                      ('gas_specific_gravity',.59,gas_high),
                      ('solution_gor_at_bubblepoint_scf_stb',20,rs_high)):
        value = result[key]
        if not lo <= value <= hi:
            expected = f'from {_number_text(lo)} to {_number_text(hi)}, inclusive'
            if key == 'stock_tank_api' and value < lo:
                expected += ('. For a heavier oil use wellkit.heavy_oil.state with a measured '
                             'dead oil viscosity')
            raise OilEquilibriumError('invalid_domain', key, value, expected)
        if key == 'stock_tank_api' and api_high is None and value == 45:
            raise OilEquilibriumError('invalid_domain', key, value, f'from {_number_text(lo)} to {_number_text(hi)}, excluding 45')
    return result


def _pb(fluid):
    t,api,g,rs = (fluid[k] for k in ('temperature_f','stock_tank_api',
                                    'gas_specific_gravity','solution_gor_at_bubblepoint_scf_stb'))
    cpb = (rs/g)**.83 * 10**(.00091*t-.0125*api)
    pb = _positive(18.2*(cpb-1.4),'bubblepoint_pressure_psia')
    if not 130 <= pb <= 7000:
        raise OilEquilibriumError(
            'invalid_domain', 'bubblepoint_pressure_psia', pb,
            'from 130 to 7000, inclusive',
        )
    return pb


def _bo(rs,fluid):
    oil_gravity = 141.5/(131.5+fluid['stock_tank_api'])
    c = rs*math.sqrt(fluid['gas_specific_gravity']/oil_gravity)+1.25*fluid['temperature_f']
    return _positive(.9759+.000120*c**1.2,'formation_volume_factor_rb_stb')


@dataclass(frozen=True, kw_only=True)
class BlackOil:
    """Standing black-oil inputs; standard state 14.65 psia and 60 degF."""
    temperature_f: float
    stock_tank_api: float
    gas_specific_gravity: float
    solution_gor_at_bubblepoint_scf_stb: float


def black_oil_fluid(oil: BlackOil) -> dict:
    """Return the fluid mapping the oil kernels validate."""
    if not isinstance(oil, BlackOil):
        raise OilEquilibriumError('invalid_fluid', 'fluid', oil, 'a BlackOil')
    return dict(fluid_kind='black_oil', temperature_f=oil.temperature_f,
                stock_tank_api=oil.stock_tank_api, gas_specific_gravity=oil.gas_specific_gravity,
                solution_gor_at_bubblepoint_scf_stb=oil.solution_gor_at_bubblepoint_scf_stb,
                standard_pressure_psia=14.65, standard_temperature_f=60.0, units=_UNITS.copy())


def bubblepoint_pressure(fluid: dict) -> float:
    """Standing Pb in psia as printed in McCain (1991) equations 2–3.

    See specs/pvt-oil-equilibrium.md for explicit field units, reference
    convention, restricted input window and the limits of source evidence.
    """
    return _pb(_fluid(fluid))


def oil_equilibrium(fluid: dict, *, pressure_psia, phase: str,
                    above_pb_compressibility_per_psi=None) -> dict:
    """Estimate Pb/Rs/Bo with an explicit phase relative to correlated Pb.

    Below Pb: invert equations 2–3, then equations 4–5. At Pb use supplied Rsb.
    Above Pb: hold Rsb and require caller-supplied constant isothermal co for
    equation 6; this module does not correlate co or viscosity. No tolerance
    shifts pressure across Pb. Only the oil-liquid properties are returned.
    """
    values = _fluid(fluid)
    p = _number(pressure_psia,'pressure_psia')
    co = (None if above_pb_compressibility_per_psi is None else
          _number(above_pb_compressibility_per_psi,'above_pb_compressibility_per_psi'))
    if not 130 <= p <= 7000:
        raise OilEquilibriumError('invalid_domain','pressure_psia', p, 'from 130 to 7000, inclusive')
    if co is not None and not 0 <= co <= .001:
        raise OilEquilibriumError(
            'invalid_domain', 'above_pb_compressibility_per_psi', co,
            'from 0 to 0.001, inclusive',
        )
    pb = _pb(values)
    expected_phase = ('saturated_oil_with_free_gas' if p < pb else
                      'bubblepoint' if p == pb else 'undersaturated_oil')
    if phase != expected_phase:
        raise OilEquilibriumError('phase_mismatch','phase', phase, f'{expected_phase}')
    if p > pb and co is None:
        raise OilEquilibriumError(
            'missing_compressibility', 'above_pb_compressibility_per_psi', co,
            'a value from 0 to 0.001 1/psi above the bubble point',
        )
    if p <= pb and co is not None:
        raise OilEquilibriumError(
            'unused_compressibility', 'above_pb_compressibility_per_psi', co,
            'None at or below the bubble point',
        )
    rsb = values['solution_gor_at_bubblepoint_scf_stb']
    if p < pb:
        base = (p/18.2+1.4)*10**(.0125*values['stock_tank_api']-.00091*values['temperature_f'])
        rs = _positive(values['gas_specific_gravity']*base**(1/.83),'solution_gor_scf_stb')
        bo = _bo(rs,values)
    else:
        rs = rsb
        bob = _bo(rsb,values)
        bo = bob if p == pb else _positive(bob*math.exp(-co*(p-pb)),'formation_volume_factor_rb_stb')
    return dict(correlation='standing_as_printed_mccain_1991_eq2_6',
                bubblepoint_pressure_psia=pb, solution_gor_scf_stb=rs,
                formation_volume_factor_rb_stb=bo, pressure_psia=p,
                temperature_f=values['temperature_f'], phase=phase, units=_UNITS.copy(),
                standard_conditions=dict(pressure_psia=14.65,temperature_f=60.0),
                compressibility_source=None if p <= pb else 'caller_supplied_constant_isothermal')
