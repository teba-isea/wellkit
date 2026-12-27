"""Intake pressure and rate after a change of pump speed. See preview/docs/speed-change.md.

Import these names from ``wellkit_preview.pcp``.
"""

from dataclasses import dataclass, fields
from datetime import date
from math import exp, isfinite
from typing import Literal

from wellkit.pumped_test import PumpedWellTest

from ._boundary import public as _public
from ._kernels import pcp_speed as _kernel
from ._validation import _date, _iterable, _number, _rejection

__all__ = [
    "SpeedTest", "PastSpeedChange", "SpeedCalibration", "calibrate_speed_change",
    "LimitCheck", "SpeedChange", "speed_change",
    "DatedSpeedTest", "ExcludedSpeedPair", "SpeedChangePairs", "pair_speed_changes", "speed_test",
]


def _finite(record):
    """Refuse a result that overflowed instead of returning inf or nan."""
    for field in fields(record):
        value = getattr(record, field.name)
        if type(value) is float and not isfinite(value):
            raise _rejection("numeric_range", field.name,
                             f"{field.name} is not representable as a float")
    return record


# Said next to the coupled rate, always.
_COUPLED_NOTE = ("A gain over the proportional rule is not validated for this rate. "
                 "Use proportional_liquid_without_diluent_stb_day as the headline figure.")


def _inflow_window(inflow, bubblepoint) -> None:
    if inflow not in (None, "straight_line", "vogel"):
        raise _rejection("invalid_option", "inflow", "inflow must be 'straight_line', 'vogel' or "
                         "None when it is not declared")
    if inflow == "vogel" and bubblepoint is None:
        raise _rejection("invalid_option", "bubblepoint_pressure_psia",
                         "inflow='vogel' needs bubblepoint_pressure_psia")
    if inflow == "straight_line" and bubblepoint is not None:
        raise _rejection("invalid_option", "bubblepoint_pressure_psia",
                         "a straight line takes no bubblepoint_pressure_psia; leave inflow out "
                         "to let the bubblepoint decide")
    if bubblepoint is not None:
        _number(bubblepoint, "invalid_pressure", "bubblepoint_pressure_psia", "psia", minimum=0)


# Below this the two readings of the shortfall can differ a lot; a convention of Wellkit.
_LOW_EFFICIENCY = 0.7


def _efficiency_fraction(value) -> None:
    number = _number(value, "invalid_fraction", "volumetric_efficiency", "fraction", above=0)
    if number > 1.5:
        raise _rejection("invalid_fraction", "volumetric_efficiency",
                         f"volumetric_efficiency = {number!r} looks like a percent; give a "
                         "fraction (0.6, not 60)", value=number, unit="fraction", limit=1.5)


def _diluent(rate, injection) -> None:
    if rate is not None:
        _number(rate, "invalid_rate", "diluent_rate_stb_day", "STB/d", minimum=0)
    if injection not in (None, "below_pump", "above_pump"):
        raise _rejection("invalid_option", "diluent_injection",
                         "diluent_injection must be 'below_pump' or 'above_pump'")


def _test_values(speed, rate, record: str = "") -> None:
    _number(speed, "invalid_speed", record + "speed_rpm", "rpm", above=0)
    _number(rate, "invalid_rate", record + "liquid_without_diluent_stb_day", "STB/d", above=0)


@dataclass(frozen=True)
class SpeedTest:
    """One stabilised test: what the pump lifted at one speed.

    ``liquid_without_diluent_stb_day`` is oil plus water with any diluent taken off.
    ``diluent_rate_stb_day`` is the injected diluent, 0 without any, and ``diluent_injection``
    says where it enters, as in ``surface_efficiency``: ``"below_pump"`` goes through the pump,
    ``"above_pump"`` joins the stream after it. ``volumetric_efficiency`` is a fraction (0.6, not
    60): the liquid through the pump, diluent below it included, over displacement times speed.
    Above 1 it is computed as 1; above 1.5 it is refused as a percent.
    """

    speed_rpm: float
    liquid_without_diluent_stb_day: float
    intake_pressure_psia: float
    volumetric_efficiency: float
    diluent_rate_stb_day: float
    diluent_injection: Literal["below_pump", "above_pump"]

    def __post_init__(self):
        _test_values(self.speed_rpm, self.liquid_without_diluent_stb_day)
        _number(self.intake_pressure_psia, "invalid_pressure", "intake_pressure_psia", "psia",
                above=0)
        _efficiency_fraction(self.volumetric_efficiency)
        if self.diluent_rate_stb_day is None or self.diluent_injection is None:
            raise _rejection("invalid_option", "diluent_injection",
                             "give diluent_rate_stb_day, 0 without any, and diluent_injection")
        _diluent(self.diluent_rate_stb_day, self.diluent_injection)


