"""How water displaces oil along a line: fractional flow, the front and the recovery.

``linear_waterflood`` applies Buckley-Leverett theory with Welge's tangent to relative
permeability curves that you give. It describes one homogeneous, horizontal, linear path. It
knows nothing of layers, well patterns, gravity or fingers, and it recommends no injection.
"""
from dataclasses import dataclass
from math import exp, log
from typing import Literal

from ._errors import WellkitError
from ._kernels.waterflood import Row, front, later_fronts, outlet
from ._validation import _iterable
from ._boundary import public as _public
from .well import _number, _rejection

__stability__ = "stable"

__all__ = ["RelativePermeabilityPoint", "FloodEstimate", "FloodPoint", "LinearWaterflood",
           "linear_waterflood"]

# The highest oil to water viscosity ratio of the floods in specs/linear-waterflood.md.
_COMPARED_VISCOSITY_RATIO = 30.45
# A row this far below the envelope, in water cut, counts as a second front and not as rounding.
_LATER_FRONT_DEPTH = 0.01
# Steps of the mobility factor between its two ends. The even count includes the given inputs.
_FACTOR_STEPS = 32
# Catches percentages and permeabilities given as relative permeabilities.
_MAX_VALUE = 10
_VISCOSITY_RATIOS = (1e-3, 1e7)
_MAX_ROWS = 2000
_MAX_POINTS = 1000

_Source = Literal["measured", "estimated"]
_Stability = Literal["stable", "disputed", "unstable"]
_Reading = Literal["estimate", "upper_bound"]


@dataclass(frozen=True)
class RelativePermeabilityPoint:
    """One row of the curves: water saturation as a fraction, and both relative permeabilities.

    Both curves must share one base permeability. Which one does not matter.
    """

    water_saturation: float
    water: float
    oil: float

    def __post_init__(self):
        code = "invalid_relative_permeability"
        _number(self.water_saturation, code, "water_saturation", "fraction", minimum=0, maximum=1)
        _number(self.water, code, "water", "fraction", minimum=0, maximum=_MAX_VALUE)
        _number(self.oil, code, "oil", "fraction", minimum=0, maximum=_MAX_VALUE)


@dataclass(frozen=True)
class FloodEstimate:
    """A result with the inputs as given, and its lowest and highest value over the errors.

    The range covers only the declared errors. It does not cover fingers, layers or the well
    pattern, so the field can fall outside it.
    """

    value: float
    low: float
    high: float


@dataclass(frozen=True)
class FloodPoint:
    """The flood after ``pore_volumes_injected``.

    ``recovery_reading`` is ``"upper_bound"`` when the recovery must be read as the most that
    the flood could give and not as what to expect. ``water_cut`` is at reservoir conditions
    and ``surface_water_cut`` at stock-tank conditions. Both are 0 before breakthrough.
    """

    pore_volumes_injected: float
    recovery_reading: _Reading
    oil_recovered_pore_volumes: FloodEstimate
    oil_recovered_fraction: FloodEstimate
    average_water_saturation: FloodEstimate
    water_cut: FloodEstimate
    surface_water_cut: FloodEstimate


@dataclass(frozen=True)
class LinearWaterflood:
    """The front, breakthrough and recovery of a linear flood.

    ``breakthrough_pore_volumes`` is the water injected when the front arrives and also the oil
    recovered until then. ``front_between_rows`` holds the saturations of the rows around the
    front.

    ``stability`` compares ``front_mobility_ratio`` with Hagoort's limit of 1 and
    ``end_point_mobility_ratio`` with 1. ``"unstable"`` is a front ratio above 1. ``"disputed"``
    is a front ratio of 1 or less with an end-point ratio above 1 or unknown, where published
    work disagrees. ``"stable"`` is both at 1 or less. With errors it is the worst case.

    ``recovery_reading`` is ``"estimate"`` only for a ``"stable"`` front that the rows of the
    table resolve, and ``"upper_bound"`` otherwise. No size of the shortfall is given. Published
    work does not agree on when a front is stable, so ``"stable"`` is no proof. ``warnings``
    holds codes that docs/python-api/waterflood.md explains.
    """

    relative_permeability_source: _Source
    viscosity_ratio: float
    recovery_reading: _Reading
    stability: _Stability
    front_mobility_ratio: FloodEstimate
    end_point_mobility_ratio: FloodEstimate | None
    breakthrough_pore_volumes: FloodEstimate
    front_water_saturation: FloodEstimate
    front_between_rows: tuple[float, float]
    front_water_cut: FloodEstimate
    front_surface_water_cut: FloodEstimate
    later_fronts: tuple[tuple[float, float], ...]
    points: tuple[FloodPoint, ...]
    warnings: tuple[str, ...]


