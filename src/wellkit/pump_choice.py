"""Which of your progressing cavity pumps can lift a rate, and what stops the others.

``check_pumps`` compares the pumps you list, in your order, against one rate and one pair of
pressures: the speed each needs over your range of volumetric efficiency, its margins to the
limits you give, the limits it breaks and what could not be checked. It does not rank, recommend
or forecast. Efficiency and pump friction are declared, never predicted.

The discharge pressure is yours, for example from ``wellkit.tubing.tubing_pressure``.
"""
from dataclasses import dataclass
from math import isfinite

from ._boundary import public as _public
from ._errors import WellkitError
from ._kernels.pump_choice import speed_rpm
from ._validation import _iterable
from .pcp import pump_load
from .rods import RodSection, rod_torque
from .well import _number, _rejection

__stability__ = "stable"

__all__ = ["PumpOption", "PumpFit", "PumpComparison", "check_pumps"]

_EVERY = ("not_a_recommendation", "efficiency_declared_not_predicted",
          "friction_declared_not_predicted", "free_gas_must_be_in_intake_rate",
          "one_efficiency_range_for_all_pumps", "casing_and_tubing_fit_not_checked",
          "elastomer_not_checked")


@dataclass(frozen=True)
class PumpOption:
    """One pump of your list, with the limits of its maker or your own.

    A limit you do not know is ``None``: it is never assumed, and the result lists it in
    ``unknown``. ``rated_differential_pressure_psi`` also sets the pump friction, so without it
    the torques of the pump are unknown too. ``torque_limit_lbf_ft`` is the limit on the torque of
    the pump itself; the limit of the rod string or drive at surface is an argument of
    ``check_pumps``.
    """

    name: str
    displacement_bbl_day_per_rpm: float
    rated_differential_pressure_psi: float | None
    maximum_speed_rpm: float | None
    torque_limit_lbf_ft: float | None

    def __post_init__(self):
        if type(self.name) is not str or not self.name.strip():
            raise _rejection("invalid_name", "name", "name must be a non-empty str")
        _number(self.displacement_bbl_day_per_rpm, "invalid_displacement",
                "displacement_bbl_day_per_rpm", "bbl/d per rpm", above=0)
        rated = self.rated_differential_pressure_psi
        if rated is not None:
            _number(rated, "invalid_rated_pressure", "rated_differential_pressure_psi", "psi",
                    above=0)
        if self.maximum_speed_rpm is not None:
            _number(self.maximum_speed_rpm, "invalid_speed", "maximum_speed_rpm", "rpm", above=0)
        if self.torque_limit_lbf_ft is not None:
            _number(self.torque_limit_lbf_ft, "invalid_torque_limit", "torque_limit_lbf_ft",
                    "lbf ft", above=0)


@dataclass(frozen=True)
class PumpFit:
    """One pump against the duty. A margin is limit minus need: negative means broken.

    ``speed_low_rpm`` goes with the high end of the efficiency range and ``speed_high_rpm`` with
    the low end. Speed and surface torque margins are taken at ``speed_high_rpm``. ``violates``
    names the limits broken over the whole range, ``violates_in_part`` those broken only at the
    lower efficiencies, and ``unknown`` what could not be checked. ``None`` means not known.

    A torque limit is broken when the known part of the torque already exceeds it, even if pump
    friction or rod drag is not known. A surface limit can then be in ``violates_in_part`` and in
    ``unknown``: broken at the lower efficiencies, not settled at the higher ones.
    """

    name: str
    speed_low_rpm: float
    speed_high_rpm: float
    pressure_margin_psi: float | None
    speed_margin_rpm: float | None
    hydraulic_torque_lbf_ft: float
    pump_friction_torque_lbf_ft: float | None
    pump_torque_lbf_ft: float | None
    pump_torque_margin_lbf_ft: float | None
    surface_torque_low_lbf_ft: float | None
    surface_torque_high_lbf_ft: float | None
    surface_torque_margin_lbf_ft: float | None
    violates: tuple[str, ...]
    violates_in_part: tuple[str, ...]
    unknown: tuple[str, ...]