def _pumped_diluent(test) -> float:
    return float(test.diluent_rate_stb_day) if test.diluent_injection == "below_pump" else 0.0


def _well(value) -> str:
    if type(value) is not str or not value:
        raise _rejection("invalid_past_changes", "well", "well must be a non-empty name")
    return value


@dataclass(frozen=True)
class PastSpeedChange:
    """A speed change you already made: the test before it and what was measured after it."""

    well: str
    before: SpeedTest
    new_speed_rpm: float
    measured_liquid_without_diluent_stb_day: float
    measured_intake_pressure_psia: float
    diluent_changed: bool = False

    def __post_init__(self):
        _well(self.well)
        if type(self.before) is not SpeedTest:
            raise _rejection("invalid_past_changes", "before", "before must be a SpeedTest")
        _number(self.new_speed_rpm, "invalid_speed", "new_speed_rpm", "rpm", above=0)
        _number(self.measured_liquid_without_diluent_stb_day, "invalid_rate", "measured_liquid_without_diluent_stb_day", "STB/d",
                above=0)
        _number(self.measured_intake_pressure_psia, "invalid_pressure",
                "measured_intake_pressure_psia", "psia", above=0)
        if type(self.diluent_changed) is not bool:
            raise _rejection("invalid_past_changes", "diluent_changed",
                             "diluent_changed must be True or False")


def _reservoir(value) -> float:
    return _number(value, "invalid_pressure", "reservoir_pressure_psia", "psia", above=0)


def _rows(changes: tuple) -> tuple:
    return tuple((c.well, float(c.before.liquid_without_diluent_stb_day),
                  float(c.before.intake_pressure_psia), float(c.before.speed_rpm),
                  float(c.before.volumetric_efficiency), float(c.new_speed_rpm),
                  float(c.measured_liquid_without_diluent_stb_day), float(c.measured_intake_pressure_psia),
                  _pumped_diluent(c.before))
                 for c in changes)


@dataclass(frozen=True)
class SpeedCalibration:
    """Your past speed changes, the reservoir pressure used with them and the errors on them.

    ``reservoir_pressure_psia`` is an effective value of this model, not a measured pressure. When
    it was calibrated, each error was taken with a value calibrated without that well. Errors are
    measured minus predicted: ``ln`` of the ratio for rates, psi for intake pressure.
    ``changes_above_reservoir_pressure`` counts past changes that started at or above the pressure
    used; those are predicted as proportional rate and unchanged pressure.
    """

    reservoir_pressure_psia: float
    reservoir_pressure_source: Literal["declared", "calibrated"]
    proportional_rate_log_residuals: tuple[float, ...]
    coupled_rate_log_residuals: tuple[float, ...]
    intake_pressure_residuals_psi: tuple[float, ...]
    wells: int
    changes_above_reservoir_pressure: int
    changes: tuple[PastSpeedChange, ...]


