"""Rod string of a progressing cavity pump: surface torque, static stress and torque margin.

``rod_torque`` adds the drag of the liquid on the turning rods to the hydraulic torque of the pump
and to the pump friction you declare. ``rod_stress`` combines axial load and torque in a solid
round rod. ``torque_margin`` compares a torque with your limit. Pump friction is never predicted,
the axial load is never computed from the pump, and nothing here is a fatigue or design check.
"""
from dataclasses import dataclass, fields
from math import isfinite

from ._kernels.rods import CRITICAL_TAYLOR, drag_torque_lbf_ft, stresses_psi, taylor_number
from ._validation import _iterable
from ._boundary import public as _public
from .well import _number, _rejection

__stability__ = "stable"

__all__ = [
    "RodSection", "RodSectionTorque", "RodTorque", "rod_torque",
    "RodStress", "rod_stress", "TorqueMargin", "torque_margin",
]

_EVERY = ("concentric_rod_assumed", "not_fatigue")


def _overflow(field):
    return _rejection("numeric_range", field, f"{field} is not representable as a float")


def _finite(record):
    """Refuse a result that overflowed instead of returning inf or nan."""
    for field in fields(record):
        value = getattr(record, field.name)
        if type(value) is float and not isfinite(value):
            raise _overflow(field.name)
    return record


def _torque(value, field: str) -> float:
    return _number(value, "invalid_torque", field, "lbf ft", minimum=0)


def _rod_diameter(value) -> float:
    return _number(value, "invalid_rod_diameter", "rod_diameter_in", "in", above=0)


@dataclass(frozen=True)
class RodSection:
    """One length of rod of one diameter inside tubing of one inner diameter.

    ``viscosity_cp`` is the viscosity of the liquid around the rods at the temperature and water
    content of that depth; ``fluid_specific_gravity`` (water = 1) is used only to check that the
    flow is laminar. ``length_ft`` is measured along the well.
    """

    length_ft: float
    rod_diameter_in: float
    tubing_inner_diameter_in: float
    viscosity_cp: float
    fluid_specific_gravity: float

    def __post_init__(self):
        _number(self.length_ft, "invalid_length", "length_ft", "ft", above=0)
        rod = _rod_diameter(self.rod_diameter_in)
        tubing = _number(self.tubing_inner_diameter_in, "invalid_tubing_diameter",
                         "tubing_inner_diameter_in", "in", above=0)
        if rod >= tubing:
            raise _rejection("rod_not_inside_tubing", "rod_diameter_in",
                             f"rod_diameter_in = {rod!r} must be below the tubing inner diameter "
                             f"{tubing!r} in", value=rod, unit="in", limit=tubing)
        _number(self.viscosity_cp, "invalid_viscosity", "viscosity_cp", "cP", above=0)
        _number(self.fluid_specific_gravity, "invalid_specific_gravity",
                "fluid_specific_gravity", "relative to water", above=0)


@dataclass(frozen=True)
class RodSectionTorque:
    """One section, in the order given: its drag and the torque its top end carries."""

    drag_torque_lbf_ft: float
    top_torque_lbf_ft: float
    taylor_number: float


@dataclass(frozen=True)
class RodTorque:
    """Surface torque and its three parts; ``sections`` run from the surface down."""

    surface_torque_lbf_ft: float
    hydraulic_torque_lbf_ft: float
    pump_friction_torque_lbf_ft: float
    rod_drag_torque_lbf_ft: float
    sections: tuple[RodSectionTorque, ...]
    diagnostics: tuple[str, ...]