@dataclass(frozen=True)
class PumpComparison:
    """The pumps in the order you gave them; no order of merit."""

    differential_pressure_psi: float
    pumps: tuple[PumpFit, ...]
    diagnostics: tuple[str, ...]


def _efficiencies(value) -> tuple[float, float]:
    ends = tuple(_iterable(value, "efficiency_range", code="invalid_efficiency_range"))
    if len(ends) != 2:
        raise _rejection("invalid_efficiency_range", "efficiency_range",
                         "efficiency_range must hold its low and high ends")
    low, high = (_number(end, "invalid_efficiency_range", "efficiency_range", "fraction",
                         above=0, maximum=1) for end in ends)
    if low > high:
        raise _rejection("invalid_efficiency_range", "efficiency_range",
                         f"the low efficiency {low!r} is above the high one {high!r}",
                         value=low, limit=high)
    return low, high


def _surface(sections, hydraulic: float, friction: float, speed: float) -> float | None:
    """Polished rod torque, or None where the laminar drag of ``rods`` does not hold."""
    try:
        return rod_torque(sections, hydraulic_torque_lbf_ft=hydraulic,
                          pump_friction_torque_lbf_ft=friction,
                          speed_rpm=speed).surface_torque_lbf_ft
    except WellkitError as error:
        if error.code != "rod_drag_not_laminar":
            raise
        return None


def _margin(limit: float | None, need: float | None) -> float | None:
    return None if limit is None or need is None else limit - need


