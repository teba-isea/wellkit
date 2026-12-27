"""Black-oil viscosity and co with explicit McCain (1991) phase branches."""

import math

from .oil_equilibrium import OilEquilibriumError, _fluid, _number, _pb, _positive, oil_equilibrium


def _dead_viscosity(t,api):
    exponent = 1.8653-.025086*api-.5644*math.log10(t)
    return _positive(math.expm1(math.log(10)*10**exponent),'dead_oil_viscosity_cp')


def _live_viscosity(dead,rs):
    a = 10.715*(rs+100)**(-.515)
    b = 5.44*(rs+150)**(-.338)
    return _positive(a*dead**b,'live_oil_viscosity_cp')


def _live_viscosity_kartoatmodjo(dead,rs):
    """Kartoatmodjo and Schmidt (1991), saturated oil; specs/pvt-oil-density.md.

    The value is not checked: far from its data it can exceed the dead oil or fall below zero.
    """
    f = (.2001+.8428*10**(-.000845*rs)) * dead**(.43+.5165*10**(-.00081*rs))
    return -.06821+.9824*f+.0004034*f*f


def _vazquez_beggs_k(values):
    """K of co = K/p, McCain (1991) equation 11."""
    return (-1433+5*values['solution_gor_at_bubblepoint_scf_stb']+17.2*values['temperature_f']
            -1180*values['gas_specific_gravity']+12.61*values['stock_tank_api'])/1e5


def _undersaturated_viscosity(at_bubblepoint,pb,p):
    """McCain (1991) equations 18-19."""
    exponent = 2.6*p**1.187*math.exp(-11.513-8.98e-5*p)
    return at_bubblepoint*math.exp(exponent*math.log1p((p-pb)/pb))


def _bergman_viscosity(at_bubblepoint,pb,p):
    """Bergman (2004), as printed by El-Banbi, Alzahabi and El-Maraghi (2018)."""
    x = math.log(at_bubblepoint)
    a = 6.5698e-7*x*x - 1.48211e-5*x + 2.27877e-4
    return at_bubblepoint*math.exp(a*(p-pb)**(2.24623e-2*x + 0.873204))


