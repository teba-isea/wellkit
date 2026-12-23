"""McCain (1991), SPE 18571, equations 49–65; see specs/pvt-water.md."""
from ..._errors import WellkitError

import math
from dataclasses import dataclass


class WaterInputError(WellkitError):
    """An invalid water-property input, with a stable machine-readable code."""

    def __init__(self, code: str, field: str):
        self.code = code
        self.field = field
        super().__init__(f"{code}: {field}")


def _number(value: float, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WaterInputError("INVALID_NUMBER", field)
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise WaterInputError("INVALID_NUMBER", field) from None
    if not math.isfinite(value):
        raise WaterInputError("INVALID_NUMBER", field)
    return value


def viscosity_mccain(*, temperature_f: float, pressure_psia: float,
                     salinity_weight_percent: float,
                     bubble_point_psia: float) -> float:
    """Return brine viscosity in cP for an explicitly liquid, undersaturated state.

    Contract: 100–167 °F, 14.6959487755–10000 psia, 0–26 wt% solids;
    pressure >= supplied bubble point >= 1 atm. No phase or Pb prediction.
    """
    t = _number(temperature_f, "temperature_f")
    p = _number(pressure_psia, "pressure_psia")
    s = _number(salinity_weight_percent, "salinity_weight_percent")
    pb = _number(bubble_point_psia, "bubble_point_psia")
    for value, low, high, field in (
        (t, 100.0, 167.0, "temperature_f"),
        (p, 14.6959487755, 10000.0, "pressure_psia"),
        (s, 0.0, 26.0, "salinity_weight_percent"),
        (pb, 14.6959487755, 10000.0, "bubble_point_psia"),
    ):
        if not low <= value <= high:
            raise WaterInputError("OUTSIDE_DOMAIN", field)
    if p < pb:
        raise WaterInputError("BELOW_BUBBLE_POINT", "pressure_psia")
    return _viscosity_mccain(t, p, s)


def _viscosity_mccain(t: float, p: float, s: float) -> float:
    """Evaluate equations 62–65 with temperature in °F, pressure in psia and salinity in wt%."""
    a = 109.574 - 8.40564*s + 0.313314*s**2 + 0.00872213*s**3
    b = (1.12166 - 0.0263951*s + 0.000679461*s**2
         + 0.0000547119*s**3 - 0.00000155586*s**4)
    atmospheric_cp = a * t**(-b)
    return atmospheric_cp * (0.9994 + 4.0295e-5*p + 3.1062e-9*p**2)


@dataclass(frozen=True)
class WaterVolumetrics:
    """McCain gas-saturated brine volumes and densities in explicit field units."""

    bw_rb_stb: float
    density_lbm_ft3: float
    stock_tank_density_lbm_ft3: float
    standard_temperature_f: float = 60.0
    standard_pressure_psia: float = 14.65


def volumetrics_mccain(*, temperature_f: float, pressure_psia: float,
                       salinity_weight_percent: float,
                       gas_saturated: bool) -> WaterVolumetrics:
    """Return Bw and density for gas-saturated brine (McCain 1991, eqs. 49–52).

    Restricted contract: 100–260 °F, 1000–5000 psia, 0–26 wt% dissolved
    solids. Stock-tank reference is 60 °F / 14.65 psia. The caller must
    establish gas saturation; this function does not predict phase state.
    """
    t = _number(temperature_f, "temperature_f")
    p = _number(pressure_psia, "pressure_psia")
    s = _number(salinity_weight_percent, "salinity_weight_percent")
    for value, low, high, field in (
        (t, 100.0, 260.0, "temperature_f"),
        (p, 1000.0, 5000.0, "pressure_psia"),
        (s, 0.0, 26.0, "salinity_weight_percent"),
    ):
        if not low <= value <= high:
            raise WaterInputError("OUTSIDE_DOMAIN", field)
    if gas_saturated is not True:
        raise WaterInputError("UNSUPPORTED_PHASE", "gas_saturated")
    thermal_change = -0.010001 + 0.000133391*t + 0.000000550654*t*t
    pressure_change = (-1.95301e-9*p*t - 1.72834e-13*p*p*t
                       - 3.58922e-7*p - 2.25341e-10*p*p)
    bw = (1.0 + pressure_change) * (1.0 + thermal_change)
    stock_density = 62.368 + 0.438603*s + 0.00160074*s*s
    return WaterVolumetrics(bw, stock_density / bw, stock_density)


def _solution_state(temperature_f, pressure_psia, salinity_weight_percent,
                    bubble_point_psia):
    fields = ("temperature_f", "pressure_psia", "salinity_weight_percent",
              "bubble_point_psia")
    values = tuple(_number(v, f) for v, f in zip(
        (temperature_f, pressure_psia, salinity_weight_percent, bubble_point_psia), fields))
    for value, (low, high), field in zip(
        values, ((100., 250.), (1000., 10000.), (0., 30.), (1000., 10000.)), fields
    ):
        if not low <= value <= high:
            raise WaterInputError("OUTSIDE_DOMAIN", field)
    return values


def _solution_coefficients(t, s):
    a = 8.15839 - 0.0612265*t + 0.000191663*t**2 - 2.1654e-7*t**3
    b = 0.0101021 - 7.44241e-5*t + 3.05553e-7*t**2 - 2.94883e-10*t**3
    c = -1e-7*(9.02505 - 0.130237*t + 8.53425e-4*t**2
               - 2.34122e-6*t**3 + 2.37049e-9*t**4)
    factor = 10.0**(-0.0840655*s*t**(-0.285854))
    return a, b, c, factor


def solution_gas_mccain(*, temperature_f: float, pressure_psia: float,
                        salinity_weight_percent: float,
                        bubble_point_psia: float) -> float:
    """Return Rsw in scf/STB at 60 °F / 14.65 psia; McCain eqs. 53–57.

    100–250 °F, 1000–10000 psia (including Pb), 0–30 wt% solids.
    Below/on Pb evaluate saturated Rsw at p; above Pb retain Rsw(Pb).
    """
    t, p, s, pb = _solution_state(temperature_f, pressure_psia,
                                 salinity_weight_percent, bubble_point_psia)
    a, b, c, factor = _solution_coefficients(t, s)
    effective_p = min(p, pb)
    return (a + b*effective_p + c*effective_p**2) * factor


def compressibility_above_bubble_point_osif(*, temperature_f: float,
        pressure_psia: float, salinity_mg_l: float, bubble_point_psia: float) -> float:
    """Return liquid Cw in psi^-1: Osif as reported by McCain eq. 59.

    200–270 °F, 1000–20000 psia (including Pb), 0–200000 mg/L solids.
    Only p >= Pb; no implicit conversion from wt% or below-Pb correction.
    """
    fields = ("temperature_f", "pressure_psia", "salinity_mg_l", "bubble_point_psia")
    values = tuple(_number(v, f) for v, f in zip(
        (temperature_f, pressure_psia, salinity_mg_l, bubble_point_psia), fields))
    for value, (low, high), field in zip(
        values, ((200., 270.), (1000., 20000.), (0., 200000.), (1000., 20000.)), fields
    ):
        if not low <= value <= high:
            raise WaterInputError("OUTSIDE_DOMAIN", field)
    t, p, s, pb = values
    if p < pb:
        raise WaterInputError("BELOW_BUBBLE_POINT", "pressure_psia")
    return 1.0 / (7.033*p + 0.5415*s - 537.0*t + 403300.0)


def compressibility_below_bubble_point_mccain(*, temperature_f: float,
        pressure_psia: float, salinity_weight_percent: float, bubble_point_psia: float,
        bw_rb_stb: float, bg_rb_scf: float, liquid_compressibility_per_psi: float) -> float:
    """Return Cw in psi^-1 below Pb using McCain eqs. 60–61.

    Requires external positive Bw, Bg and liquid compressibility at T,p.
    Bg is reservoir bbl per gas scf at 60 °F / 14.65 psia; Bw shares the
    stock-tank reference. No external property or salinity conversion is inferred.
    """
    t, p, s, pb = _solution_state(temperature_f, pressure_psia,
                                 salinity_weight_percent, bubble_point_psia)
    fields = ("bw_rb_stb", "bg_rb_scf", "liquid_compressibility_per_psi")
    values = tuple(_number(v, f) for v, f in zip(
        (bw_rb_stb, bg_rb_scf, liquid_compressibility_per_psi), fields))
    for value, field in zip(values, fields):
        if value <= 0.0:
            raise WaterInputError("OUTSIDE_DOMAIN", field)
    if p >= pb:
        raise WaterInputError("NOT_BELOW_BUBBLE_POINT", "pressure_psia")
    bw, bg, base = values
    _, b, c, factor = _solution_coefficients(t, s)
    slope = (b + 2.0*c*p) * factor
    result = base + (bg / bw) * slope
    if not math.isfinite(result):
        raise WaterInputError("NONFINITE_RESULT", "compressibility_per_psi")
    return result
