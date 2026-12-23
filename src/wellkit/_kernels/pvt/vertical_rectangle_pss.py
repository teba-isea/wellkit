"""Centered small-radius vertical line-source PSS in a closed rectangle."""
from dataclasses import dataclass, field
from decimal import Context, Decimal
from fractions import Fraction
from math import exp, fsum, inf, isfinite, log, pi, sqrt, ulp
from sys import float_info

from .pss_material_balance import pss_material_balance
from .well_rejection import WellRejection, finite, number

__all__ = ["RectanglePSSError", "CenteredRectanglePSS"]
_EULER = 0.5772156649015328606


class RectanglePSSError(WellRejection):
    pass


def _positive_result(value: Fraction, code: str, name: str, unit: str) -> float:
    try:
        rounded = float(value)
    except OverflowError:
        rounded = inf
    if isfinite(rounded) and rounded > 0:
        return rounded
    shown = Context(prec=6).divide(Decimal(value.numerator), Decimal(value.denominator))
    raise RectanglePSSError(
        code,
        f"{name} must round to a float from {ulp(0.0)} through {float_info.max}, got {shown:.6g}",
        field=name, unit=unit,
    )


@dataclass(frozen=True)
class CenteredRectanglePSS:
    permeability_m2: float
    thickness_m: float
    viscosity_pa_s: float
    well_radius_m: float
    side_x_m: float
    side_y_m: float
    skin: float
    context: str
    permeability_unit: str
    length_unit: str
    viscosity_unit: str
    area_m2: float = field(init=False)
    aspect_ratio: float = field(init=False)
    equal_area_radius_m: float = field(init=False)
    dietz_shape_factor: float = field(init=False)
    geometric_resistance: float = field(init=False)
    total_resistance: float = field(init=False)
    productivity_m3_per_pa_s: float = field(init=False)

    def __post_init__(self):
        if self.context != "closed_rectangle_centered_line_source_single_phase_pss":
            raise RectanglePSSError("unsupported_context")
        if (self.permeability_unit, self.length_unit, self.viscosity_unit) != ("m2", "m", "Pa*s"):
            raise RectanglePSSError("unsupported_units")
        for name, unit in (("permeability_m2", "m2"), ("thickness_m", "m"),
                           ("viscosity_pa_s", "Pa*s"), ("well_radius_m", "m"),
                           ("side_x_m", "m"), ("side_y_m", "m")):
            value = number(getattr(self, name), RectanglePSSError, name, unit)
            object.__setattr__(self, name, value)
        skin = number(self.skin, RectanglePSSError, "skin", "dimensionless", positive=False)
        object.__setattr__(self, "skin", skin)
        short, long = sorted((self.side_x_m, self.side_y_m))
        ratio = Fraction(long)/Fraction(short)
        if ratio > 4:
            raise RectanglePSSError("unsupported_aspect_ratio",
                                    f"long side divided by short side must be <= 4, got {long / short:g}",
                                    value=finite(long / short), unit="dimensionless", limit=4)
        radius_ratio = self.well_radius_m / short
        if radius_ratio > 1e-3:
            raise RectanglePSSError("well_not_small",
                                    f"well radius divided by short side must be <= 0.001, got {radius_ratio:g}",
                                    field="well_radius_m", value=radius_ratio,
                                    unit="dimensionless", limit=1e-3)
        aspect = float(ratio)
        area = _positive_result(Fraction(short)*Fraction(long), "area_range", "area_m2", "m2")
        # Centered specialization of the published rectangular influence function.
        q = exp(-2*pi*aspect)
        correction = fsum(q**n/(n*(1-q**n)) for n in range(1, 17))
        log_ca = log(16*pi*pi*aspect)-_EULER-pi*aspect/3-4*correction
        ca = exp(log_ca)
        geometric = .5*(log(4)+log(short)+log(long)-_EULER-log_ca-2*log(self.well_radius_m))
        total = float(Fraction(geometric)+Fraction(skin))
        if not isfinite(total) or total <= 0:
            raise RectanglePSSError("nonpositive_resistance",
                                    f"geometric resistance plus skin must be finite and > 0, got {total}",
                                    field="skin", value=finite(total), unit="dimensionless",
                                    limit=0.0)
        exact = (Fraction(2*pi)*Fraction(self.permeability_m2)*Fraction(self.thickness_m)
                 / (Fraction(self.viscosity_pa_s)*Fraction(total)))
        productivity = _positive_result(exact, "productivity_range", "productivity_m3_per_pa_s",
                                        "m3/(Pa*s)")
        for name, value in (("area_m2", area), ("aspect_ratio", aspect),
            ("equal_area_radius_m", sqrt(area)/sqrt(pi)), ("dietz_shape_factor", ca),
            ("geometric_resistance", geometric), ("total_resistance", total),
            ("productivity_m3_per_pa_s", productivity)):
            object.__setattr__(self, name, value)

    def forecast(self, times_s, *, initial_pressure_pa, bottomhole_pressure_pa,
                 storage_m3_per_pa, pressure_unit, volume_unit, time_unit):
        """Public closed-tank #59 composition, not an exact transient PDE solution."""
        return pss_material_balance(times_s, initial_pressure_pa=initial_pressure_pa,
            bottomhole_pressure_pa=bottomhole_pressure_pa, storage_m3_per_pa=storage_m3_per_pa,
            productivity_m3_per_pa_s=self.productivity_m3_per_pa_s,
            pressure_unit=pressure_unit, volume_unit=volume_unit, time_unit=time_unit)