def calibrate_speed_change(changes: tuple[PastSpeedChange, ...], *,
                           reservoir_pressure_psia: float | None = None) -> SpeedCalibration:
    """Errors of ``speed_change`` on your own past changes, and the reservoir pressure behind them.

    Without ``reservoir_pressure_psia`` the pressure is the value from 100 to 5000 psia, in steps
    of 10, with the least mean absolute error of intake pressure; it needs at least 10 changes of
    at least 5 wells, a limit chosen by Wellkit. With a declared pressure any number of changes is
    read, and nothing is calibrated.
    """
    rows = tuple(_iterable(changes, "changes", code="invalid_past_changes"))
    if not rows or any(type(row) is not PastSpeedChange for row in rows):
        raise _rejection("invalid_past_changes", "changes",
                         "changes must hold at least one PastSpeedChange")
    values = _rows(rows)
    wells = len({row.well for row in rows})
    if reservoir_pressure_psia is None:
        if len(rows) < 10 or wells < 5:
            raise _rejection("too_few_past_changes", "changes",
                             "calibrating the reservoir pressure needs at least 10 past changes "
                             f"of 5 wells, got {len(rows)} of {wells}; declare the pressure "
                             "instead", value=len(rows), unit="changes", limit=10.0)
        reservoir, by_well = _kernel.calibrate(values)
        source = "calibrated"
        if reservoir == _kernel.GRID[0] or all(row[2] >= reservoir for row in values):
            raise _rejection("no_pressure_response", "changes",
                             "the past changes show no pressure response: the best reservoir "
                             "pressure is the floor of the search, so none is calibrated; "
                             "declare it instead", value=reservoir, unit="psia")
    else:
        reservoir, source = _reservoir(reservoir_pressure_psia), "declared"
        by_well = {row.well: reservoir for row in rows}
    proportional, coupled, pressure = _kernel.residuals(values, by_well)
    if not all(map(isfinite, proportional + coupled + pressure)):
        raise _rejection("numeric_range", "changes",
                         "an error on a past change is not representable as a float")
    return SpeedCalibration(
        reservoir_pressure_psia=reservoir, reservoir_pressure_source=source,
        proportional_rate_log_residuals=proportional, coupled_rate_log_residuals=coupled,
        intake_pressure_residuals_psi=pressure, wells=wells,
        changes_above_reservoir_pressure=sum(row[2] >= reservoir for row in values),
        changes=rows)


@dataclass(frozen=True)
class LimitCheck:
    """Your lowest intake pressure against the readings and against what happened before.

    ``statement`` is ``"above"`` when every reading considered (see ``SpeedChange``) is at or
    above the limit, ``"below"`` when every one is under it and ``"depends"`` otherwise. Then
    ``depends_on`` names what decides, ``"shortfall"`` (gas or slip) and ``"inflow"`` (straight
    or curved), and ``settled_by`` the measurement that would settle it:
    ``"test_at_a_second_speed"``, rate and intake pressure at another speed (a rate that rises
    more than the speed points to slip, less to gas), or ``"bubblepoint_pressure"``, to compare
    with the intake pressure. ``"above"`` is not a guarantee: the well can fall outside every
    reading. ``range_below_limit`` says whether the low end of the range of ``intake_pressure_psia``
    is under the limit, None without a range. ``frequency_below_limit`` is a count, not a
    probability of the model: among your past changes in the same direction, the share whose
    relative change of intake pressure, applied to the pressure of this test, ends below the
    limit. It is None when there is no such change.
    """

    intake_pressure_limit_psia: float
    statement: Literal["above", "below", "depends"]
    depends_on: tuple[str, ...]
    settled_by: tuple[str, ...]
    range_below_limit: bool | None
    past_changes_same_direction: int
    past_changes_below_limit: int
    frequency_below_limit: float | None


