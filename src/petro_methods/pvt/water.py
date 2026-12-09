"""McCain (1991), SPE 18571, equations 62–65; see specs/pvt-water.md."""

import math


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