def _table(values) -> tuple[RelativePermeabilityPoint, ...]:
    code, field = "invalid_relative_permeability", "relative_permeability"
    rows = tuple(_iterable(values, field, code=code))
    if not 3 <= len(rows) <= _MAX_ROWS or any(
            type(row) is not RelativePermeabilityPoint for row in rows):
        raise _rejection(code, field, f"{field} must hold 3 to {_MAX_ROWS} "
                         "RelativePermeabilityPoint rows", value=len(rows), unit="rows")
    for low, high in zip(rows, rows[1:]):
        for name, broken, rule in (
                ("water_saturation", high.water_saturation <= low.water_saturation, "increase"),
                ("water", high.water < low.water, "not decrease"),
                ("oil", high.oil > low.oil, "not increase")):
            if broken:
                raise _rejection(
                    "not_monotonic", f"{field}.{name}",
                    f"{name} must {rule} with water saturation, and it goes from "
                    f"{getattr(low, name)!r} to {getattr(high, name)!r} at water saturation "
                    f"{high.water_saturation!r}", value=getattr(high, name), unit="fraction",
                    limit=float(getattr(low, name)))
    for row in rows:
        if row.water == 0 and row.oil == 0:
            raise _rejection(code, field, "neither water nor oil flows at water saturation "
                             f"{row.water_saturation!r}", value=row.water_saturation,
                             unit="fraction")
    if rows[-1].water == 0:
        raise _rejection("saturation_not_covered", field, "no row of the table lets water flow",
                         value=rows[-1].water_saturation, unit="fraction")
    return rows


def _initial_oil(rows: tuple[RelativePermeabilityPoint, ...], initial: float) -> float:
    """Oil relative permeability before injection, where water must not move yet."""
    field = "initial_water_saturation"
    still = [row for row in rows if row.water == 0]
    lowest = rows[0].water_saturation
    if initial < lowest:
        raise _rejection("saturation_not_covered", field,
                         f"the table starts at water saturation {lowest!r}, above the initial "
                         f"{initial!r}", value=initial, unit="fraction", limit=lowest)
    highest = still[-1].water_saturation if still else lowest
    if not still or initial > highest:
        raise _rejection(
            "mobile_initial_water", field,
            f"the table shows water already moving, or no row that says it is still, at the "
            f"initial water saturation {initial!r}; this theory was checked only with still "
            "initial water", value=initial, unit="fraction", limit=highest)
    for low, high in zip(still, still[1:]):
        if initial <= high.water_saturation:
            share = ((initial - low.water_saturation)
                     / (high.water_saturation - low.water_saturation))
            return low.oil + share * (high.oil - low.oil)
    return still[0].oil


def _surface(cut: float, oil_factor: float, water_factor: float) -> float:
    water, oil = cut / water_factor, (1 - cut) / oil_factor
    return water / (water + oil)