@dataclass(frozen=True)
class SpeedChange:
    """Rate and intake pressure expected at a new speed.

    ``proportional_liquid_without_diluent_stb_day`` is the headline rate: the rate of the test times the speed
    ratio. ``coupled_liquid_without_diluent_stb_day`` comes with the intake pressure from the coupled inflow and
    pump; read ``coupled_rate_note``.

    A test does not say why the pump delivers less than it displaces, nor how the inflow bends.
    ``intake_pressure_psia`` takes the whole shortfall as free gas and a straight-line inflow;
    ``slip_intake_pressure_psia`` (with its rate) takes it as slip that does not change with
    speed or pressure. ``gas_vogel_intake_pressure_psia`` and ``slip_vogel_intake_pressure_psia``
    are the same two with a curved inflow, None when it is not considered: a straight line was
    declared, or the bubblepoint is at or below the test and straight-line pressures.
    ``unfavourable_intake_pressure_psia`` is the lowest reading considered, named by
    ``unfavourable_reading``; ``near_pumped_off`` uses it and ``limit`` compares all of them.
    It is not a proven bound on the well. Each range is built from the errors on your past changes, at
    ``level``; without enough of them it is None and ``no_range_reason`` says why.
    """

    proportional_liquid_without_diluent_stb_day: float
    proportional_liquid_without_diluent_low_stb_day: float | None
    proportional_liquid_without_diluent_high_stb_day: float | None
    coupled_liquid_without_diluent_stb_day: float
    coupled_liquid_without_diluent_low_stb_day: float | None
    coupled_liquid_without_diluent_high_stb_day: float | None
    coupled_rate_note: str
    intake_pressure_psia: float
    intake_pressure_low_psia: float | None
    intake_pressure_high_psia: float | None
    reservoir_pressure_psia: float
    reservoir_pressure_source: Literal["declared", "calibrated"]
    level: float
    past_changes: int
    no_range_reason: Literal["no_past_changes", "too_few_past_changes"] | None
    limit: LimitCheck | None
    diagnostics: tuple[str, ...]
    slip_liquid_without_diluent_stb_day: float
    slip_intake_pressure_psia: float
    unfavourable_intake_pressure_psia: float
    unfavourable_reading: Literal["gas_straight_line", "slip_straight_line", "gas_vogel",
                                  "slip_vogel"]
    gas_vogel_intake_pressure_psia: float | None
    slip_vogel_intake_pressure_psia: float | None


