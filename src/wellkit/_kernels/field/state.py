"""What a well is on the date asked, before any question: refused and why, or ready and at what speed.

A question asks ``WellState.refusal`` first; the order of the reasons is written there and nowhere
else. ``forecast`` reads monthly volumes, and ``job_outcomes`` asks of a past date: neither comes here.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from itertools import groupby

from ..chosen_test import ChosenTest, usable_speed
from ..pumped_test import PumpedWellTest, read_rates

_MEASURED = ("oil_rate_stb_day", "water_rate_stb_day", "diluent_rate_stb_day",
             "liquid_without_diluent_stb_day", "liquid_with_diluent_stb_day", "intake_pressure_psi")


@dataclass(frozen=True)
class Refusal:
    """Why a well gets no value. ``last`` is the last test that did produce, or that had oil."""

    code: str
    reason: str
    date: date | None = None
    last: PumpedWellTest | None = None


@dataclass(frozen=True)
class Speed:
    """The speed now, the date it was read and whether ``"readings"`` or the ``"last_test"`` gave it."""

    rpm: float | None
    date: date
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

    def refusal(self, *, needs_oil: bool) -> Refusal | None:
        """The first reason to give no value; a well with no oil still has liquid and pressure."""
        return (self.unreadable or self.stopped or (self.no_oil if needs_oil else None)
                or self.impossible)


def settle(data, *, readings: Mapping[str, tuple[date, float]] | None = None,
           tested: Mapping[str, ChosenTest] | None = None) -> dict[str, WellState]:
    """The state of every well of ``data``, a read test table.

    ``readings`` holds the date and value of the latest speed reading of a well, and ``tested`` the
    test its value would come from; without them no speed is settled.
    """
    readings, tested, settled = readings or {}, tested or {}, {}
    for well in data.names:
        tests, reading = data.sound.get(well, ()), readings.get(well)
        valid = [test for test in reversed(data.wells.get(well, ())) if test.valid]
        stopped = _stopped(valid, tests)
        no_oil = None if stopped else _no_oil(valid, tests)
        if stopped and reading and reading[0] > stopped.date and reading[1] > 0:
            stopped = replace(stopped, reason=(
                f"{stopped.reason}; a later reading ({reading[0]}) shows {reading[1]:g} rpm: "
                "the well may have restarted, test it"))
        speed = _speed(tests, reading, tested.get(well))
        if speed and speed.source == "readings" and speed.rpm == 0:
            stopped, speed = _stop(speed.date, f"the reading of {speed.date} gives speed 0",
                                   _last(tests, _produces)), None
        measured = next((test.date for test in valid if any(
            getattr(test, name) is not None for name in _MEASURED)), None)
        settled[well] = WellState(
            tests=tests, stopped=stopped, no_oil=no_oil, speed=speed,
            unreadable=Refusal(*data.broken[well]) if well in data.broken else None,
            impossible=Refusal(*data.impossible[well, measured])
            if (well, measured) in data.impossible else None)
    return settled


def _speed(tests, reading, chosen: ChosenTest | None) -> Speed | None:
    """A reading says nothing about the speed now when the test used, or a later one, is newer."""
    if reading and not (chosen and reading[0] < chosen.date):
        newer = _last(tests, lambda test: (test.speed_rpm or 0) > 0)
        if newer and newer.date > reading[0]:
            return Speed(newer.speed_rpm, newer.date, "last_test")
        return Speed(reading[1], reading[0], "readings")
    if chosen and not chosen.differs:
        return Speed(usable_speed(chosen.test), chosen.date, "last_test")
    return None


def _last(tests, shows, before: date | None = None) -> PumpedWellTest | None:
    """The newest test for which ``shows(test)`` is true, neither rejected nor impossible."""
    return next((test for test in reversed(tests) if test.valid
                 and (before is None or test.date < before) and shows(test)), None)


def _stop(day: date, what: str, last: PumpedWellTest | None) -> Refusal:
    since = f"last producing test {last.date}" if last else "no producing test before it"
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


def _stopped(valid, tests) -> Refusal | None:
    """The stop when the latest of the ``valid`` tests, newest first, that says anything reads zero.

    An impossible test that shows production counts here as a sign that the well is not stopped.
    """
    for day, group in groupby(valid, key=lambda test: test.date):
        states = {_reads(test): test for test in group}
        if "" in states:
            return None
        if zero := states.keys() - {None}:
            return _stop(day, f"the latest valid test, {day}, {_zero(min(zero), states[min(zero)])}",
                         _last(tests, _produces, day))
    return None


def _oil(test) -> float | None:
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


def _no_oil(valid, tests) -> Refusal | None:
    """Of a well not stopped: the latest valid test that measured oil read none while the well gave
    water or liquid, or gives oil below zero."""
    gave_since = False
    for day, group in groupby(valid, key=lambda test: test.date):
        group = tuple(group)
        measured = [oil for test in group if (oil := _oil(test)) is not None]
        if not measured:
            gave_since = gave_since or any(_wet(test) for test in group)
            continue
        if max(measured) > 0:
            return None
        if min(measured) < 0:
            code, reason = "oil_below_zero", (
                f"contradiction in the test of {day}: its water and diluent are more than "
                "its liquid, so oil is below zero; correct it or set valid=False")
        elif gave_since or any(_wet(test) for test in group if _oil(test) is not None):
            code, reason = "no_oil", (
                f"no oil: the latest valid test that measured oil, {day}, reads zero oil "
                "and the well gives water or liquid")
        else:
            return None
        last = _last(tests, lambda test: (_oil(test) or 0) > 0, day)
        since = (f"last test with oil {last.date} ({_oil(last):.4g} stb/d)" if last
                 else "no test with oil before it")
        return Refusal(code, f"{reason}; {since}", day, last)
    return None