def check_pumps(options: tuple[PumpOption, ...], *, intake_rate_with_diluent_bbl_day: float,
                intake_pressure_psia: float, discharge_pressure_psia: float,
                efficiency_range: tuple[float, float], friction_share_of_rated_torque: float,
                rod_sections: tuple[RodSection, ...] | None = None,
                surface_torque_limit_lbf_ft: float | None = None) -> PumpComparison:
    """Speed, margins and broken limits of each of your pumps for one rate and two pressures.

    ``intake_rate_with_diluent_bbl_day`` is everything the pump must swallow, in barrels at intake conditions:
    oil, water, diluent and any free gas that goes through it. The speed is that rate over
    displacement times efficiency, at both ends of ``efficiency_range``, which you take from your
    own tests: it is not predicted and slip is not modelled.

    Pump friction is ``friction_share_of_rated_torque`` times the hydraulic torque at the rated
    pressure, the convention of the Petroleum Engineering Handbook example; take the share from
    your bench test or supplier. It does not change with speed or pressure here.

    ``rod_sections`` adds the drag on the rods of ``wellkit.rods.rod_torque`` at both speeds; rod
    stress and axial load are not checked. ``surface_torque_limit_lbf_ft`` needs the sections.
    """
    rows = tuple(_iterable(options, "options", code="invalid_options"))
    if not rows or any(type(row) is not PumpOption for row in rows):
        raise _rejection("invalid_options", "options", "options must hold at least one PumpOption")
    names = [row.name for row in rows]
    if len(set(names)) != len(names):
        raise _rejection("repeated_pump_name", "options", "every pump needs its own name")
    rate = _number(intake_rate_with_diluent_bbl_day, "invalid_rate", "intake_rate_with_diluent_bbl_day", "bbl/d", above=0)
    low, high = _efficiencies(efficiency_range)
    share = _number(friction_share_of_rated_torque, "invalid_friction_share",
                    "friction_share_of_rated_torque", "fraction", minimum=0)
    sections = None
    if rod_sections is not None:
        sections = tuple(_iterable(rod_sections, "rod_sections", code="invalid_sections"))
        if not sections or any(type(row) is not RodSection for row in sections):
            raise _rejection("invalid_sections", "rod_sections",
                             "rod_sections must hold at least one RodSection")
    surface_limit = None
    if surface_torque_limit_lbf_ft is not None:
        surface_limit = _number(surface_torque_limit_lbf_ft, "invalid_torque_limit",
                                "surface_torque_limit_lbf_ft", "lbf ft", above=0)
        if sections is None:
            raise _rejection("incomplete_surface_torque_inputs", "rod_sections",
                             "a surface torque limit needs rod_sections")
    fits = []
    difference = 0.0
    for row in rows:
        load = pump_load(displacement_bbl_day_per_rpm=row.displacement_bbl_day_per_rpm,
                         intake_pressure_psia=intake_pressure_psia,
                         discharge_pressure_psia=discharge_pressure_psia)
        difference = load.differential_pressure_psi
        hydraulic = load.hydraulic_torque_not_shaft_lbf_ft
        try:
            slow = speed_rpm(rate, row.displacement_bbl_day_per_rpm, high)
            fast = speed_rpm(rate, row.displacement_bbl_day_per_rpm, low)
        except ZeroDivisionError:
            slow = fast = float("inf")
        if not isfinite(fast) or slow <= 0:
            raise _rejection("numeric_range", "speed_high_rpm",
                             "speed_high_rpm is not representable as a float")
        rated = row.rated_differential_pressure_psi
        friction = 0.0 if share == 0 else None
        if share and rated is not None:
            friction = share * pump_load(
                displacement_bbl_day_per_rpm=row.displacement_bbl_day_per_rpm,
                intake_pressure_psia=0,
                discharge_pressure_psia=rated).hydraulic_torque_not_shaft_lbf_ft
        torque = None if friction is None else hydraulic + friction
        surface_low = surface_high = None
        # Friction and drag are never negative: what is known of a torque is a floor for it.
        floor = hydraulic + (friction or 0.0)
        floor_low = floor_high = floor
        if sections is not None:
            drag_low = _surface(sections, hydraulic, friction or 0.0, slow)
            drag_high = _surface(sections, hydraulic, friction or 0.0, fast)
            floor_low = floor if drag_low is None else drag_low
            floor_high = floor if drag_high is None else drag_high
            if friction is not None:
                surface_low, surface_high = drag_low, drag_high
        pressure_margin = _margin(rated, difference)
        speed_margin = _margin(row.maximum_speed_rpm, fast)
        torque_margin = _margin(row.torque_limit_lbf_ft, torque)
        surface_margin = _margin(surface_limit, surface_high)

        violates, partly, unknown = [], [], []
        if rated is None:
            unknown.append("rated_differential_pressure")
        elif pressure_margin < 0:
            violates.append("rated_differential_pressure")
        maximum = row.maximum_speed_rpm
        if maximum is None:
            unknown.append("maximum_speed")
        elif slow > maximum:
            violates.append("maximum_speed")
        elif fast > maximum:
            partly.append("maximum_speed")
        if row.torque_limit_lbf_ft is not None and floor > row.torque_limit_lbf_ft:
            violates.append("pump_torque_limit")
        elif row.torque_limit_lbf_ft is None or torque is None:
            unknown.append("pump_torque_limit")
        # Surface torque rises with speed, so the slow end alone settles a limit broken throughout.
        if surface_limit is not None and floor_low > surface_limit:
            violates.append("surface_torque_limit")
        else:
            if surface_limit is not None and floor_high > surface_limit:
                partly.append("surface_torque_limit")
            if surface_limit is None or surface_high is None:
                unknown.append("surface_torque_limit")

        fit = PumpFit(
            name=row.name, speed_low_rpm=slow, speed_high_rpm=fast,
            pressure_margin_psi=pressure_margin, speed_margin_rpm=speed_margin,
            hydraulic_torque_lbf_ft=hydraulic, pump_friction_torque_lbf_ft=friction,
            pump_torque_lbf_ft=torque, pump_torque_margin_lbf_ft=torque_margin,
            surface_torque_low_lbf_ft=surface_low, surface_torque_high_lbf_ft=surface_high,
            surface_torque_margin_lbf_ft=surface_margin, violates=tuple(violates),
            violates_in_part=tuple(partly), unknown=tuple(unknown))
        for field, value in vars(fit).items():
            if type(value) is float and not isfinite(value):
                raise _rejection("numeric_range", field, f"{field} is not representable as a float")
        fits.append(fit)
    zero = ("pump_friction_declared_zero",) if share == 0 else ()
    return PumpComparison(difference, tuple(fits), _EVERY + zero)


_public(__name__)