def speed_change(before: SpeedTest, *, new_speed_rpm: float,
                 reservoir_pressure_psia: float | None = None,
                 calibration: SpeedCalibration | None = None,
                 intake_pressure_limit_psia: float | None = None,
                 level: float = 0.8,
                 inflow: Literal["straight_line", "vogel"] | None = None,
                 bubblepoint_pressure_psia: float | None = None) -> SpeedChange:
    """Intake pressure and rate after a change of speed, from the last test of the well.

    ``inflow`` declares the shape for the readings and the limit: ``"straight_line"``, or
    ``"vogel"`` with ``bubblepoint_pressure_psia``, a straight line above it and Vogel's curve
    below (at or above the reservoir pressure it is Vogel alone). Not declared (None), both
    shapes are read; the curve is Vogel alone unless ``bubblepoint_pressure_psia`` is given. A
    bubblepoint at or below the test and straight-line pressures leaves no curve to read. The
    central values do not depend on either: they are those of a
    straight-line inflow and a pump whose shortfall is all free gas, at the same pump, completion,
    water cut, diluent rate and reservoir pressure. A declared reservoir pressure wins over the one
    of ``calibration``, and the errors are then taken again with it. The function answers for the
    speed you give; it never chooses one.
    """
    if type(before) is not SpeedTest:
        raise _rejection("invalid_state", "before", "before must be a SpeedTest")
    speed = _number(new_speed_rpm, "invalid_speed", "new_speed_rpm", "rpm", above=0)
    level = _number(level, "invalid_level", "level", "fraction", above=0, maximum=1)
    if level == 1:
        raise _rejection("invalid_level", "level", "level must be below 1", value=level,
                         unit="fraction", limit=1.0)
    limit = None if intake_pressure_limit_psia is None else _number(
        intake_pressure_limit_psia, "invalid_limit", "intake_pressure_limit_psia", "psia",
        above=0)
    if calibration is not None and type(calibration) is not SpeedCalibration:
        raise _rejection("invalid_past_changes", "calibration",
                         "calibration must come from calibrate_speed_change")
    _inflow_window(inflow, bubblepoint_pressure_psia)
    if reservoir_pressure_psia is not None:
        reservoir, source = _reservoir(reservoir_pressure_psia), "declared"
        if calibration is not None:
            calibration = calibrate_speed_change(calibration.changes,
                                                 reservoir_pressure_psia=reservoir)
    elif calibration is not None:
        reservoir = _reservoir(calibration.reservoir_pressure_psia)
        source = calibration.reservoir_pressure_source
    else:
        raise _rejection("unknown_reservoir_pressure", "reservoir_pressure_psia",
                         "declare reservoir_pressure_psia or give a calibration from past changes")
    rate = float(before.liquid_without_diluent_stb_day)
    pressure = float(before.intake_pressure_psia)
    if not reservoir > pressure:
        raise _rejection("reservoir_pressure_not_above_intake", "reservoir_pressure_psia",
                         f"the reservoir pressure, {reservoir!r} psia, must be above the intake "
                         f"pressure of the test, {pressure!r} psia", value=reservoir, unit="psia",
                         limit=pressure)
    ratio = speed / float(before.speed_rpm)
    efficiency = float(before.volumetric_efficiency)
    coupled, after = _kernel.respond(rate, pressure, ratio, efficiency, reservoir,
                                           _pumped_diluent(before))
    if not coupled > 0:
        raise _rejection("no_inflow_at_speed", "new_speed_rpm",
                         "at this speed the pump does not lift more than the diluent that "
                         "enters below it", value=speed, unit="rpm")
    slip_rate, slip_after = _kernel.respond_slip(rate, pressure, ratio, efficiency,
                                                       reservoir, _pumped_diluent(before))
    straight = [("gas_straight_line", after), ("slip_straight_line", slip_after)]
    curved = []
    if inflow != "straight_line":
        bubble = reservoir if bubblepoint_pressure_psia is None else float(bubblepoint_pressure_psia)
        # Above the bubblepoint the curve is the straight line: nothing else to read there.
        if bubble > min(pressure, after, slip_after):
            gas_vogel, slip_vogel = _kernel.respond_curved(
                rate, pressure, ratio, efficiency, reservoir, bubble, _pumped_diluent(before))
            curved = [("gas_vogel", gas_vogel), ("slip_vogel", slip_vogel)]
    shapes = [curved or straight] if inflow == "vogel" else [straight] + ([curved] if curved else [])
    decided, unfavourable = min((item for pair in shapes for item in pair),
                                key=lambda item: item[1])
    proportional = rate * ratio

    changes = () if calibration is None else calibration.changes
    bands = [None, None, None]
    if calibration is not None:
        bands = [_kernel.limits(values, level) for values in (
            calibration.proportional_rate_log_residuals, calibration.coupled_rate_log_residuals,
            calibration.intake_pressure_residuals_psi)]

    def scaled(central: float, band):
        if band is None:
            return None, None
        return central * exp(min(band[0], 700.0)), central * exp(min(band[1], 700.0))

    low, high, outside = None, None, False
    if bands[2] is not None:
        low, high = after + bands[2][0], after + bands[2][1]
        # The intake pressure lies between 0 and the reservoir pressure. A range wholly outside
        # says the past errors do not fit this well; clipped, it would look certain.
        outside = high <= 0 or low >= reservoir
        low, high = (None, None) if outside else (max(0.0, low), min(reservoir, high))

    diagnostics = []
    if outside:
        diagnostics.append("pressure_range_outside_bounds")
    if any(band is not None for band in bands) and calibration.wells < 5:
        diagnostics.append("range_from_few_wells")
    if efficiency > 1:
        diagnostics.append("efficiency_above_one")
    if efficiency < _LOW_EFFICIENCY:
        diagnostics.append("low_efficiency")
    depends_on, settled_by, statement = (), (), None
    if limit is not None:
        under = [[value < limit for _, value in pair] for pair in shapes]
        flat = [value for pair in under for value in pair]
        statement = "below" if all(flat) else "depends" if any(flat) else "above"
        if any(len(set(pair)) == 2 for pair in under):
            depends_on += ("shortfall",)
            settled_by += ("test_at_a_second_speed",)
            diagnostics.append("limit_depends_on_shortfall_reading")
        if len(under) == 2 and under[0] != under[1]:
            depends_on += ("inflow",)
            needed = "bubblepoint_pressure" if bubblepoint_pressure_psia is None \
                else "test_at_a_second_speed"
            settled_by += (needed,) if needed not in settled_by else ()
            diagnostics.append("limit_depends_on_inflow")
    if unfavourable < 14.7:
        diagnostics.append("near_pumped_off")
    if ratio < 1:
        diagnostics.append("pressure_gain_not_shown_for_decrease")
    if changes:
        ratios = [c.new_speed_rpm / c.before.speed_rpm for c in changes]
        if not min(ratios) <= ratio <= max(ratios):
            diagnostics.append("speed_ratio_outside_history")
        if any(c.diluent_changed for c in changes):
            diagnostics.append("diluent_changed_in_history")
        if calibration.changes_above_reservoir_pressure:
            diagnostics.append("past_change_above_reservoir_pressure")
        if source == "calibrated" and reservoir in (_kernel.GRID[0],
                                                    _kernel.GRID[-1]):
            diagnostics.append("calibration_at_search_limit")

    check = None
    if limit is not None:
        same = [c for c in changes
                if ratio != 1 and (c.new_speed_rpm - c.before.speed_rpm) * (ratio - 1) > 0]
        below = sum(pressure * (c.measured_intake_pressure_psia / c.before.intake_pressure_psia)
                    < limit for c in same)
        check = LimitCheck(
            intake_pressure_limit_psia=limit, statement=statement, depends_on=depends_on,
            settled_by=settled_by, range_below_limit=None if low is None else low < limit,
            past_changes_same_direction=len(same), past_changes_below_limit=below,
            frequency_below_limit=below / len(same) if same else None)

    proportional_low, proportional_high = scaled(proportional, bands[0])
    coupled_low, coupled_high = scaled(coupled, bands[1])
    return _finite(SpeedChange(
        proportional_liquid_without_diluent_stb_day=proportional,
        proportional_liquid_without_diluent_low_stb_day=proportional_low,
        proportional_liquid_without_diluent_high_stb_day=proportional_high,
        coupled_liquid_without_diluent_stb_day=coupled, coupled_liquid_without_diluent_low_stb_day=coupled_low,
        coupled_liquid_without_diluent_high_stb_day=coupled_high, coupled_rate_note=_COUPLED_NOTE,
        intake_pressure_psia=after, intake_pressure_low_psia=low,
        intake_pressure_high_psia=high, reservoir_pressure_psia=reservoir,
        reservoir_pressure_source=source, level=level, past_changes=len(changes),
        no_range_reason="no_past_changes" if calibration is None
        else "too_few_past_changes" if bands[2] is None else None,
        limit=check, diagnostics=tuple(diagnostics),
        slip_liquid_without_diluent_stb_day=slip_rate, slip_intake_pressure_psia=slip_after,
        unfavourable_intake_pressure_psia=unfavourable, unfavourable_reading=decided,
        gas_vogel_intake_pressure_psia=curved[0][1] if curved else None,
        slip_vogel_intake_pressure_psia=curved[1][1] if curved else None))