def _estimate(values: list[float]) -> FloodEstimate:
    return FloodEstimate(values[len(values) // 2], min(values), max(values))


def linear_waterflood(
        relative_permeability: tuple[RelativePermeabilityPoint, ...], *,
        relative_permeability_source: _Source, initial_water_saturation: float,
        free_gas_saturation: float, oil_viscosity_cp: float, water_viscosity_cp: float,
        oil_volume_factor_bbl_per_stb: float, water_volume_factor_bbl_per_stb: float,
        oil_viscosity_relative_error: float, water_viscosity_relative_error: float,
        relative_permeability_ratio_relative_error: float,
        pore_volumes_injected: tuple[float, ...]) -> LinearWaterflood:
    """Front, breakthrough, recovery and water cut of a linear waterflood.

    Buckley-Leverett theory with Welge's tangent, without capillary pressure or gravity, for
    incompressible fluids at constant pressure. Relative permeabilities are linear between
    rows. The interval where water starts to move is not interpolated.

    Say in ``relative_permeability_source`` whether the curves were ``"measured"`` on rock of
    this reservoir or ``"estimated"`` by a correlation, an analogue or a history match.
    Viscosities are at reservoir conditions. The three errors are fractions of each value, 0
    for none, and the third is that of water over oil relative permeability. The errors act
    together on one factor, which is swept between its two ends. Errors in the saturations are
    not included.

    An unstable front makes real recovery lower than this theory says. In two published core
    floods at an oil to water viscosity ratio of 30 the water arrived after 0.25 pore volumes
    where the theory said 0.44. The result then says ``"upper_bound"``, with no
    correction. It says so for every front that does not pass both Hagoort's limit and the
    end-point limit, and published work disputes both.

    Raises ``WellkitError`` for curves that are not monotonic, a table that does not cover the
    saturations needed, initial water that already moves and free gas.
    """
    rows = _table(relative_permeability)
    if relative_permeability_source not in ("measured", "estimated"):
        raise WellkitError(
            "invalid_relative_permeability_source: relative_permeability_source must be "
            f"'measured' or 'estimated', got {relative_permeability_source!r}",
            code="invalid_relative_permeability_source", field="relative_permeability_source")
    code = "invalid_flood"
    initial = _number(initial_water_saturation, code, "initial_water_saturation", "fraction",
                      minimum=0, maximum=1)
    gas = _number(free_gas_saturation, code, "free_gas_saturation", "fraction", minimum=0,
                  maximum=1)
    if gas > 0:
        raise _rejection("free_gas", "free_gas_saturation", "water and oil are the only phases "
                         f"of this theory, and the free gas saturation is {gas!r}", value=gas,
                         unit="fraction", limit=0.0)
    oil_cp, water_cp = (
        _number(value, code, field, "cP", above=0) for value, field in (
            (oil_viscosity_cp, "oil_viscosity_cp"), (water_viscosity_cp, "water_viscosity_cp")))
    oil_factor, water_factor = (
        _number(value, code, field, "bbl/STB", above=0) for value, field in (
            (oil_volume_factor_bbl_per_stb, "oil_volume_factor_bbl_per_stb"),
            (water_volume_factor_bbl_per_stb, "water_volume_factor_bbl_per_stb")))
    oil_error, water_error, curve_error = (
        _number(value, code, field, "fraction", minimum=0, maximum=0.9) for value, field in (
            (oil_viscosity_relative_error, "oil_viscosity_relative_error"),
            (water_viscosity_relative_error, "water_viscosity_relative_error"),
            (relative_permeability_ratio_relative_error,
             "relative_permeability_ratio_relative_error")))
    injected = tuple(
        _number(value, code, f"pore_volumes_injected[{index}]", "pore volumes", above=0)
        for index, value in enumerate(_iterable(pore_volumes_injected, "pore_volumes_injected",
                                                code=code)))
    if len(injected) > _MAX_POINTS:
        raise _rejection(code, "pore_volumes_injected", f"at most {_MAX_POINTS} values",
                         value=len(injected), unit="values", limit=_MAX_POINTS)
    initial_oil = _initial_oil(rows, initial)

    ratio = oil_cp / water_cp
    if not _VISCOSITY_RATIOS[0] <= ratio <= _VISCOSITY_RATIOS[1]:
        raise _rejection(code, "oil_viscosity_cp", "the oil to water viscosity ratio must be "
                         f"between {_VISCOSITY_RATIOS[0]:g} and {_VISCOSITY_RATIOS[1]:g}, "
                         f"got {ratio!r}", value=ratio, unit="ratio")
    low = (1 - oil_error) / (1 + water_error) * (1 - curve_error)
    high = (1 + oil_error) / (1 - water_error) * (1 + curve_error)
    if low == high:
        factors = [1.0]
    else:
        half = _FACTOR_STEPS // 2
        factors = ([low * exp(-log(low) * step / half) for step in range(half)] + [1.0]
                   + [exp(log(high) * step / half) for step in range(1, half + 1)])
    floods: list[tuple[Row, ...]] = [
        tuple((row.water_saturation, row.water * ratio * factor, row.oil) for row in rows)
        for factor in factors]
    fronts = [front(flood, initial) for flood in floods]

    first_mobile = next(row.water_saturation for row in rows if row.water > 0)
    last = rows[-1]

    def check_covered(saturation: float, what: str) -> None:
        if last.oil > 0 and saturation >= last.water_saturation:
            raise _rejection(
                "saturation_not_covered", "relative_permeability",
                f"{what} needs water saturations above the last row, "
                f"{last.water_saturation!r}, where oil still flows", value=last.water_saturation,
                unit="fraction")

    for flood_front in fronts:
        check_covered(flood_front.saturation, "the front")
    middle = fronts[len(fronts) // 2]

    front_ratios = [flood_front.total_mobility / initial_oil for flood_front in fronts]
    end_ratios = ([last.water * ratio * factor / initial_oil for factor in factors]
                  if last.oil == 0 else None)
    stability: _Stability = (
        "unstable" if max(front_ratios) > 1
        else "disputed" if end_ratios is None or max(end_ratios) > 1 else "stable")
    resolved = min(flood_front.saturation for flood_front in fronts) > first_mobile
    reading: _Reading = ("estimate" if stability == "stable" and resolved else "upper_bound")
    jumps = later_fronts(floods[len(floods) // 2], middle.saturation, _LATER_FRONT_DEPTH)

    points = []
    for volume in injected:
        oils, cuts = [], []
        for flood, flood_front in zip(floods, fronts):
            if volume <= flood_front.pore_volumes:
                oils.append(volume)
                cuts.append(0.0)
                continue
            state = outlet(flood, initial, volume)
            check_covered(state.saturation, f"{volume!r} pore volumes injected")
            oils.append(state.oil)
            cuts.append(state.water_cut)
        points.append(FloodPoint(
            pore_volumes_injected=volume, recovery_reading=reading,
            oil_recovered_pore_volumes=_estimate(oils),
            oil_recovered_fraction=_estimate([oil / (1 - initial) for oil in oils]),
            average_water_saturation=_estimate([initial + oil for oil in oils]),
            water_cut=_estimate(cuts),
            surface_water_cut=_estimate(
                [_surface(cut, oil_factor, water_factor) for cut in cuts])))

    warnings = tuple(name for name, applies in (
        ("recovery_overstated_by_unstable_front", stability == "unstable"),
        ("front_stability_disputed", stability == "disputed"),
        ("front_not_resolved_by_table", not resolved),
        ("several_fronts", bool(jumps)),
        ("relative_permeability_not_measured", relative_permeability_source == "estimated"),
        ("viscosity_ratio_beyond_comparison", ratio > _COMPARED_VISCOSITY_RATIO),
        ("reservoir_sweep_not_included", True)) if applies)
    around = [row.water_saturation for row in rows]
    return LinearWaterflood(
        relative_permeability_source=relative_permeability_source, viscosity_ratio=ratio,
        recovery_reading=reading, stability=stability,
        front_mobility_ratio=_estimate(front_ratios),
        end_point_mobility_ratio=None if end_ratios is None else _estimate(end_ratios),
        breakthrough_pore_volumes=_estimate([item.pore_volumes for item in fronts]),
        front_water_saturation=_estimate([item.saturation for item in fronts]),
        front_between_rows=(
            max([initial] + [value for value in around if value < middle.saturation]),
            min(value for value in around if value >= middle.saturation)),
        front_water_cut=_estimate([item.water_cut for item in fronts]),
        front_surface_water_cut=_estimate(
            [_surface(item.water_cut, oil_factor, water_factor) for item in fronts]),
        later_fronts=jumps, points=tuple(points), warnings=warnings)


_public(__name__)
