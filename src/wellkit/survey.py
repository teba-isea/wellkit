"""Deviated and horizontal wells: depths from a directional survey and rod contact with the tubing.

``positions`` gives the true vertical depth and offsets at any measured depth, ``doglegs`` the
dogleg severity of each interval, ``pump_seat`` compares the dogleg at the pump with your limit,
and ``rod_contact`` computes where a rod string presses on the tubing and what friction adds.
Minimum curvature and a soft string; you declare the friction coefficient. Wear life is not
predicted, and nothing here is a stiff-string, buckling or fatigue check.
"""
from bisect import bisect_left
from collections.abc import Iterable
from dataclasses import dataclass
from math import cos, degrees, isfinite, pi, radians
from typing import Literal

from ._kernels.survey import (angles, displacement, dogleg, side_force, tangent, tangent_along)
from ._validation import _iterable
from ._boundary import public as _public
from .rods import RodSection
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "SurveyStation", "Survey", "SurveyPoint", "SurveyPositions", "positions",
    "DoglegInterval", "DoglegProfile", "doglegs", "PumpSeat", "pump_seat",
    "RodOnTubing", "ContactElement", "RodContact", "rod_contact",
]


@dataclass(frozen=True)
class SurveyStation:
    """One survey station. Inclination is from vertical, azimuth clockwise from north."""

    md_ft: float
    inclination_deg: float
    azimuth_deg: float

    def __post_init__(self):
        _number(self.md_ft, "invalid_survey", "md_ft", "ft", minimum=0)
        _number(self.inclination_deg, "invalid_survey", "inclination_deg", "degrees", minimum=0,
                maximum=180)
        _number(self.azimuth_deg, "invalid_survey", "azimuth_deg", "degrees", minimum=0,
                maximum=360)


@dataclass(frozen=True)
class Survey:
    """A directional survey from the surface down, in degrees.

    The first station is at 0 ft of measured depth. ``max_spacing_ft`` is the longest distance
    between stations that you accept as surveyed: a longer one is a gap. A survey whose angles
    are all at most 2 pi is refused as probably in radians; pass ``confirm_degrees=True`` for a
    nearly vertical well that really is in degrees. A survey that mixes units station by station
    cannot be recognized reliably: look at the doglegs.
    """

    stations: tuple[SurveyStation, ...]
    max_spacing_ft: float
    confirm_degrees: bool = False

    def __post_init__(self):
        rows = tuple(_iterable(self.stations, "stations", code="invalid_survey"))
        if len(rows) < 2 or any(type(row) is not SurveyStation for row in rows):
            raise _rejection("invalid_survey", "stations",
                             "stations must hold at least two SurveyStation")
        spacing = _number(self.max_spacing_ft, "invalid_survey", "max_spacing_ft", "ft", above=0)
        if type(self.confirm_degrees) is not bool:
            raise _rejection("invalid_survey", "confirm_degrees",
                             "confirm_degrees must be a boolean")
        if rows[0].md_ft != 0:
            raise _rejection("survey_without_surface", "stations",
                             f"the first station is at {rows[0].md_ft} ft: add the tie-in at 0 ft, "
                             "usually with inclination 0", value=float(rows[0].md_ft), unit="ft",
                             limit=0.0)
        for index, (above, below) in enumerate(zip(rows, rows[1:]), start=1):
            length = below.md_ft - above.md_ft
            if not length > 0:
                raise _rejection("survey_not_ordered", "stations",
                                 f"stations[{index}] at {below.md_ft} ft does not come after "
                                 f"{above.md_ft} ft: measured depth must increase",
                                 value=float(below.md_ft), unit="ft", limit=float(above.md_ft))
            if length > spacing:
                raise _rejection("survey_gap", "stations",
                                 f"no station between {above.md_ft} and {below.md_ft} ft, more "
                                 f"than max_spacing_ft = {spacing:g} ft", value=float(length),
                                 unit="ft", limit=spacing)
            if dogleg(_tangent(above), _tangent(below)) > pi - 1e-6:
                raise _rejection("invalid_survey", "stations",
                                 f"stations[{index}] points opposite to the one above: no single "
                                 "arc joins them")
        every = [a for row in rows for a in (row.inclination_deg, row.azimuth_deg)]
        if not self.confirm_degrees and any(every) and max(every) <= 2 * pi:
            raise _rejection("survey_angles_look_like_radians", "stations",
                             "every inclination and azimuth is at most 2 pi: convert radians to "
                             "degrees, or pass confirm_degrees=True if they are degrees")
        object.__setattr__(self, "stations", rows)


def _tangent(station: SurveyStation):
    return tangent(radians(station.inclination_deg), radians(station.azimuth_deg))