@dataclass(frozen=True)
class DatedSpeedTest:
    """One test of one well, to be paired with the next one.

    The values are those of ``SpeedTest``. ``None`` says a reading is missing: intake pressure,
    efficiency, diluent rate (0 without diluent), where it enters or the pump in the well.
    """

    well: str
    date: date
    speed_rpm: float
    liquid_without_diluent_stb_day: float
    intake_pressure_psia: float | None
    volumetric_efficiency: float | None
    diluent_rate_stb_day: float | None
    diluent_injection: Literal["below_pump", "above_pump"] | None
    pump: str | None

    def __post_init__(self):
        _well(self.well)
        _date(self.date, "date")
        _test_values(self.speed_rpm, self.liquid_without_diluent_stb_day)
        if self.intake_pressure_psia is not None:
            _number(self.intake_pressure_psia, "invalid_pressure", "intake_pressure_psia",
                    "psia", above=0)
        if self.volumetric_efficiency is not None:
            _efficiency_fraction(self.volumetric_efficiency)
        _diluent(self.diluent_rate_stb_day, self.diluent_injection)
        if self.pump is not None and type(self.pump) is not str:
            raise _rejection("invalid_past_changes", "pump", "pump must be a name or None")


@dataclass(frozen=True)
class ExcludedSpeedPair:
    """Two consecutive tests of a well that are not used as a past change, and why."""

    well: str
    before_date: date
    after_date: date
    reason: Literal["same_date", "too_far_apart", "pump_changed", "speed_change_too_small",
                    "missing_intake_pressure", "missing_efficiency", "missing_diluent_rate",
                    "missing_diluent_injection", "diluent_injection_changed"]


@dataclass(frozen=True)
class SpeedChangePairs:
    changes: tuple[PastSpeedChange, ...]
    excluded: tuple[ExcludedSpeedPair, ...]


