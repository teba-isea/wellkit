"""Public records of the Fetkovich type curves. Imports no numerical dependency.

Contract: specs/fetkovich-type-curves.md.
"""
from dataclasses import dataclass
from math import isfinite

from ..._errors import _ValueRejection

_T_DD = (1e-4, 100.0)
_STEM_RATIOS = (2.0, 1e5)


class FetkovichCurveError(_ValueRejection):
    """A rejected type-curve or match input."""


def _number(value, field, low, high, *, open_low=False, unit="dimensionless"):
    """A finite number from low (excluded when open_low) to high."""
    expected = f"a finite number {'above' if open_low else 'from'} {low:g}" + (
        "" if high is None else f" to {high:g}")
    out = None
    if type(value) in (int, float):
        try:
            out = float(value)
        except OverflowError:
            pass
    if out is None or not isfinite(out):
        raise FetkovichCurveError("invalid_number", field, value, expected, unit=unit)
    if out < low or (open_low and out == low) or (high is not None and out > high):
        raise FetkovichCurveError("invalid_domain", field, value, expected, unit=unit)
    return out


@dataclass(frozen=True)
class FetkovichStem:
    """One curve of the plate: a closed circle r_e/r_w joined to the depletion stem b.

    b = 0 is the closed-circle solution itself. For b > 0 it is followed down to the Arps curve
    b, which holds from there on: an empirical junction, as on the printed plate. That tail is not
    a material balance: its integral can exceed what the closed circle holds, and is refused there.
    """
    re_over_rw: float
    b: float = 0.0

    def __post_init__(self):
        object.__setattr__(self, "re_over_rw", _number(self.re_over_rw, "re_over_rw", *_STEM_RATIOS))
        object.__setattr__(self, "b", _number(self.b, "b", 0.0, 1.0))

    @property
    def junction_t_dd(self) -> float | None:
        """t_Dd from which the Arps stem holds; None when the closed circle holds everywhere."""
        if self.b == 0:
            return None
        from .fetkovich_match import _join

        return _join(self.re_over_rw, self.b)

    def _values(self, t_dd):
        t_dd = _number(t_dd, "t_dd", *_T_DD)
        from .fetkovich_match import _stem_values

        return _stem_values(self.re_over_rw, self.b, self.junction_t_dd, t_dd)

    def rate_dd(self, t_dd: float) -> float:
        """q_Dd at t_Dd, from 1e-4 to 100."""
        return self._values(t_dd)[0]

    def cumulative_dd(self, t_dd: float) -> float:
        """Integral of q_Dd from 0 to t_Dd: the fraction of the circle's fluid produced when b = 0.

        With b > 0 it is the integral of an empirical curve. It is refused once it passes 1, which
        would be more than the closed circle holds.
        """
        total = self._values(t_dd)[1]
        if self.b > 0 and total > 1.0:
            raise FetkovichCurveError(
                "beyond_reservoir_volume", "t_dd", t_dd,
                "a t_Dd at which a stem with b > 0 has not produced more than the closed circle "
                "holds", unit="dimensionless")
        return total


@dataclass(frozen=True, kw_only=True)
class FetkovichReservoir:
    """Properties that turn a match into permeability, radii and oil in place."""
    thickness_ft: float
    porosity: float
    viscosity_cp: float
    total_compressibility_per_psi: float
    formation_volume_factor_rb_stb: float
    initial_pressure_psia: float
    bottomhole_pressure_psia: float
    wellbore_radius_ft: float
    water_saturation: float

    def __post_init__(self):
        for name, high in (("thickness_ft", None), ("porosity", 1.0), ("viscosity_cp", None),
                           ("total_compressibility_per_psi", None),
                           ("formation_volume_factor_rb_stb", None),
                           ("initial_pressure_psia", None), ("wellbore_radius_ft", None)):
            object.__setattr__(self, name, _number(
                getattr(self, name), name, 0.0, high, open_low=True, unit=""))
        object.__setattr__(self, "bottomhole_pressure_psia", _number(
            self.bottomhole_pressure_psia, "bottomhole_pressure_psia", 0.0, None, unit="psia"))
        object.__setattr__(self, "water_saturation", _number(
            self.water_saturation, "water_saturation", 0.0, 0.999))
        drop = self.initial_pressure_psia - self.bottomhole_pressure_psia
        if not 0 < self.total_compressibility_per_psi * drop <= 0.1:
            raise FetkovichCurveError(
                "invalid_domain", "bottomhole_pressure_psia", self.bottomhole_pressure_psia,
                "below the initial pressure, with compressibility times drawdown at most 0.1",
                unit="psia")


@dataclass(frozen=True)
class Estimate:
    """The range the data allow, and the best value unless the range is too wide to name one."""
    value: float | None
    low: float
    high: float


@dataclass(frozen=True)
class FetkovichFit:
    status: str
    coverage: str
    re_over_rw: Estimate | None
    b: Estimate | None
    rate_match_bbl_day: Estimate | None
    time_match_days: Estimate | None
    permeability_md: Estimate | None
    skin: Estimate | None
    effective_wellbore_radius_ft: Estimate | None
    drainage_radius_ft: Estimate | None
    drainage_area_acres: Estimate | None
    oil_in_place_stb: Estimate | None
    stem: FetkovichStem | None
    log_rmse: float
    undetermined: tuple[str, ...]
    diagnostics: tuple[str, ...]