def _survey(value) -> Survey:
    if type(value) is not Survey:
        raise _rejection("invalid_survey", "survey",
                         f"survey must be a Survey, got a {type(value).__name__}")
    return value


class _Path:
    """The stations with their tangents and positions, to read the arc between any two."""

    def __init__(self, survey: Survey):
        self.depths = [float(s.md_ft) for s in survey.stations]
        self.tangents = [_tangent(s) for s in survey.stations]
        self.places = [(0.0, 0.0, 0.0)]
        for index in range(1, len(self.depths)):
            step = displacement(self.tangents[index - 1], self.tangents[index],
                                self.depths[index] - self.depths[index - 1])
            self.places.append(tuple(a + b for a, b in zip(self.places[-1], step)))

    def inside(self, md, field: str) -> float:
        depth = _number(md, "invalid_depth", field, "ft", minimum=0)
        if depth > self.depths[-1]:
            raise _rejection("depth_outside_survey", field,
                             f"{depth} ft is below the last station at {self.depths[-1]} ft; the "
                             "survey is not extrapolated", value=depth, unit="ft",
                             limit=self.depths[-1])
        return depth

    def at(self, md: float):
        """Position and tangent at a measured depth inside the survey."""
        lower = max(bisect_left(self.depths, md), 1)
        top, bottom = self.depths[lower - 1], self.depths[lower]
        first = self.tangents[lower - 1]
        if md == top:
            return self.places[lower - 1], first
        here = tangent_along(first, self.tangents[lower], (md - top) / (bottom - top))
        step = displacement(first, here, md - top)
        return tuple(a + b for a, b in zip(self.places[lower - 1], step)), here


@dataclass(frozen=True)
class SurveyPoint:
    """The well at one measured depth. Depth and offsets are from the first station."""

    md_ft: float
    tvd_ft: float
    north_ft: float
    east_ft: float
    inclination_deg: float
    azimuth_deg: float


@dataclass(frozen=True)
class SurveyPositions:
    """The points asked for, in the order given."""

    points: tuple[SurveyPoint, ...]


def positions(survey: Survey, *, depths_md_ft: tuple[float, ...]) -> SurveyPositions:
    """True vertical depth, offsets and angles at measured depths, by minimum curvature.

    Give ``tvd_ft`` to every argument that asks for a true vertical depth: ``tubing.Station``,
    ``well.FluidLevel.level_tvd_ft``, ``well.annulus_pressure``. Those cannot tell a measured
    depth from a vertical one. Depths are below the first station, so give the survey and the
    pressures the same datum.
    """
    path = _Path(_survey(survey))
    out = []
    for index, depth in enumerate(_iterable(depths_md_ft, "depths_md_ft", code="invalid_depth")):
        md = path.inside(depth, f"depths_md_ft[{index}]")
        (north, east, down), here = path.at(md)
        inclination, azimuth = angles(here)
        out.append(SurveyPoint(md, down, north, east, degrees(inclination), degrees(azimuth)))
    if not out:
        raise _rejection("invalid_depth", "depths_md_ft", "ask for at least one depth")
    return SurveyPositions(tuple(out))


@dataclass(frozen=True)
class DoglegInterval:
    """The arc between two stations: constant curvature by construction."""

    top_md_ft: float
    bottom_md_ft: float
    dogleg_deg_per_100ft: float
    bottom_tvd_ft: float


@dataclass(frozen=True)
class DoglegProfile:
    """Dogleg severity of every interval; ``highest`` is the first of the largest ones."""

    intervals: tuple[DoglegInterval, ...]
    highest: DoglegInterval


def _intervals(path: _Path) -> tuple[DoglegInterval, ...]:
    out = []
    for index in range(1, len(path.depths)):
        top, bottom = path.depths[index - 1], path.depths[index]
        severity = degrees(dogleg(path.tangents[index - 1], path.tangents[index]))
        out.append(DoglegInterval(top, bottom, severity * 100.0 / (bottom - top),
                                  path.places[index][2]))
    return tuple(out)


def doglegs(survey: Survey) -> DoglegProfile:
    """Dogleg severity of each survey interval and where it is highest.

    It is the average between two stations: a sharper local bend between them does not show, and
    widely spaced stations read low.
    """
    rows = _intervals(_Path(_survey(survey)))
    return DoglegProfile(rows, max(rows, key=lambda row: row.dogleg_deg_per_100ft))