def pair_speed_changes(tests: tuple[DatedSpeedTest, ...], *, max_days: int,
                       min_speed_change_fraction: float) -> SpeedChangePairs:
    """Pair each test of a well with the next one into past speed changes.

    Tests are ordered by well and date. A pair is used when the dates differ by at most
    ``max_days``, neither date holds a second test of the well (which one was the state is not
    known), the pump is not recorded as different, the speed changed by at least
    ``min_speed_change_fraction`` of the first speed, and the readings are there. The first
    failing condition is the reason of an excluded pair. Nothing checks that each test was
    stabilised, or that water cut and reservoir pressure stayed. A pair also needs both diluent
    rates, the place of a diluent above 0 and the same place in both. ``diluent_changed`` marks a
    pair whose two diluent rates differ.
    """
    rows = tuple(_iterable(tests, "tests", code="invalid_past_changes"))
    if any(type(row) is not DatedSpeedTest for row in rows):
        raise _rejection("invalid_past_changes", "tests", "tests must hold DatedSpeedTest")
    days = _number(max_days, "invalid_option", "max_days", "days", above=0)
    smallest = _number(min_speed_change_fraction, "invalid_option",
                       "min_speed_change_fraction", "fraction", above=0)
    ordered = sorted(rows, key=lambda row: (row.well, row.date))
    dates = [(row.well, row.date) for row in ordered]
    repeated = {key for key, after in zip(dates, dates[1:]) if key == after}
    changes, excluded = [], []
    for first, last in zip(ordered, ordered[1:]):
        if first.well != last.well:
            continue
        if repeated & {(first.well, first.date), (last.well, last.date)}:
            reason = "same_date"
        elif (last.date - first.date).days > days:
            reason = "too_far_apart"
        elif None not in (first.pump, last.pump) and first.pump != last.pump:
            reason = "pump_changed"
        # A relative tolerance keeps a change of exactly the smallest size.
        elif abs(last.speed_rpm - first.speed_rpm) < smallest * first.speed_rpm * (1 - 1e-12):
            reason = "speed_change_too_small"
        elif first.intake_pressure_psia is None or last.intake_pressure_psia is None:
            reason = "missing_intake_pressure"
        elif first.volumetric_efficiency is None:
            reason = "missing_efficiency"
        elif None in (first.diluent_rate_stb_day, last.diluent_rate_stb_day):
            reason = "missing_diluent_rate"
        elif any(row.diluent_rate_stb_day > 0 and row.diluent_injection is None
                 for row in (first, last)):
            reason = "missing_diluent_injection"
        elif (first.diluent_rate_stb_day > 0 and last.diluent_rate_stb_day > 0
              and first.diluent_injection != last.diluent_injection):
            reason = "diluent_injection_changed"
        else:
            changes.append(PastSpeedChange(
                well=first.well,
                before=SpeedTest(first.speed_rpm, first.liquid_without_diluent_stb_day,
                                 first.intake_pressure_psia, first.volumetric_efficiency,
                                 first.diluent_rate_stb_day,
                                 first.diluent_injection or "above_pump"),
                new_speed_rpm=last.speed_rpm,
                measured_liquid_without_diluent_stb_day=last.liquid_without_diluent_stb_day,
                measured_intake_pressure_psia=last.intake_pressure_psia,
                diluent_changed=first.diluent_rate_stb_day != last.diluent_rate_stb_day))
            continue
        excluded.append(ExcludedSpeedPair(first.well, first.date, last.date, reason))
    return SpeedChangePairs(changes=tuple(changes), excluded=tuple(excluded))



EfficiencyFrom = Literal["reported", "pump_constant"]


def _conversion_options(efficiency_from, atmospheric_pressure_psi) -> None:
    if efficiency_from not in ("reported", "pump_constant"):
        raise _rejection("invalid_option", "efficiency_from",
                         "efficiency_from must be 'reported' or 'pump_constant'")
    if atmospheric_pressure_psi is not None:
        _number(atmospheric_pressure_psi, "invalid_pressure", "atmospheric_pressure_psi", "psi",
                above=0)


_PAIRED_RATES = ("liquid_without_diluent_stb_day", "diluent_rate_stb_day")


