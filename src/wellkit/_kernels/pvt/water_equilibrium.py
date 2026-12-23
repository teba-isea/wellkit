"""Bounded McCain saturated volumes and derived integrated-Osif liquid branch."""
from ..._errors import _number_text
from dataclasses import dataclass
from math import exp, isfinite, log1p

from .water import (WaterInputError, volumetrics_mccain, solution_gas_mccain,
                    compressibility_above_bubble_point_osif)

__all__ = ["WaterEquilibrium", "equilibrium_mccain_osif"]


@dataclass(frozen=True)
class WaterEquilibrium:
    bw_rb_stb: float
    density_lbm_ft3: float
    stock_tank_density_lbm_ft3: float
    rsw_scf_stb: float
    salinity_mg_l: float
    regime: str
    bw_model: str
    standard_temperature_f: float = 60.0
    standard_pressure_psia: float = 14.65


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WaterInputError('invalid_number', name, value, 'a finite real number')
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise WaterInputError('invalid_number', name, value, 'a finite real number') from None
    if not isfinite(value):
        raise WaterInputError('invalid_number', name, value, 'a finite real number')
    return value


def equilibrium_mccain_osif(*, temperature_f, pressure_psia, salinity_weight_percent,
                            bubble_point_psia, salinity_basis) -> WaterEquilibrium:
    """Saturated Eq49 at p<=Pb; above Pb integrate liquid Cw, Eqs58b/59.

    Explicit basis: wt_percent_mccain_stock_density uses Eq52's standard brine
    density and Table1 to convert wt% to mg/L for Osif. 200–250 F, p=1000–10000
    psia, Pb=1000–5000 psia, 0–26 wt% AND converted salinity<=200000 mg/L.
    No external Cw, viscosity extrapolation, gas FVF or below-Pb total Cw.
    """
    fields = ('temperature_f', 'pressure_psia', 'salinity_weight_percent', 'bubble_point_psia')
    values = tuple(_number(v, field) for v, field in zip(
        (temperature_f, pressure_psia, salinity_weight_percent, bubble_point_psia), fields))
    for value, (lo, hi), field in zip(values, ((200.,250.), (1000.,10000.), (0.,26.), (1000.,5000.)), fields):
        if not lo <= value <= hi:
            raise WaterInputError('invalid_domain', field, value, f'from {_number_text(lo)} to {_number_text(hi)}, inclusive')
    if salinity_basis != 'wt_percent_mccain_stock_density':
        raise WaterInputError(
            'unsupported_salinity_basis', 'salinity_basis', salinity_basis,
            'wt_percent_mccain_stock_density',
        )
    t, p, s, pb = values
    saturated = volumetrics_mccain(temperature_f=t, pressure_psia=min(p,pb),
                                   salinity_weight_percent=s, gas_saturated=True)
    # Exact unit definitions: lbm->kg, ft->m, then kg/m3->g/cm3.
    stock_g_cm3 = saturated.stock_tank_density_lbm_ft3*(0.45359237/0.3048**3/1000)
    mg_l = stock_g_cm3*s*10000
    if not isfinite(mg_l) or mg_l > 200000:
        raise WaterInputError(
            'invalid_domain', 'converted_salinity_mg_l', mg_l,
            f"at most 200000, where Osif's data end; salinity_weight_percent {_number_text(s)} "
            'converts with the stock-tank brine density (McCain 1991, table 1 and eq. 52)',
        )
    if p <= pb:
        bw, density = saturated.bw_rb_stb, saturated.density_lbm_ft3
        regime, source = 'gas_saturated', 'mccain_eq49_at_pressure'
    else:
        cw_at_pb = compressibility_above_bubble_point_osif(
            temperature_f=t, pressure_psia=pb, salinity_mg_l=mg_l, bubble_point_psia=pb)
        # If Cw(p)=1/(a*p+c), integral_Pb^p Cw dp=log1p(a*(p-Pb)*Cw(Pb))/a.
        contraction = exp(-log1p(7.033*(p-pb)*cw_at_pb)/7.033)
        bw = saturated.bw_rb_stb*contraction
        density = saturated.stock_tank_density_lbm_ft3/bw
        regime, source = 'undersaturated', 'integrated_osif_eq59_from_pb'
    rsw = solution_gas_mccain(temperature_f=t, pressure_psia=p,
                               salinity_weight_percent=s, bubble_point_psia=pb)
    if not all(isfinite(v) and v > 0 for v in (bw, density)) or not isfinite(rsw) or rsw < 0:
        raise WaterInputError(
            'numeric_range', 'equilibrium_state', (bw, density, rsw),
            'finite positive Bw and density and nonnegative Rsw',
        )
    return WaterEquilibrium(bw, density, saturated.stock_tank_density_lbm_ft3,
                            rsw, mg_l, regime, source)