def rod_torque(sections: tuple[RodSection, ...], *, hydraulic_torque_lbf_ft: float,
               pump_friction_torque_lbf_ft: float, speed_rpm: float) -> RodTorque:
    """Torque the polished rod carries: hydraulic + declared pump friction + rod drag.

    ``sections`` are ordered from the surface to the pump. The hydraulic torque is
    ``wellkit.pcp.pump_load(...).hydraulic_torque_not_shaft_lbf_ft``. The pump friction has no
    default: take it from your bench test or your supplier; 0 is accepted and flagged, and the
    result is then a lower bound for a real pump. Drag is that of a Newtonian liquid in laminar
    flow around a concentric rod of uniform diameter: couplings, centralizers, contact with the
    tubing and inertia are left out. A section whose thin-gap Taylor number reaches 1708 is
    refused.
    """
    rows = tuple(_iterable(sections, "sections", code="invalid_sections"))
    if not rows or any(type(row) is not RodSection for row in rows):
        raise _rejection("invalid_sections", "sections",
                         "sections must hold at least one RodSection")
    hydraulic = _torque(hydraulic_torque_lbf_ft, "hydraulic_torque_lbf_ft")
    friction = _torque(pump_friction_torque_lbf_ft, "pump_friction_torque_lbf_ft")
    speed = _number(speed_rpm, "invalid_speed", "speed_rpm", "rpm", above=0)
    parts = []
    for index, row in enumerate(rows):
        try:
            taylor = taylor_number(row.rod_diameter_in, row.tubing_inner_diameter_in,
                                   row.viscosity_cp, row.fluid_specific_gravity, speed)
        except ZeroDivisionError:
            raise _overflow("sections") from None
        if not taylor < CRITICAL_TAYLOR:
            raise _rejection("rod_drag_not_laminar", "sections",
                             f"sections[{index}] has a Taylor number of {taylor:.6g}; the laminar "
                             f"drag holds below {CRITICAL_TAYLOR:g}. Next: check viscosity_cp (of the "
                             "liquid in the tubing at its temperature, diluent included) and "
                             "speed_rpm; if both are right, this method has no drag for the "
                             "section, so take it from another method or your vendor",
                             value=taylor,
                             limit=CRITICAL_TAYLOR)
        try:
            drag = drag_torque_lbf_ft(row.length_ft, row.rod_diameter_in,
                                      row.tubing_inner_diameter_in, row.viscosity_cp, speed)
        except ZeroDivisionError:
            raise _overflow("sections") from None
        parts.append((drag, taylor))
    below = hydraulic + friction
    out = []
    for drag, taylor in reversed(parts):
        below += drag
        out.append(_finite(RodSectionTorque(drag, below, taylor)))
    out.reverse()
    zero = ("pump_friction_declared_zero",) if friction == 0 else ()
    return _finite(RodTorque(
        surface_torque_lbf_ft=below, hydraulic_torque_lbf_ft=hydraulic,
        pump_friction_torque_lbf_ft=friction,
        rod_drag_torque_lbf_ft=sum(drag for drag, _ in parts), sections=tuple(out),
        diagnostics=_EVERY + ("couplings_not_included",) + zero))


@dataclass(frozen=True)
class RodStress:
    """Static stress at the surface of a solid round rod body, and its share of yield."""

    axial_stress_psi: float
    torsional_shear_stress_psi: float
    von_mises_stress_psi: float
    yield_share: float
    diagnostics: tuple[str, ...]


def rod_stress(*, rod_diameter_in: float, torque_lbf_ft: float, axial_load_lbf: float,
               yield_strength_psi: float) -> RodStress:
    """Von Mises stress ``sqrt((F/A)^2 + 3 (16 T / (pi d^3))^2)`` of the rod body.

    ``axial_load_lbf`` is the tension at the same section as the torque, which you supply: it is
    not computed from the pump. ``yield_strength_psi`` is the minimum yield of your rod grade.
    Bending, couplings, stress concentration, corrosion and fatigue are not in it, so a share
    below 1 does not show that the rod is safe.
    """
    diameter = _rod_diameter(rod_diameter_in)
    torque = _torque(torque_lbf_ft, "torque_lbf_ft")
    load = _number(axial_load_lbf, "invalid_axial_load", "axial_load_lbf", "lbf", minimum=0)
    strength = _number(yield_strength_psi, "invalid_yield_strength", "yield_strength_psi", "psi",
                       above=0)
    try:
        axial, shear, combined = stresses_psi(diameter, torque, load)
    except ZeroDivisionError:
        raise _overflow("von_mises_stress_psi") from None
    share = combined / strength
    over = ("above_yield",) if share > 1 else ()
    return _finite(RodStress(axial, shear, combined, share, _EVERY + over))


@dataclass(frozen=True)
class TorqueMargin:
    """A torque against your limit; the margin is negative above it."""

    share_of_limit: float
    margin_lbf_ft: float
    diagnostics: tuple[str, ...]


def torque_margin(*, torque_lbf_ft: float, torque_limit_lbf_ft: float) -> TorqueMargin:
    """How far a torque is from your limit, or the maker's, with its service factor already in.

    No limit is supplied by the library.
    """
    torque = _torque(torque_lbf_ft, "torque_lbf_ft")
    limit = _number(torque_limit_lbf_ft, "invalid_torque_limit", "torque_limit_lbf_ft", "lbf ft",
                    above=0)
    over = ("above_limit",) if torque > limit else ()
    return _finite(TorqueMargin(torque / limit, limit - torque, _EVERY + over))


_public(__name__)
