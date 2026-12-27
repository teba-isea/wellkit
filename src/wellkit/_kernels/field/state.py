"""What a well is on the date asked, before any question: refused and why, or ready and at what speed.

A question asks ``WellState.refusal`` first; the order of the reasons is written there and nowhere
else. ``forecast`` reads monthly volumes, and ``job_outcomes`` asks of a past date: neither comes here.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date as Day
from itertools import groupby

from ..chosen_test import ChosenTest, usable_speed
from ..pumped_test import PumpedWellTest, read_rates

_MEASURED = ("oil_rate_stb_day", "water_rate_stb_day", "diluent_rate_stb_day",
             "liquid_without_diluent_stb_day", "liquid_with_diluent_stb_day", "intake_pressure_psi")


@dataclass(frozen=True)
class Refusal:
    """Why a well gets no value. ``last`` are the records of the date it last did produce or had oil."""

    code: str
    reason: str
    date: Day | None = None
    last: tuple[PumpedWellTest, ...] = ()


@dataclass(frozen=True)
class Speed:
    """The speed now, the date it was read and whether ``"readings"`` or the ``"last_test"`` gave it."""

    rpm: float | None
    date: Day
    source: str


@dataclass(frozen=True)
class WellState:
    """One well settled. ``tests`` are its records with the impossible ones marked not valid."""

    tests: tuple[PumpedWellTest, ...] = ()
    unreadable: Refusal | None = None
    stopped: Refusal | None = None
    no_oil: Refusal | None = None           # or oil below zero; never of a stopped well
    impossible: Refusal | None = None       # its latest measurement cannot be true
    speed: Speed | None = None
    speed_conflict: Refusal | None = None   # what would give the speed now disagrees about it

    def refusal(self, *, needs_oil: bool, needs_speed: bool = False) -> Refusal | None:
        """The first reason to give no value; a well with no oil still has liquid and pressure."""
        return (self.unreadable or self.stopped or (self.no_oil if needs_oil else None)
                or self.impossible or (self.speed_conflict if needs_speed else None))


def settle(data, *, readings: Mapping[str, tuple[Day, set[float]]] | None = None,
           tested: Mapping[str, ChosenTest] | None = None) -> dict[str, WellState]:
    """The state of every well of ``data``, a read test table.

    Only sound tests say it, those neither rejected nor impossible, newest first. An impossible one
    newer than a stop is named in the reason. ``readings`` holds the date and the speeds of the latest reading of a well, more than one when they
    disagree, and ``tested`` the test its value would come from; without them no speed is settled.
    """
    readings, tested, settled = readings or {}, tested or {}, {}
    for well in data.names:
        tests, reading = data.sound.get(well, ()), readings.get(well)
        given = [test for test in reversed(data.wells.get(well, ())) if test.valid]
        sound = [test for test in reversed(tests) if test.valid]
        stopped = _stopped(sound)
        no_oil = None if stopped else _no_oil(sound)
        if stopped and reading and reading[0] > stopped.date and min(reading[1]) > 0:
            shown = " or ".join(f"{speed:g}" for speed in sorted(reading[1]))
            stopped = replace(stopped, reason=(
                f"{stopped.reason}; a later reading ({reading[0]}) shows {shown} rpm: "
                "the well may have restarted, test it"))
        speed = _speed(sound, reading, tested.get(well))
        conflict = replace(speed, last=tests) if isinstance(speed, Refusal) else None
        speed = None if conflict else speed
        if speed and speed.source == "readings" and speed.rpm == 0:
            stopped, speed = _stop(speed.date, f"the reading of {speed.date} gives speed 0",
                                   _last(sound, _produces)), None
        false = [test for test in given if (well, test.date) in data.impossible and test not in sound]
        measured = next((test.date for test in given if any(
            getattr(test, name) is not None for name in _MEASURED)), None)
        settled[well] = WellState(
            tests=tests, speed=speed, speed_conflict=conflict, stopped=_doubted(stopped, false, _produces),
            no_oil=_doubted(no_oil, false, lambda test: (measured_oil(test) or 0) > 0),
            unreadable=Refusal(*data.broken[well]) if well in data.broken else None,
            impossible=Refusal(*data.impossible[well, measured])
            if (well, measured) in data.impossible else None)
    return settled


def _doubted(refusal: Refusal | None, false, shows) -> Refusal | None:
    """``refusal``, saying when a later test that cannot be true speaks against it."""
    later = next((test.date for test in false if refusal and test.date > refusal.date and shows(test)),
                 None)
    if later is None:
        return refusal
    return replace(refusal, reason=(
        f"{refusal.reason}; the test of {later}, which cannot be true, shows production: the well "
        "may have restarted, correct that test or test again"))


def _speed(sound, reading, chosen: ChosenTest | None) -> Speed | Refusal | None:
    """A reading says nothing about the speed now when the test used, or a later one, is newer, and
    one of zero says nothing once a later test has read any production or none.

    Records of one date, or readings of one time, that disagree about the speed give none."""
    if reading and not (chosen and reading[0] < chosen.date):
        (day, speeds), source = reading, "readings"
        newer = _last(sound, lambda test: (test.speed_rpm or 0) > 0)
        if newer and newer[0].date > day:
            day, source = newer[0].date, "last_test"
            speeds = {test.speed_rpm for test in newer if test.speed_rpm is not None}
        elif speeds == {0} and any(test.date > day and _reads(test) is not None for test in sound):
            return _of_test(chosen)
        if len(speeds) == 1:
            return Speed(next(iter(speeds)), day, source)
        said = " and ".join(f"{speed:g}" for speed in sorted(speeds))
        if source == "readings":
            return Refusal("conflicting_readings", "two speed readings of this well at one time on "
                           f"{day} disagree: {said} rpm; keep one", day)
        return Refusal("conflicting_tests", f"the records of this well dated {day} disagree about "
                       f"the speed: {said} rpm; keep one, or mark the one you reject valid=False", day)
    return _of_test(chosen)


def _of_test(chosen: ChosenTest | None) -> Speed | None:
    if chosen is None or chosen.differs:
        return None
    return Speed(usable_speed(chosen.test), chosen.date, "last_test")


def _last(sound, shows, before: Day | None = None) -> tuple[PumpedWellTest, ...]:
    """The ``sound`` records of the newest date with one for which ``shows(test)`` is true."""
    day = next((test.date for test in sound
                if (before is None or test.date < before) and shows(test)), None)
    return tuple(test for test in sound if test.date == day)


def _stop(day: Day, what: str, last: tuple[PumpedWellTest, ...]) -> Refusal:
    since = f"last producing test {last[0].date}" if last else "no producing test before it"
    return Refusal("stopped_well", f"stopped: {what}; {since}", day, last)


def _liquid_besides_diluent(rates) -> bool:
    """Total liquid above the diluent injected: the well itself gives something."""
    total = rates.liquid_with_diluent_stb_day
    return total is not None and total > (rates.diluent_rate_stb_day or 0)


def _reads(test) -> str | None:
    """"speed" or "rate" when the test reads it as zero, "" when it shows the well producing."""
    if test.speed_rpm == 0:
        return "speed"
    rates = read_rates(test, True)
    values = [v for v in (rates.oil_rate_stb_day, rates.water_rate_stb_day,
                          rates.liquid_without_diluent_stb_day) if v is not None]
    values = values or [v for v in (rates.liquid_with_diluent_stb_day,) if v is not None]
    if values:
        return "" if any(values) or _liquid_besides_diluent(rates) else "rate"
    return "" if test.speed_rpm else None


def _produces(test) -> bool:
    return _reads(test) == ""


def _zero(state: str, test) -> str:
    rates = read_rates(test, True)
    if state == "speed" and any((v or 0) > 0 for v in (
            rates.oil_rate_stb_day, rates.water_rate_stb_day,
            rates.liquid_without_diluent_stb_day)):
        return "reads speed 0 with a rate above 0: one of the two is wrong"
    return f"reads zero {state}"


def _stopped(sound) -> Refusal | None:
    """The stop when the latest of the ``sound`` tests that says anything reads zero."""
    for day, group in groupby(sound, key=lambda test: test.date):
        states = {_reads(test): test for test in group}
        if "" in states:
            return None
        if zero := states.keys() - {None}:
            return _stop(day, f"the latest valid test, {day}, {_zero(min(zero), states[min(zero)])}",
                         _last(sound, _produces, day))
    return None


def measured_oil(test) -> float | None:
    """The oil rate the test measured, directly or by its other readings."""
    rates = read_rates(test, True)
    oil, without = rates.oil_rate_stb_day, rates.liquid_without_diluent_stb_day
    cut, basis = test.water_cut, test.water_cut_basis
    if oil is None and without is not None and cut is not None and 0 <= cut <= 1:
        total = rates.liquid_with_diluent_stb_day if basis == "with_diluent" else (
            without if basis == "without_diluent" else None)
        if total is not None and total * cut > without * (1 + 1e-9):
            return without - total * cut      # more water than there is liquid besides diluent
    return 0.0 if oil is None and cut == 1 else oil


def _wet(test) -> bool:
    rates = read_rates(test, True)
    return test.water_cut == 1 or _liquid_besides_diluent(rates) or any((v or 0) > 0 for v in (
        rates.water_rate_stb_day, rates.liquid_without_diluent_stb_day))


def _no_oil(sound) -> Refusal | None:
    """Of a well not stopped: the latest sound test that measured oil read none while the well gave
    water or liquid, or gives oil below zero."""
    gave_since = False
    for day, group in groupby(sound, key=lambda test: test.date):
        group = tuple(group)
        measured = [oil for test in group if (oil := measured_oil(test)) is not None]
        if not measured:
            gave_since = gave_since or any(_wet(test) for test in group)
            continue
        if max(measured) > 0:
            return None
        if min(measured) < 0:
            code, reason = "oil_below_zero", (
                f"contradiction in the test of {day}: its water and diluent are more than "
                "its liquid, so oil is below zero; correct it or set valid=False")
        elif gave_since or any(_wet(test) for test in group if measured_oil(test) is not None):
            code, reason = "no_oil", (
                f"no oil: the latest valid test that measured oil, {day}, reads zero oil "
                "and the well gives water or liquid")
        else:
            return None
        last = _last(sound, lambda test: (measured_oil(test) or 0) > 0, day)
        oils = {oil for test in last if (oil := measured_oil(test)) is not None}
        since = "no test with oil before it" if not last else f"last test with oil {last[0].date} " + (
            "(its records disagree)" if len(oils) > 1 else f"({oils.pop():.4g} stb/d)")
        return Refusal(code, f"{reason}; {since}", day, last)
    return None