@dataclass(frozen=True)
class PumpSeat:
    """The hole the pump occupies against your dogleg limit.

    ``highest_dogleg_deg_per_100ft`` is over every survey interval that the pump touches, and
    ``highest_top_md_ft`` to ``highest_bottom_md_ft`` is that interval.
    """

    within_limit: bool
    highest_dogleg_deg_per_100ft: float
    highest_top_md_ft: float
    highest_bottom_md_ft: float
    top_inclination_deg: float
    bottom_inclination_deg: float
    top_tvd_ft: float
    bottom_tvd_ft: float
    diagnostics: tuple[str, ...]


def pump_seat(survey: Survey, *, top_md_ft: float, bottom_md_ft: float,
              max_dogleg_deg_per_100ft: float) -> PumpSeat:
    """Whether the pump sits in hole straighter than the limit you declare.

    Give the measured depths of the ends of the pump and the limit of its maker or your practice:
    the library has none. A survey cannot show a bend shorter than its spacing, so
    ``within_limit`` does not prove that the pump runs straight.
    """
    path = _Path(_survey(survey))
    top = path.inside(top_md_ft, "top_md_ft")
    bottom = path.inside(bottom_md_ft, "bottom_md_ft")
    if not bottom > top:
        raise _rejection("invalid_depth", "bottom_md_ft", "bottom_md_ft must be below top_md_ft",
                         value=bottom, unit="ft", limit=top)
    limit = _number(max_dogleg_deg_per_100ft, "invalid_dogleg_limit", "max_dogleg_deg_per_100ft",
                    "deg/100 ft", minimum=0)
    worst = max((row for row in _intervals(path)
                 if row.top_md_ft < bottom and row.bottom_md_ft > top),
                key=lambda row: row.dogleg_deg_per_100ft)
    (above, first), (below, last) = path.at(top), path.at(bottom)
    return PumpSeat(worst.dogleg_deg_per_100ft <= limit, worst.dogleg_deg_per_100ft,
                    worst.top_md_ft, worst.bottom_md_ft, degrees(angles(first)[0]),
                    degrees(angles(last)[0]), above[2], below[2],
                    ("limit_declared_by_caller", "between_stations_unknown"))


@dataclass(frozen=True)
class RodOnTubing:
    """One length of the rod string: the ``rods.RodSection`` and what contact needs.

    ``buoyed_weight_lbf_per_ft`` is the weight in the liquid, couplings included: the weight in
    air of your rod table times ``1 - fluid density / metal density``.
    ``contact_diameter_in`` is what touches the tubing and sets the friction arm: the coupling,
    guide or centralizer. ``coupling_spacing_ft`` is optional and gives the force on each one.
    """

    section: RodSection
    buoyed_weight_lbf_per_ft: float
    contact_diameter_in: float
    coupling_spacing_ft: float | None = None

    def __post_init__(self):
        if type(self.section) is not RodSection:
            raise _rejection("invalid_sections", "section", "section must be a rods.RodSection")
        _number(self.buoyed_weight_lbf_per_ft, "invalid_weight", "buoyed_weight_lbf_per_ft",
                "lbf/ft", above=0)
        _number(self.contact_diameter_in, "invalid_rod_diameter", "contact_diameter_in", "in",
                minimum=float(self.section.rod_diameter_in))
        if not self.contact_diameter_in < self.section.tubing_inner_diameter_in:
            raise _rejection("rod_not_inside_tubing", "contact_diameter_in",
                             "contact_diameter_in must be below the tubing inner diameter",
                             value=float(self.contact_diameter_in), unit="in",
                             limit=float(self.section.tubing_inner_diameter_in))
        if self.coupling_spacing_ft is not None:
            _number(self.coupling_spacing_ft, "invalid_length", "coupling_spacing_ft", "ft",
                    above=0)


@dataclass(frozen=True)
class ContactElement:
    """One element between survey stations or rod sections.

    ``side_force_per_coupling_lbf`` is the force per foot times the coupling spacing, as if only
    the couplings touched; None without a spacing. Axial load is tension, negative in
    compression.
    """

    top_md_ft: float
    bottom_md_ft: float
    inclination_deg: float
    dogleg_deg_per_100ft: float
    top_axial_load_lbf: float
    side_force_lbf: float
    side_force_lbf_per_ft: float
    side_force_per_coupling_lbf: float | None
    contact_torque_lbf_ft: float


@dataclass(frozen=True)
class RodContact:
    """Contact of the whole string; ``elements`` run from the surface down.

    ``contact_torque_lbf_ft`` adds to ``rods.rod_torque(...).surface_torque_lbf_ft`` while the
    string turns, and ``surface_axial_load_lbf`` is the tension for ``rods.rod_stress``.
    """

    surface_axial_load_lbf: float
    contact_torque_lbf_ft: float
    total_side_force_lbf: float
    highest_side_force_lbf_per_ft: float
    highest_side_force_md_ft: float
    highest_side_force_per_coupling_lbf: float | None
    elements: tuple[ContactElement, ...]
    diagnostics: tuple[str, ...]