def oil_transport(fluid: dict, *, pressure_psia, phase: str,
                  gas_formation_volume_factor_rb_scf=None, gas_fvf_unit=None) -> dict:
    """Return a conditional coherent oil state, co and dead/live viscosity.

    Below Pb, require Bg in RB/scf for Martin's exact balance identity using
    derivatives of the existing Standing Rs/Bo. At/above Pb use positive K/p
    (Vazquez–Beggs); integrate it to Bob*(Pb/p)**K, never exp(-co(p)*delta_p).
    At Pb co is the explicitly labeled right limit. The input fluid and all
    previous APIs are unchanged. See specs/pvt-oil-transport.md for source gaps.
    """
    values = _fluid(fluid)
    p = _number(pressure_psia,'pressure_psia')
    bg = (None if gas_formation_volume_factor_rb_scf is None else
          _number(gas_formation_volume_factor_rb_scf,'gas_formation_volume_factor_rb_scf'))
    t,api,g,rsb = (values[key] for key in ('temperature_f','stock_tank_api',
                                         'gas_specific_gravity','solution_gor_at_bubblepoint_scf_stb'))
    if not 100 <= t <= 175:
        raise OilEquilibriumError('invalid_domain','temperature_f', t, 'from 100 to 175, inclusive')
    if not 130 <= p <= 5000:
        raise OilEquilibriumError('invalid_domain','pressure_psia', p, 'from 130 to 5000, inclusive')
    if bg is not None and not 0 < bg <= 1:
        raise OilEquilibriumError(
            'invalid_domain', 'gas_formation_volume_factor_rb_scf', bg,
            'greater than 0 and at most 1',
        )
    pb = _pb(values)
    if pb > 5000:
        raise OilEquilibriumError('invalid_domain','bubblepoint_pressure_psia', pb, 'at most 5000')
    expected = ('saturated_oil_with_free_gas' if p < pb else
                'bubblepoint' if p == pb else 'undersaturated_oil')
    if phase != expected:
        raise OilEquilibriumError('phase_mismatch','phase', phase, f'{expected}')
    if p < pb:
        if bg is None:
            raise OilEquilibriumError(
                'missing_gas_fvf', 'gas_formation_volume_factor_rb_scf', bg,
                'a gas volume factor in (0, 1] RB/scf below the bubble point',
            )
        if gas_fvf_unit != 'RB/scf':
            raise OilEquilibriumError('unit_mismatch','gas_fvf_unit', gas_fvf_unit, 'RB/scf')
    elif bg is not None or gas_fvf_unit is not None:
        raise OilEquilibriumError(
            'unused_gas_fvf', 'gas_formation_volume_factor_rb_scf', (bg, gas_fvf_unit),
            'None for both value and unit at or above bubble point',
        )
    dead = _dead_viscosity(t,api)
    at_pb = oil_equilibrium(fluid,pressure_psia=pb,phase='bubblepoint')
    bubble_viscosity = _live_viscosity(dead,rsb)
    if p < pb:
        state = oil_equilibrium(fluid,pressure_psia=p,phase=phase)
        rs,bo = state['solution_gor_scf_stb'],state['formation_volume_factor_rb_stb']
        oil_gravity = 141.5/(131.5+api)
        ratio = math.sqrt(g/oil_gravity)
        c = rs*ratio+1.25*t
        drs_dp = rs/(.83*(p+18.2*1.4))
        dbo_drs = .000144*c**.2*ratio
        co = (bg-dbo_drs)*drs_dp/bo
        viscosity = _live_viscosity(dead,rs)
        co_branch = 'martin_saturated_balance_eq10'
        bo_model = 'standing_eq4_5'
        viscosity_model = 'ng_egbogah_dead_beggs_robinson_live_eq14_17'
    else:
        k = _vazquez_beggs_k(values)
        if not math.isfinite(k) or k <= 0:
            raise OilEquilibriumError(
                'nonpositive_compressibility', 'vazquez_beggs_K', k,
                'finite and greater than 0',
            )
        co = k/p
        log_ratio = math.log1p((p-pb)/pb)
        bo = at_pb['formation_volume_factor_rb_stb']*math.exp(-k*log_ratio)
        rs = rsb
        viscosity = _undersaturated_viscosity(bubble_viscosity,pb,p)
        co_branch = 'vazquez_beggs_right_limit_eq11' if p == pb else 'vazquez_beggs_local_eq11'
        bo_model = 'integrated_vazquez_beggs_K_over_p'
        viscosity_model = 'ng_egbogah_beggs_robinson_vazquez_beggs_eq14_19'
    if not math.isfinite(co) or co <= 0:
        raise OilEquilibriumError(
            'nonpositive_compressibility', 'compressibility_per_psi', co,
            'finite and greater than 0',
        )
    return dict(bubblepoint_pressure_psia=pb,pressure_psia=p,temperature_f=t,phase=phase,
                solution_gor_scf_stb=rs,formation_volume_factor_rb_stb=_positive(bo,'formation_volume_factor_rb_stb'),
                dead_oil_viscosity_cp=dead,bubblepoint_viscosity_cp=bubble_viscosity,
                live_oil_viscosity_cp=_positive(viscosity,'live_oil_viscosity_cp'),
                compressibility_per_psi=co,compressibility_branch=co_branch,
                formation_volume_factor_model=bo_model,viscosity_model=viscosity_model,
                gas_formation_volume_factor_rb_scf=bg,
                standard_conditions=at_pb['standard_conditions'].copy(),
                units=dict(at_pb['units'],viscosity='cP',gas_fvf='RB/scf'))
