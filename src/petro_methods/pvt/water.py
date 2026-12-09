"""McCain (1991), SPE 18571, equations 49–52 and 62–65; see specs/pvt-water.md."""

import math
from dataclasses import dataclass


class WaterInputError(ValueError):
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
    a = 109.574 - 8.40564*s + 0.313314*s**2 + 0.00872213*s**3
    b = (1.12166 - 0.0263951*s + 0.000679461*s**2
         + 0.0000547119*s**3 - 0.00000155586*s**4)
    atmospheric_cp = a * t**(-b)
    return atmospheric_cp * (0.994 + 4.0295e-5*p + 3.1062e-9*p**2)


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