def _string(rows: Iterable[RodOnTubing]) -> tuple[RodOnTubing, ...]:
    found = tuple(_iterable(rows, "string", code="invalid_sections"))
    if not found or any(type(row) is not RodOnTubing for row in found):
        raise _rejection("invalid_sections", "string", "string must hold at least one RodOnTubing")
    return found


def rod_contact(survey: Survey, string: tuple[RodOnTubing, ...], *, friction_coefficient: float,
                axial_load_at_pump_lbf: float,
                motion: Literal["rotating", "pulling", "lowering"]) -> RodContact:
    """Side load of the rods on the tubing, and its torque or drag, with a soft string.

    ``string`` runs from the surface to the pump, so its lengths add to the measured depth of the
    pump. ``axial_load_at_pump_lbf`` is the tension the pump puts on the bottom rod, which you
    supply. ``friction_coefficient`` is yours, between rod or coupling and tubing in your liquid.

    ``motion`` is ``"rotating"`` for a pumping well: friction acts around the rod, so it adds
    torque and no axial load. ``"pulling"`` and ``"lowering"`` move the string along the hole
    without turning: friction adds to or takes from the axial load, and there is no torque.

    Each element, from the pump up, takes the tension at its lower end. Rod stiffness,
    centralizer standoff, buckling, liquid drag along the rod and wear life are not computed.
    """
    path = _Path(_survey(survey))
    rows = _string(string)
    mu = _number(friction_coefficient, "invalid_friction_coefficient", "friction_coefficient",
                 "dimensionless", minimum=0, maximum=1)
    load = _number(axial_load_at_pump_lbf, "invalid_axial_load", "axial_load_at_pump_lbf", "lbf")
    signs = {"rotating": 0.0, "pulling": 1.0, "lowering": -1.0}
    if type(motion) is not str or motion not in signs:
        raise _rejection("invalid_motion", "motion",
                         "motion must be 'rotating', 'pulling' or 'lowering'")
    ends, total = [], 0.0
    for row in rows:
        total += float(row.section.length_ft)
        ends.append(total)
    bottom = path.depths[-1]
    if 0 < total - bottom <= 1e-6:  # the rounding of a sum of lengths
        total = ends[-1] = bottom
    pump = path.inside(total, "string")
    cuts = sorted({0.0, *ends, *(d for d in path.depths if d < pump)})
    # Two cuts apart only by the rounding of a sum of lengths are one.
    cuts = [c for i, c in enumerate(cuts) if i == 0 or c - cuts[i - 1] > 1e-6]
    elements, tension, lowest = [], load, load
    for top, bottom in reversed(list(zip(cuts, cuts[1:]))):
        row = rows[min(bisect_left(ends, 0.5 * (top + bottom)), len(rows) - 1)]
        (_, first), (_, last) = path.at(top), path.at(bottom)
        upper, lower = angles(first), angles(last)
        length = bottom - top
        weight = float(row.buoyed_weight_lbf_per_ft) * length
        force = side_force(tension, weight, upper, lower)
        inclination = 0.5 * (upper[0] + lower[0])
        tension += weight * cos(inclination) + signs[motion] * mu * force
        lowest = min(lowest, tension)
        torque = 0.0 if signs[motion] else mu * force * float(row.contact_diameter_in) / 24.0
        spacing = row.coupling_spacing_ft
        elements.append(ContactElement(
            top, bottom, degrees(inclination), degrees(dogleg(first, last)) * 100.0 / length,
            tension, force, force / length,
            None if spacing is None else force / length * float(spacing), torque))
    elements.reverse()
    worst = max(elements, key=lambda e: e.side_force_lbf_per_ft)
    per_coupling = [e.side_force_per_coupling_lbf for e in elements
                    if e.side_force_per_coupling_lbf is not None]
    result = RodContact(
        tension, sum(e.contact_torque_lbf_ft for e in elements),
        sum(e.side_force_lbf for e in elements), worst.side_force_lbf_per_ft,
        0.5 * (worst.top_md_ft + worst.bottom_md_ft), max(per_coupling, default=None),
        tuple(elements),
        ("soft_string", "wear_not_predicted", "friction_declared_by_caller")
        + (("string_in_compression",) if lowest < 0 else ()))
    if not all(isfinite(v) for v in (result.surface_axial_load_lbf, result.contact_torque_lbf_ft,
                                     result.total_side_force_lbf)):
        raise _rejection("numeric_range", "surface_axial_load_lbf",
                         "the result is not representable as a float")
    return result


_public(__name__)