def _dated(test: PumpedWellTest, efficiency_from: str, atmospheric_pressure_psi: float | None,
           compute_missing_rates: bool) -> DatedSpeedTest:
    """The record as ``DatedSpeedTest``; a value the test does not give stays None."""
    if type(compute_missing_rates) is not bool:
        raise _rejection("invalid_option", "compute_missing_rates",
                         "compute_missing_rates must be a boolean")
    filled = test.rates().filled
    blank = [] if compute_missing_rates else [name for name in _PAIRED_RATES if name in filled]
    if blank:
        raise _rejection("rate_computable_not_reported", blank[0],
                         f"the test of {test.date} does not report {', '.join(blank)}; it can be "
                         "computed from the other rates with compute_missing_rates=True")
    rates = test.rates() if compute_missing_rates else test   # the same names on both
    missing = [name for name, value in (
        ("well", test.well), ("date", test.date), ("speed_rpm", test.speed_rpm),
        ("liquid_without_diluent_stb_day", rates.liquid_without_diluent_stb_day))
        if value is None]
    if missing:
        raise _rejection("missing_value", missing[0], f"the test lacks {', '.join(missing)}")
    pressure = test.intake_pressure_psi
    if pressure is not None and test.pressure_basis == "gauge":
        if atmospheric_pressure_psi is None:
            raise _rejection("unknown_atmospheric_pressure", "atmospheric_pressure_psi",
                             "gauge intake pressure needs atmospheric_pressure_psi to be made "
                             "absolute; 14.7 psi is sea level")
        pressure = pressure + atmospheric_pressure_psi
    diluent = rates.diluent_rate_stb_day
    injection = test.diluent_injection
    if injection is None and diluent == 0:
        injection = "above_pump"   # without diluent the place changes nothing
    efficiency = test.volumetric_efficiency
    if efficiency_from == "pump_constant":
        efficiency = None
        constant = test.displacement_bbl_day_per_rpm
        if constant and test.speed_rpm > 0 and diluent is not None and injection is not None:
            pumped = rates.liquid_without_diluent_stb_day + (
                diluent if injection == "below_pump" else 0.0)
            efficiency = pumped / (constant * test.speed_rpm)
    constant = test.displacement_bbl_day_per_rpm
    return DatedSpeedTest(
        well=test.well, date=test.date, speed_rpm=test.speed_rpm,
        liquid_without_diluent_stb_day=rates.liquid_without_diluent_stb_day,
        intake_pressure_psia=pressure, volumetric_efficiency=efficiency,
        diluent_rate_stb_day=diluent, diluent_injection=injection,
        pump=None if constant is None else f"{constant:g} bbl/d/rpm")


def _usable_base(row: DatedSpeedTest) -> SpeedTest:
    missing = [name for name in ("intake_pressure_psia", "volumetric_efficiency",
                                 "diluent_rate_stb_day", "diluent_injection")
               if getattr(row, name) is None]
    if missing:
        raise _rejection("missing_value", missing[0], f"the test of {row.date} lacks "
                         f"{', '.join(missing)}")
    return SpeedTest(row.speed_rpm, row.liquid_without_diluent_stb_day, row.intake_pressure_psia,
                     row.volumetric_efficiency, row.diluent_rate_stb_day, row.diluent_injection)


def speed_test(test: PumpedWellTest, *, efficiency_from: EfficiencyFrom,
               atmospheric_pressure_psi: float | None = None,
               compute_missing_rates: bool = False) -> SpeedTest:
    """The ``SpeedTest`` of one test record, refusing what the test does not say.

    ``efficiency_from="reported"`` takes ``volumetric_efficiency`` as reported;
    ``"pump_constant"`` computes it as the liquid through the pump, diluent included when it
    enters below it, over displacement times speed. Gauge pressure needs
    ``atmospheric_pressure_psi``. Blank rates are computed only with ``compute_missing_rates``.
    """
    if type(test) is not PumpedWellTest:
        raise _rejection("invalid_tests", "test", "test must be a pumped_test.PumpedWellTest")
    _conversion_options(efficiency_from, atmospheric_pressure_psi)
    return _usable_base(_dated(test, efficiency_from, atmospheric_pressure_psi,
                               compute_missing_rates))


_public(__name__)
