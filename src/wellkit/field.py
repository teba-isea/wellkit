"""Six questions about a field: tables in, one row per well out.

Each function takes Polars or pandas tables with the standard columns (see ``wellkit.tables``) and
returns a ``FieldAnswer``; ``print`` it. The numbers are those of the one-well functions of
``last_test``, ``changes``, ``production``, ``forecast_range``, ``diluent_plan``, ``outcome`` and
``quality``: nothing is fitted or computed here, except the uptime of ``rate_changes`` from
``producing_days``. Needs the optional extra ``tables``. Experimental: not validated on real files.

A problem of the call (a missing column, a bad option) raises ``WellkitError``; a problem of a well
is a row whose ``status`` is the code of the refusal and whose ``reason`` says it. Tests, readings
and months dated after ``as_of`` are not read.
"""
from calendar import monthrange
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from datetime import date, timedelta
from functools import wraps
from itertools import groupby
from math import log
from typing import get_args

from . import changes as _changes
from . import diluent_plan as _diluent
from . import forecast_range as _ranges
from . import last_test as _last
from . import outcome as _outcome
from . import production as _production
from . import pumped_test as _pumped
from . import quality as _quality
from ._errors import WellkitError
from ._frames import frame, optional, typed
from ._kernels.decline.arps_monthly import MonthlyVolume
from ._kernels.field.show import render
from ._kernels.pumped_test import read_rates
from .diluent import VolumeMethod
from ._boundary import plain_number
from ._boundary import public as _public
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._validation import _date, _number, _rejection

__stability__ = "stable"

__all__ = ["FieldAnswer", "rates_now", "rate_changes", "forecast", "diluent_need", "suspect_tests", "job_outcomes"]

_TEST_FIELDS = tuple(item.name for item in fields(_pumped.PumpedWellTest))
_CAUSES = ("pump_displacement", "speed", "efficiency", "rate_per_revolution", "water", "diluent",
           "downtime")


@dataclass(frozen=True)
class FieldAnswer:
    """``rows``: a Polars table, one row per well (per test or horizon where the question says so).
    ``total``: one line per horizon or field, or None. ``used``: every option, default and learned
    value. ``print(answer)`` shows whole columns, at most 20 rows, and the count of each status."""

    rows: object
    total: object
    used: dict
    title: str = field(default="", compare=False)
    about: tuple = field(default=(), compare=False)

    def __str__(self) -> str:
        return render(self.title, self.about, self.rows, self.total, self.used)

    __repr__ = __str__


# ------------------------------------------------------------------ tables in


@dataclass
class _Tests:
    """The test table as records per well, with what could not be read."""

    wells: dict          # well -> records in date order, up to as_of
    names: list          # every well of the table
    broken: dict         # well -> (code, reason) of a row that is not a record
    computed: dict       # (well, date) -> names the table says were computed
    later: int           # tests after as_of, not read
    bad_rows: list       # (well, date, code, reason)
    unmatched: dict = field(default_factory=dict)   # table -> names that match no well of tests
    sound: dict = field(default_factory=dict)       # wells, impossible tests marked not valid
    impossible: dict = field(default_factory=dict)  # (well, date) -> (code, reason)
    blocked: dict = field(default_factory=dict)     # well -> the same, of its latest measurement
    doubts: dict = field(default_factory=dict)      # (well, date) -> codes


def _names(rows, table: str) -> None:
    for name in ("well", "date" if table == "tests" else None):
        if name and rows[name].null_count():
            index = rows[name].is_null().arg_true()[0]
            raise _rejection("missing_value", f"{table}.{name}",
                             f"{table} row {index + 1} has no {name}")


def _split(text) -> list[str]:
    return [part for part in str(text or "").split("; ") if part]


_MEASURED = ("oil_rate_stb_day", "water_rate_stb_day", "diluent_rate_stb_day",
             "liquid_without_diluent_stb_day", "liquid_with_diluent_stb_day")


def _above_one(test) -> bool:
    """A reported efficiency above 1, or more pumped than 1.05 x pump constant x speed."""
    if test.volumetric_efficiency is not None:
        return test.volumetric_efficiency > 1
    if not (test.speed_rpm and test.displacement_bbl_day_per_rpm):
        return False
    rates = read_rates(test, True)
    pumped = rates.liquid_without_diluent_stb_day
    if pumped is not None and test.diluent_injection == "below_pump":
        pumped += rates.diluent_rate_stb_day or 0
    return pumped is not None and pumped > 1.05 * test.speed_rpm * test.displacement_bbl_day_per_rpm


def _judge(test, tolerance: float) -> tuple:
    """(code, reason, doubts) of one test, the same for every question. A code says the record
    cannot be true, so no value comes from it; a doubt goes with the values it gives."""
    negative = [name for name in _MEASURED if (getattr(test, name) or 0) < 0]
    code = reason = None
    if negative:
        code, reason = "negative_value", f"{', '.join(negative)} below zero"
    elif (test.water_cut or 0) > 1:
        code, reason = "water_cut_above_one", "water cut above 1: give it as a fraction, not a percent"
    else:
        failed = [c for c in test.balance_failures(tolerance) if c != "gas_ratio_mismatch"]
        if failed:
            code, reason = "unbalanced_test", f"it fails {', '.join(failed)} by more than {tolerance:g}"
    if code:
        reason = f"the test of {test.date} is impossible: {reason}; correct it or set valid=False"
    doubts = ["efficiency_above_one"] if _above_one(test) else []
    if "gas_ratio_mismatch" in test.balance_failures(tolerance):
        doubts.append("gas_ratio_mismatch")
    pressures = [(test.intake_pressure_psi, test.pump_discharge_pressure_psi),
                 (test.intake_pressure_psi, test.reservoir_pressure_psi)]
    if any(a is not None and b is not None and a > b for a, b in pressures):
        doubts.append("pressure_order")
    return code, reason, tuple(doubts)


def _doubted(made: dict, data, well: str, *days) -> None:
    """Name on the row what is doubtful in the tests its values come from."""
    for day in days:
        codes = data.doubts.get((well, day))
        if codes:
            made["notes"] = _joined([*_split(made.get("notes")), *codes])
            made["reason"] = "; ".join(filter(None, (
                made.get("reason"), f"the test of {day} is doubtful: {', '.join(codes)}")))


def _marks(data, well: str, test, compute_missing_rates: bool, name: str) -> str | None:
    """What was computed behind ``name`` of one test."""
    filled = read_rates(test, compute_missing_rates).filled
    return _joined([*data.computed.get((well, test.date), ()), *(n for n in (name,) if n in filled)])


def _read_tests(tests, as_of: date | None, pumps=None, tolerance: float = 0.05) -> _Tests:
    rows = typed(tests, "tests")
    _names(rows, "tests")
    installed, bad_pumps = _read_pumps(pumps)
    result = _Tests({}, sorted(set(rows["well"].to_list())), {}, {}, 0, [])
    _unmatched(result, "pumps", [*installed, *bad_pumps])
    for well, (code, reason) in bad_pumps.items():
        if well in result.names:
            result.broken[well] = (code, reason)
            result.bad_rows.append((well, None, code, reason))
    found: dict = {}
    for index, row in enumerate(rows.iter_rows(named=True)):
        well, day = row["well"], row["date"]
        if as_of is not None and day > as_of:
            result.later += 1
            continue
        result.computed.setdefault((well, day), []).extend(_split(row.get("computed")))
        try:
            record = _pumped.PumpedWellTest(**{name: row[name] for name in _TEST_FIELDS
                                               if row.get(name) is not None})
            found.setdefault(well, []).append(record)
        except WellkitError as error:
            result.broken.setdefault(
                well, (error.code, f"table row {index + 1}, test of {day}: {error} "
                       "Correct or drop the row."))
            result.bad_rows.append((well, day, error.code, str(error)))
    for well, records in found.items():
        records.sort(key=lambda test: test.date)
        if installed:
            try:
                records = list(_pumped.with_pump_displacement(records, installed.get(well, ())))
            except WellkitError as error:
                result.broken.setdefault(well, (error.code, str(error)))
        result.wells[well] = tuple(records)
        sound = []
        for test in records:
            code, reason, doubts = _judge(test, tolerance)
            if test.valid and code:
                result.impossible[well, test.date] = code, reason
                test = replace(test, valid=False)
            elif test.valid and doubts:
                result.doubts.setdefault((well, test.date), []).extend(doubts)
            sound.append(test)
        result.sound[well] = tuple(sound)
        measured = [t.date for t in records if t.valid and any(
            getattr(t, name) is not None for name in (*_MEASURED, "intake_pressure_psi"))]
        if measured and (well, max(measured)) in result.impossible:
            result.blocked[well] = result.impossible[well, max(measured)]
    return result


def _unmatched(data: _Tests, table: str, names) -> None:
    missing = sorted(set(names) - set(data.names))
    if missing:
        data.unmatched[table] = tuple(missing)


def _read_pumps(pumps) -> tuple[dict, dict]:
    """(well -> installations, well -> (code, reason) of its first bad row)."""
    if pumps is None:
        return {}, {}
    rows = typed(pumps, "pumps")
    _names(rows, "pumps")
    found: dict = {}
    bad: dict = {}
    for index, row in enumerate(rows.iter_rows(named=True)):
        try:
            found.setdefault(row["well"], []).append(_pumped.PumpInstallation(
                well=row["well"], installed_on=row["installed_on"],
                displacement_bbl_day_per_rpm=row.get("displacement_bbl_day_per_rpm")))
        except WellkitError as error:
            bad.setdefault(row["well"], (error.code, f"pumps row {index + 1}: {error}"))
    return found, bad


def _read_monthly(monthly, cutoff: date | None = None) -> tuple[dict, dict, list, int]:
    """(well -> month -> row), (well -> names computed), every well, rows after ``cutoff``.

    A well whose rows are all after ``cutoff`` is there with no months."""
    rows = typed(monthly, "monthly")
    _names(rows, "monthly")
    if rows["month"].null_count():
        raise _rejection("missing_value", "monthly.month", "a monthly row has no month")
    found: dict = {}
    computed: dict = {}
    later = 0
    for row in rows.iter_rows(named=True):
        months = found.setdefault(row["well"], {})
        if cutoff is not None and row["month"] > cutoff:
            later += 1
            continue
        if row["month"] in months:
            months[row["month"]] = None   # two rows of one month: refused when the well is read
        else:
            months[row["month"]] = row
        computed.setdefault(row["well"], []).extend(_split(row.get("computed")))
    return found, computed, sorted(found), later


def _wells_table(wells) -> dict:
    if wells is None:
        return {}
    rows = typed(wells, "wells")
    _names(rows, "wells")
    found = {}
    for row in rows.iter_rows(named=True):
        if row["well"] in found:
            raise _rejection("invalid_wells", "wells", f"wells has two rows of {row['well']}")
        found[row["well"]] = row
    return found


def _per_well(name: str, well: str, wells: dict, everywhere):
    value = wells.get(well, {}).get(name)
    return everywhere if value is None else value


def _numbers(function):
    """Take NumPy numbers as options; tables are passed as they are."""
    @wraps(function)
    def call(*args, **options):
        return function(*args, **{name: plain_number(value) for name, value in options.items()})
    return call


# ------------------------------------------------------------------ answers out


def _table(schema: dict, records: list):
    pl = optional("polars")
    kinds = {str: pl.String, float: pl.Float64, date: pl.Date, int: pl.Int64}
    return pl.DataFrame({name: [record.get(name) for record in records] for name in schema},
                        schema={name: kinds[kind] for name, kind in schema.items()})


def _schema(**columns) -> dict:
    return {"well": str, "status": str, "reason": str, **columns, "computed": str, "notes": str}


_OLDEST = 90      # days a test stays usable when no past comparisons say how long


def _short(row: dict, status: str, why: str) -> dict:
    """``row`` as a value given with less than usual: never ``ok``, and why in words."""
    row.update(status=status, range_reason=why,
               reason="; ".join(filter(None, (row.get("reason"), why))))
    return row


def _joined(names) -> str | None:
    return "; ".join(dict.fromkeys(name for name in names if name)) or None


def _failed(well: str, code: str, reason: str, **values) -> dict:
    return {"well": well, "status": code, "reason": reason, **values}


def _with_unmatched(used: dict, data: _Tests) -> dict:
    if data.impossible:
        used["impossible_tests_left_out"] = tuple(f"{well} {day}" for well, day in data.impossible)
    if data.unmatched:
        used["names_matching_no_well"] = data.unmatched
    return used


def _level(level) -> float:
    return _number(level, "invalid_level", "level", "fraction", above=0, maximum=1 - 1e-6)


def _liquid_besides_diluent(rates) -> bool:
    """Total liquid above the diluent injected: the well itself gives something."""
    total = rates.liquid_with_diluent_stb_day
    return total is not None and total > (rates.diluent_rate_stb_day or 0)


def _state(test) -> str | None:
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


def _zero(state: str, test) -> str:
    rates = read_rates(test, True)
    if state == "speed" and any((v or 0) > 0 for v in (
            rates.oil_rate_stb_day, rates.water_rate_stb_day,
            rates.liquid_without_diluent_stb_day)):
        return "reads speed 0 with a rate above 0: one of the two is wrong"
    return f"reads zero {state}"


def _stopped(wells: Mapping) -> dict:
    """well -> (date, reason, last producing test) where the latest valid test reads zero."""
    found = {}
    for well, records in wells.items():
        stop = None
        valid = [test for test in records if test.valid]
        for day, group in groupby(reversed(valid), key=lambda test: test.date):
            states = {_state(test): test for test in group}
            if "" in states:
                if stop:
                    found[well] = (*stop, states[""])
                break
            zero = states.keys() - {None}
            if zero and not stop:
                stop = (day, _zero(min(zero), states[min(zero)]))
        else:
            if stop:
                found[well] = (*stop, None)
    return {well: (day, f"stopped: the latest valid test, {day}, {what}; " + (
        f"last producing test {last.date}" if last else "no producing test before it"), last)
            for well, (day, what, last) in found.items()}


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


def _no_oil(wells: Mapping, stopped: Mapping) -> dict:
    """well -> (date, reason, last test with oil, status) where the latest valid test that measured
    oil read none while the well gave water or liquid, or gives oil below zero. A stopped well is
    reported as stopped instead."""
    found = {}
    for well, records in wells.items():
        if well in stopped:
            continue
        bad = last = None
        gave_since = False
        valid = [test for test in records if test.valid]
        for day, group in groupby(reversed(valid), key=lambda test: test.date):
            group = tuple(group)
            measured = [(test, oil) for test in group if (oil := _oil(test)) is not None]
            if not measured:
                gave_since = gave_since or any(_wet(test) for test in group)
                continue
            producing = next((test for test, oil in measured if oil > 0), None)
            if producing is not None:
                last = producing
                break
            if bad is None:
                if any(oil < 0 for _, oil in measured):
                    bad = day, "oil_below_zero", (
                        f"contradiction in the test of {day}: its water and diluent are more than "
                        "its liquid, so oil is below zero; correct it or set valid=False")
                elif gave_since or any(_wet(test) for test, _ in measured):
                    bad = day, "no_oil", (
                        f"no oil: the latest valid test that measured oil, {day}, reads zero oil "
                        "and the well gives water or liquid")
                else:
                    break
        if bad:
            day, code, reason = bad
            since = (f"last test with oil {last.date} ({_oil(last):.4g} stb/d)" if last
                     else "no test with oil before it")
            found[well] = (day, f"{reason}; {since}", last, code)
    return found


def _newer(records, used: date) -> int:
    """How many later valid tests an answer that starts from the test of ``used`` passed over."""
    return len({test.date for test in records if test.valid and test.date > used})


def _earlier(rows, quantity: str, compute_missing_rates: bool):
    """(test, the earlier tests its comparison reads) for the tests of one well, in date order.

    ``last_test.compare_new_test`` takes from the earlier tests only the last date, the last date
    with a usable value and the last one with an accepted value, so only those are passed: the
    answer is the same and the work does not grow with the length of the history.
    """
    by_speed = _last._spec(quantity)[1]
    last = usable = accepted = ()
    for _, group in groupby(rows, key=lambda test: test.date):
        group = tuple(group)
        kept = {day[0].date: day for day in (accepted, usable, last) if day}
        earlier = tuple(test for day in sorted(kept) for test in kept[day])
        for test in group:
            yield test, earlier
        last = group
        try:
            row = _last._history(group, quantity, "tests", compute_missing_rates)[0]
        except WellkitError:      # every later comparison reads this date and fails the same way
            accepted = usable = group
            continue
        if _last._usable(row, by_speed):
            usable = group
            if row.valid:
                accepted = group


def _learn(wells: dict, quantity: str, compute_missing_rates: bool):
    limits = _last.suggest_age_limits(wells, quantity=quantity, most_classes=3,
                                      compute_missing_rates=compute_missing_rates)
    return _last.learn_misses(wells, quantity=quantity, age_limits_days=limits,
                              compute_missing_rates=compute_missing_rates)


# ------------------------------------------------------------------ 1. rates now


@_numbers
def rates_now(tests, *, as_of: date, quantity: str = "oil", readings=None, level: float = 0.8,
              compute_missing_rates: bool = False) -> FieldAnswer:
    """What each well makes on ``as_of``, with a range, from its last test.

    ``quantity`` is ``"oil"``, ``"liquid_without_diluent"``, ``"liquid_with_diluent"`` or
    ``"intake_pressure"``. The speed is the latest of ``readings`` up to ``as_of``, else that of
    the last test (``speed_from``). The range comes from how past tests of these wells missed the
    next one; its age classes are chosen by ``last_test.suggest_age_limits``, 3 at most.
    """
    as_of, level = _date(as_of, "as_of"), _level(level)
    name, _ = _last._spec(quantity)
    value_last = "last_test_psi" if quantity == "intake_pressure" else "last_test_stb_day"
    data = _read_tests(tests, as_of)
    speeds, read_on = {}, {}
    if readings is not None:
        zone = frame(readings, "readings").collect_schema().get("time")
        zone = getattr(zone, "time_zone", None) or "UTC"
        read = typed(readings, "readings")
        _names(read, "readings")
        _unmatched(data, "readings", read["well"].to_list())
        if "speed_rpm" in read.columns:
            read = read.drop_nulls("time").sort("time")
            days = read["time"].dt.convert_time_zone(zone).dt.date().to_list()
            for day, row in zip(days, read.iter_rows(named=True)):
                if day <= as_of and row["speed_rpm"] is not None:
                    speeds[row["well"]], read_on[row["well"]] = row["speed_rpm"], day
    stopped = _stopped(data.wells)
    dry = _no_oil(data.wells, stopped)
    read = {well: (read_on[well], speed) for well, speed in speeds.items()}
    for well, (day, _) in read.items():
        if well in stopped and day > stopped[well][0] and speeds[well] > 0:
            stop, reason, last = stopped[well]
            stopped[well] = (stop, f"{reason}; a later reading ({day}) shows {speeds[well]:g} rpm: "
                             "the well may have restarted, test it", last)
    tested = {}      # well -> (date, speed) of the test the number comes from
    by_speed = _last._spec(quantity)[1]
    for well, records in data.sound.items():
        try:
            usable = [row for row in _last._history(records, quantity, "tests",
                                                    compute_missing_rates)
                      if _last._usable(row, by_speed) and row.valid]
        except WellkitError:
            continue
        if usable:
            tested[well] = usable[-1].date, usable[-1].speed
    # A reading older than the test says nothing about the speed now.
    for well in [w for w in speeds if w in tested and read_on[w] < tested[w][0]]:
        del speeds[well]
    from_test = {}       # well -> date of a test newer than its reading, whose speed wins
    for well in list(speeds):
        newer = next((t for t in reversed(data.wells.get(well, ()))
                      if t.valid and (t.speed_rpm or 0) > 0 and t.date > read_on[well]), None)
        if newer:
            speeds[well], read_on[well], from_test[well] = newer.speed_rpm, newer.date, True
    for well, speed in list(speeds.items()):
        if speed == 0:
            last = next((t for t in reversed(data.wells.get(well, ()))
                         if t.valid and _state(t) == ""), None)
            stopped[well] = (read_on[well], f"stopped: the reading of {read_on[well]} gives speed 0; "
                             + (f"last producing test {last.date}" if last
                                else "no producing test before it"), last)
            del speeds[well]
    wells = {well: records for well, records in data.sound.items() if well not in data.broken}
    used = {"as_of": as_of, "quantity": quantity, "level": level,
            "compute_missing_rates": compute_missing_rates, "tests_after_as_of_ignored": data.later}
    refused, answers = None, {}
    if wells:
        try:
            misses = _learn(wells, quantity, compute_missing_rates)
            used.update(age_limits_days=misses.age_limits_days, past_misses=len(misses.misses))
            answers = {row.well: row for row in _last._rates_now(
                wells, misses=misses, as_of=as_of, speed_rpm=speeds,
                speed_otherwise="last_test", level=level,
                compute_missing_rates=compute_missing_rates)}
        except WellkitError as error:
            if error.code == "invalid_option":
                raise
            refused = (error.code, str(error))
    records = []
    for well in data.names:
        row, rate = answers.get(well), None
        if well in data.broken:
            made = _failed(well, *data.broken[well])
        elif well in stopped:
            made = _failed(well, "stopped_well", stopped[well][1])
        elif quantity == "oil" and well in dry:
            made = _failed(well, dry[well][3], dry[well][1])
        elif well in data.blocked:
            made = _failed(well, *data.blocked[well])
        elif row is None:
            made = _failed(well, *(refused or ("no_test", f"no test up to {as_of}")))
        else:
            made, rate = _failed(well, row.status, row.reason), row.rate_now
        records_here = () if well in data.blocked else data.sound.get(well, ())
        if made["status"] == "no_test" and any((t.water_cut or 0) > 1 for t in records_here):
            made["reason"] += " A water cut is above 1: give it as a fraction, not a percent."
        if made["status"] == "mixed_pressure_basis":
            bases = {}
            for name_, tests_ in wells.items():
                for t in tests_:
                    if t.pressure_basis:
                        bases.setdefault(t.pressure_basis, {})[name_] = t.date
            rare = min(bases, key=lambda basis: len(bases[basis]))
            made["reason"] += (f" {rare} in: " + ", ".join(
                f"{n} ({d})" for n, d in list(bases[rare].items())[:6]))
        if rate is None:
            if made["status"] in ("stopped_well", "no_oil", "oil_below_zero"):
                last = (stopped if well in stopped else dry)[well][2]
                records_here = (last,) if last else ()
            for test in reversed(records_here):
                value = (test.intake_pressure_psi if quantity == "intake_pressure"
                         else getattr(read_rates(test, compute_missing_rates), name))
                if test.valid and value is not None:
                    made.update({value_last: value, "test_date": test.date,
                                 "age_days": (as_of - test.date).days,
                                 "computed": _marks(data, well, test, compute_missing_rates, name)})
                    break
        else:
            made.update({
                name: rate.value, f"low_{name}": rate.low, f"high_{name}": rate.high,
                value_last: rate.test_value, "test_date": rate.test_date,
                "age_days": rate.age_days,
                "speed_rpm": speeds[well] if well in speeds else tested[well][1],
                "speed_from": "readings" if well in speeds and well not in from_test else "last_test",
                "speed_date": read_on[well] if well in speeds else tested[well][0],
                "computed": _joined([*data.computed.get((well, rate.test_date), ()),
                                     *rate.computed_rates]),
                "notes": _joined(rate.diagnostics)})
            if well in dry and quantity != "intake_pressure":
                made["notes"] = _joined([made["notes"], dry[well][3]])
                made["reason"] = "; ".join(filter(None, (made["reason"], dry[well][1])))
        if made["status"] == "too_few_misses" and well in tested:
            def measured(test):
                return (test.intake_pressure_psi if quantity == "intake_pressure"
                        else getattr(read_rates(test, compute_missing_rates), name))
            day, at = tested[well]
            same = [t for t in records_here if t.date == day and t.valid
                    and (not by_speed or (t.speed_rpm or 0) > 0) and measured(t) is not None]
            if (as_of - day).days > _OLDEST:
                made.update(status="stale_test", reason=(
                    f"the last test is {(as_of - day).days} days old, over {_OLDEST}"))
            elif len({(measured(t), t.speed_rpm) for t in same}) == 1:
                value, speed = measured(same[0]), speeds.get(well, at)
                newer = any(t.valid and t.date > day and measured(t) is not None
                            for t in records_here)
                made.update({
                    name: value * speed / at if by_speed else value, value_last: value,
                    "speed_rpm": speed, "test_date": day, "age_days": (as_of - day).days,
                    "speed_from": "readings" if well in speeds and well not in from_test
                    else "last_test",
                    "speed_date": read_on[well] if well in speeds else day,
                    "computed": _marks(data, well, same[0], compute_missing_rates, name),
                    "reason": None,
                    "notes": "later_test_skipped" if newer else None})
                _short(made, "value_without_range",
                       "no range: too few past comparisons of these wells to learn one")
        if (by_speed and made.get(name) is None and well not in stopped and well not in dry
                and well not in speeds and records_here
                and all(t.speed_rpm is None for t in records_here)):
            _as_measured(made, records_here, data, well, name, value_last, as_of,
                         compute_missing_rates)
        if made.get(name) is not None:
            _doubted(made, data, well, made["test_date"])
            if well in dry and quantity != "intake_pressure" and dry[well][3] not in _split(
                    made.get("notes")):
                made["notes"] = _joined([*_split(made.get("notes")), dry[well][3]])
                made["reason"] = "; ".join(filter(None, (made.get("reason"), dry[well][1])))
        records.append(made)
    if quantity == "intake_pressure":
        unit = "psi, gauge or absolute as in your tests"
        central = f"{name} is the pressure of the last test, not moved to another speed"
    else:
        unit, central = "stb/d", f"{name} is the last test brought to the current speed"
    return FieldAnswer(
        _table(_schema(**{name: float, f"low_{name}": float, f"high_{name}": float,
                          value_last: float, "test_date": date, "age_days": int,
                          "speed_rpm": float, "speed_from": str, "speed_date": date,
                          "range_reason": str}),
               records),
        None, _with_unmatched(used, data), f"rates_now: {quantity.replace('_', ' ')} on {as_of}, {unit}",
        (f"{central}; low_ to high_ is the "
         f"{level:.0%} range of what a test taken on {as_of} would read, not of a true rate.",))


# ------------------------------------------------------------------ 2. rate changes


def _uptime(months: dict, on: date, as_of: date) -> float | None:
    """``producing_days`` over the days of the month, of the complete month of ``on``, else the
    previous one; months that had not ended by ``as_of`` are not complete."""
    this = on.replace(day=1)
    for month in (this, (this - timedelta(days=1)).replace(day=1)):
        row = months.get(month)
        days = monthrange(month.year, month.month)[1]
        if (row is None or row.get("complete") is False or month.replace(day=days) > as_of):
            continue
        producing = row.get("producing_days")
        if producing is not None and 0 < producing <= days:
            return producing / days
    return None


@_numbers
def rate_changes(tests, *, as_of: date, pumps=None, monthly=None, min_days: int = 150,
                 max_days: int = 240, maximum_test_age_days: int = 90,
                 balance_tolerance: float = 0.05, relative_errors: Mapping | None = None,
                 compute_missing_rates: bool = False) -> FieldAnswer:
    """Who lost net oil since an earlier test, and which factor of the arithmetic took it.

    ``after`` is the latest valid test up to ``as_of``, ``before`` the latest one from
    ``min_days`` to ``max_days`` earlier, as ``changes.explain_change`` compares them. Without
    ``relative_errors`` they come from your tests up to 45 days apart at the same speed
    (``quality.repeatability``), with 1 % declared for speed, 3 % for the pump constant and 2 % for
    uptime. ``monthly.producing_days`` gives the uptime of tests that have none. Rows are ordered
    from the largest loss.
    """
    as_of = _date(as_of, "as_of")
    _pumped.PumpedWellTest().balance_failures(balance_tolerance)
    data = _read_tests(tests, as_of, pumps, balance_tolerance)
    wells = {well: records for well, records in data.sound.items() if well not in data.broken}
    ours, only_monthly = set(), ()
    if monthly is not None:
        months = _read_monthly(monthly)[0]
        # A name that differs from a well only in case, spaces or punctuation is a typing slip;
        # another one is a well that has monthly volumes and no tests.
        def plain(name):
            return "".join(filter(str.isalnum, name)).casefold()
        tested = {plain(name) for name in data.names}
        others = sorted(set(months) - set(data.names))
        _unmatched(data, "monthly", [n for n in others if plain(n) in tested])
        only_monthly = tuple(n for n in others if plain(n) not in tested)
        for well, records in wells.items():
            filled = []
            for test in records:
                if test.uptime_fraction is None:
                    share = _uptime(months.get(well, {}), test.date, as_of)
                    if share is not None:
                        ours.add((well, test.date))
                        test = replace(test, uptime_fraction=share)
                filled.append(test)
            wells[well] = tuple(filled)
    refused, answers, untested = None, {}, None
    errors = None if relative_errors is None else {"uptime_fraction": 0.02, **relative_errors}
    if errors is None and wells:
        try:
            found = _quality.repeatability(wells, max_days=45, max_speed_change_fraction=0.02,
                                           compute_missing_rates=compute_missing_rates)
            errors = _changes.relative_errors(found, speed=0.01, displacement=0.03)
            errors["uptime_fraction"] = 0.02
        except WellkitError as error:
            untested = ("not tested against past noise: "
                        f"{str(error).split(': ', 1)[-1]}; pass relative_errors to get the error")
            errors = dict.fromkeys((*_changes._INPUTS, "uptime_fraction"), 0.0)
    outside: dict = {}
    if errors is not None and wells:
        _changes._errors({k: v for k, v in errors.items()},
                         (*_changes._INPUTS, "uptime_fraction"))
        def explain(chosen, shortest, longest):
            return _changes._explain_latest(
                chosen, as_of=as_of, min_days=shortest, max_days=longest,
                maximum_test_age_days=maximum_test_age_days, balance_tolerance=balance_tolerance,
                relative_errors=errors, compute_missing_rates=compute_missing_rates)

        for row in explain(wells, min_days, max_days):
            answers[row.well] = row
        # No test inside the window: the nearest one outside it, and the row says so.
        for well, row in list(answers.items()):
            if row.status != "no_earlier_test":
                continue
            for shortest, longest in ((max_days + 1, 100_000), (min(30, min_days), min_days - 1)):
                if longest < shortest:
                    continue
                found = explain({well: wells[well]}, shortest, longest)[0]
                if found.status != "no_earlier_test":
                    answers[well], outside[well] = found, True
                    break
    records = []
    stopped = _stopped(data.wells)
    dry = _no_oil(data.wells, stopped)
    for well in data.names:
        row = answers.get(well)
        if well in data.broken:
            made = _failed(well, *data.broken[well])
        elif well in stopped:
            made = _failed(well, "stopped_well", stopped[well][1])
        elif well in dry:
            made = _failed(well, dry[well][3], dry[well][1])
        elif well in data.blocked:
            made = _failed(well, *data.blocked[well])
        elif row is None:
            made = _failed(well, *(refused or ("no_recent_test", f"no test up to {as_of}")))
        else:
            made = _failed(well, row.status, row.reason, before_date=row.before_date,
                           after_date=row.after_date)
            change = row.change
            if change is not None:
                effects = {effect.cause: effect.change_stb_day for effect in change.effects}
                pick = min if change.change_stb_day < 0 else max
                used_dates = (change.before_date, change.after_date)
                made.update({
                    "before_stb_day": change.before_net_stb_day,
                    "after_stb_day": change.after_net_stb_day,
                    "change_stb_day": change.change_stb_day,
                    "error_stb_day": change.error_stb_day,
                    "main_cause": pick(effects, key=effects.get) if effects else None,
                    **{f"{cause}_stb_day": value for cause, value in effects.items()},
                    "rate_basis": change.rate_basis,
                    "computed": _joined([
                        *(n for day in used_dates for n in data.computed.get((well, day), ())),
                        *row.computed_rates,
                        "uptime_fraction" if change.rate_basis == "calendar_day"
                        and any((well, day) in ours for day in used_dates) else None]),
                    "notes": _joined([*change.diagnostics, *row.diagnostics])})
                unusable = any("efficiency_above_one" in data.doubts.get((well, day), ())
                               for day in used_dates) or "efficiency_above_one" in change.diagnostics
                still = abs(change.change_stb_day) <= 1e-9 * max(1.0, change.before_net_stb_day)
                if still or unusable or not any(effects.values()):
                    made["main_cause"] = None
                if not effects and "diluent_injection_not_recorded" in change.diagnostics:
                    made["reason"] = "; ".join(filter(None, (made["reason"], (
                        "no split by cause: the tests do not say whether the diluent goes in below "
                        "or above the pump, and the parts differ; record diluent_injection"))))
                if unusable:
                    made["reason"] = "; ".join(filter(None, (made["reason"], (
                        "a pump efficiency above 1 is impossible, so the split by cause is not "
                        "usable and no main cause is named"))))
                if newer := _newer(data.sound[well], change.after_date):
                    made["notes"] = _joined([made["notes"], "newer_test_left_out"])
                    made["reason"] = "; ".join(filter(None, (made["reason"], (
                        f"{newer} newer valid test(s) have no oil rate and were not used"))))
                if untested:
                    made["error_stb_day"] = None
                    made["notes"] = _joined(n for n in made["notes"].split("; ")
                                            if n != "within_reading_error") if made["notes"] else None
                    _short(made, "value_without_range", untested)
            elif row.status in ("missing_value", "invalid_rate", "rate_computable_not_reported",
                                "unknown_water_cut_basis") and row.before_date:
                # The causes need more than the two tests say; the change of oil does not.
                oil = [next((o for t in wells[well] if t.date == day and t.valid
                             and (o := read_rates(t, compute_missing_rates).oil_rate_stb_day)),
                            None) for day in (row.before_date, row.after_date)]
                if None not in oil:
                    made.update(before_stb_day=oil[0], after_stb_day=oil[1],
                                change_stb_day=oil[1] - oil[0], reason=None)
                    _short(made, "value_without_range", "the change of oil only, with no causes and "
                           f"not tested against past noise: {row.reason.split(': ', 1)[-1]}")
                    made["computed"] = _joined(
                        mark for day in (row.before_date, row.after_date) for t in wells[well]
                        if t.date == day and t.valid for mark in _split(_marks(
                            data, well, t, compute_missing_rates, "oil_rate_stb_day")))
            if well in outside and made.get("change_stb_day") is not None:
                days = (row.after_date - row.before_date).days
                _short(made, "other_interval", f"compared with the test {days} days earlier: none "
                       f"is {min_days} to {max_days} days before the latest one")
            if made.get("change_stb_day") is not None:
                _doubted(made, data, well, row.before_date, row.after_date)
                left = [day for name, day in data.impossible
                        if name == well and (row.after_date - day).days <= max_days]
                if left:
                    made["notes"] = _joined([*_split(made.get("notes")), "impossible_test_left_out"])
                    made["reason"] = "; ".join(filter(None, (made.get("reason"), (
                        "left out as impossible: the test of " + ", ".join(map(str, left))))))
        records.append(made)
    records.sort(key=lambda r: (r.get("change_stb_day") is None, r.get("rate_basis") or "",
                                r.get("change_stb_day") or 0, r["well"]))
    mixed = len({r.get("rate_basis") for r in records} - {None}) > 1
    used = {"as_of": as_of, "min_days": min_days, "max_days": max_days,
            "maximum_test_age_days": maximum_test_age_days,
            "balance_tolerance": balance_tolerance, "relative_errors": errors,
            "relative_errors_from": "given" if relative_errors is not None else
            "your close tests (rates, water), 1 % speed, 3 % pump constant, 2 % uptime",
            "compute_missing_rates": compute_missing_rates, "tests_after_as_of_ignored": data.later,
            "wells_only_in_monthly": only_monthly or None}
    return FieldAnswer(
        _table(_schema(before_date=date, after_date=date, before_stb_day=float,
                       after_stb_day=float, change_stb_day=float, error_stb_day=float,
                       main_cause=str, **{f"{cause}_stb_day": float for cause in _CAUSES},
                       rate_basis=str, range_reason=str), records),
        None, _with_unmatched(used, data),
        f"rate_changes: net oil up to {as_of}, stb/d, largest loss first"
        + (" within each rate_basis (the two bases do not compare)" if mixed else ""),
        ("change = after - before; error is one standard deviation; the cause columns add to the "
         "change. This is arithmetic, not proof of why. calendar_day counts downtime; "
         "producing_day does not.",))


# ------------------------------------------------------------------ 3. forecast


def _history(months: dict, cutoff: date) -> tuple:
    for month, row in months.items():
        if row is None:
            raise _rejection("duplicate_month", "monthly", f"two rows are dated {month}")
    return tuple(MonthlyVolume(month, row["oil_stb"])
                 for month, row in sorted(months.items())
                 if month <= cutoff and row.get("oil_stb") is not None
                 and row.get("complete") is not False)


_NO_RANGE = ("no range: too few past forecasts of these wells; a range needs about two years of "
             "monthly volumes across the field")


def _point(made: dict, history, cutoff: date, horizon: int, after_gap: bool) -> None:
    """The forecast alone, where only the learning of a range or a gap in the past stood."""
    if not history:
        return
    try:
        found = _production.forecast_monthly_with_activity(history, as_of=cutoff, months=horizon)
    except WellkitError:
        return
    if "last_report_zero" in found.diagnostics:
        return
    made["oil_stb"] = _ranges._monthly_total(found.forecast, cutoff, horizon, "months")
    made["reason"] = None
    _short(made, "value_without_range", _NO_RANGE if not after_gap else
           f"from the months since {history[0].month} only: an earlier month is missing")


def _as_measured(made: dict, records, data, well: str, name: str, value_last: str, as_of: date,
                 compute_missing_rates: bool) -> None:
    """The last test as it stands, for a well with no pump speed to bring it to."""
    found = [(t.date, value) for t in records if t.valid
             and (value := getattr(read_rates(t, compute_missing_rates), name)) is not None]
    if not found:
        return
    day = max(found)[0]
    values = {value for when, value in found if when == day}
    if len(values) != 1:
        return
    if (as_of - day).days > _OLDEST:
        made.update(status="stale_test", reason=f"the last test is {(as_of - day).days} days old, over {_OLDEST}")
        return
    value = values.pop()
    test = next(t for t in records if t.valid and t.date == day
                and getattr(read_rates(t, compute_missing_rates), name) is not None)
    made.update({name: value, value_last: value, "test_date": day, "age_days": (as_of - day).days,
                 "computed": _marks(data, well, test, compute_missing_rates, name),
                 "reason": None, "notes": None})
    _short(made, "value_without_range", "no pump speed is recorded for this well: the last test as "
           "measured, not brought to a speed, with no range")


def _outside(centre: float, low: float, high: float) -> tuple[str, float] | None:
    if low <= centre <= high:
        return None
    came, lies = ("more", "above") if centre < low else ("less", "below")
    return (f"past forecasts missed to one side: wells produced {came} than forecast, so the whole "
            f"range lies {lies} the number. Do not use the number alone; outside_percent says how "
            "far it is outside", 100 * max(low - centre, centre - high) / centre)


@_numbers
def forecast(monthly, *, as_of: date, months=(6, 12)) -> FieldAnswer:
    """Oil of each well and of the field in the months ahead, with an 80 % range.

    The months are counted after the last month end on or before ``as_of`` (``used["cutoff"]``); a
    month not complete or without ``oil_stb`` is not reported. Each forecast is
    ``production.forecast_monthly_with_activity``, each range ``forecast_range.
    monthly_forecast_ranges`` taught by repeating past forecasts of your wells month by month. A
    well that produced no oil in the last month has no forecast or range and is not in the total.
    """
    as_of = _date(as_of, "as_of")
    horizons = tuple(months) if isinstance(months, (tuple, list)) else (months,)
    if not horizons or len(set(horizons)) != len(horizons) or any(
            type(n) is not int or n < 1 for n in horizons):
        raise _rejection("invalid_horizon", "months",
                         "months must hold different whole numbers of months, each at least 1")
    cutoff = (as_of if (as_of + timedelta(1)).day == 1
              else as_of.replace(day=1) - timedelta(1))
    table, computed, names, later = _read_monthly(monthly, cutoff)
    histories, failed = {}, {}
    for well in names:
        if not table[well]:
            failed[well] = ("insufficient_data", f"no month up to {cutoff}")
            continue
        try:
            histories[well] = _history(table[well], cutoff)
        except WellkitError as error:
            failed[well] = (error.code, str(error))
    tails = {}     # wells with a gap: what follows it, when that is six months or more
    for well, history in histories.items():
        start = len(history) - 1
        while start > 0 and (history[start - 1].month + timedelta(31)).replace(day=1) == history[start].month:
            start -= 1
        if start > 0 and len(history) - start >= 6 and history[-1].month == cutoff.replace(day=1):
            tails[well] = history[start:]
    repeated, unfit = {}, {}
    for well, history in histories.items():
        try:
            repeated[well] = _production.back_forecast_horizons(
                {well: history}, as_of=cutoff, horizons=horizons, step_months=1)
        except WellkitError as error:
            unfit[well] = (error.code, str(error))
    records, totals = [], []
    used = {"as_of": as_of, "cutoff": cutoff, "months": horizons, "range": "80 %",
            "months_after_cutoff_ignored": later,
            "past_forecasts": "every month"}
    for position, horizon in enumerate(horizons):
        past, today, problem, stopped = [], {}, {**failed, **unfit}, {}
        for well, history in histories.items():
            if well in unfit:
                continue
            try:
                made = _production.forecast_monthly_with_activity(history, as_of=cutoff,
                                                                  months=horizon)
                past.extend(repeated[well][position].records)
                if "last_report_zero" in made.diagnostics:
                    stopped[well] = made
                else:
                    today[well] = made
            except WellkitError as error:
                problem[well] = (error.code, str(error))
        ranges, no_range = None, None
        if today:
            try:
                ranges = _ranges.monthly_forecast_ranges(tuple(past), today)
            except WellkitError as error:
                no_range = (error.code, f"no range for the {horizon}-month horizon: {error}")
        bounds = {} if ranges is None else {item.well: item for item in ranges.wells}
        for well in names:
            made = {"well": well, "months": horizon, "status": "ok",
                    "computed": _joined(computed.get(well, ()))}
            notes = []
            if well in problem:
                made.update(status=problem[well][0], reason=problem[well][1])
            elif well in stopped:
                last_month = table[well].get(cutoff.replace(day=1)) or {}
                water = (last_month.get("water_stb") or 0) > 0
                made.update(status="no_oil" if water else "stopped_well", reason=(
                    f"{'no oil' if water else 'stopped: no oil'} in the month ending {cutoff}"
                    f"{' while it produced water' if water else ''}; it has no forecast and is "
                    "not in the total"))
            elif well in bounds:
                item = bounds[well]
                made.update(oil_stb=item.centre_bbl, low_stb=item.lower_bbl,
                            high_stb=item.upper_bbl)
                if said := _outside(item.centre_bbl, item.lower_bbl, item.upper_bbl):
                    made.update(status="centre_outside_range", reason=said[0],
                                outside_percent=said[1])
                notes += today[well].diagnostics
            else:
                made["oil_stb"] = _ranges._monthly_total(today[well].forecast, cutoff, horizon,
                                                         "months")
                _short(made, "value_without_range", _NO_RANGE)
            if made["status"] in ("insufficient_data", "missing_month") and well not in stopped:
                _point(made, tails.get(well, histories.get(well)), cutoff, horizon,
                       well in tails)
            made["notes"] = _joined(notes)
            records.append(made)
        total = {"months": horizon, "wells": len(bounds), "wells_left_out": len(names) - len(bounds)}
        if ranges is None:
            given = [r["oil_stb"] for r in records
                     if r["months"] == horizon and r.get("oil_stb") is not None]
            if given:
                total.update(oil_stb=sum(given), wells=len(given),
                             wells_left_out=len(names) - len(given),
                             status="value_without_range", reason=_NO_RANGE)
        if ranges is not None:
            notes = list(ranges.diagnostics)
            said = _outside(ranges.total_centre_bbl, ranges.total_lower_bbl, ranges.total_upper_bbl)
            total.update(status="centre_outside_range" if said else "ok")
            if said:
                total.update(reason=said[0], outside_percent=said[1])
            if ranges.past_coverage is None:
                notes.append("coverage_not_checked")
            total.update(oil_stb=ranges.total_centre_bbl, low_stb=ranges.total_lower_bbl,
                         high_stb=ranges.total_upper_bbl, past_coverage=ranges.past_coverage,
                         notes=_joined(notes))
            used[f"centre_{horizon}_months"] = ranges.centre
        totals.append(total)
    records.sort(key=lambda r: (r["months"], r["well"]))
    schema = {"well": str, "status": str, "reason": str, "months": int, "oil_stb": float,
              "low_stb": float, "high_stb": float, "outside_percent": float, "computed": str,
              "notes": str, "range_reason": str}
    return FieldAnswer(
        _table(schema, records),
        _table({"months": int, "oil_stb": float, "low_stb": float, "high_stb": float,
                "wells": int, "wells_left_out": int, "past_coverage": float, "status": str,
                "reason": str, "outside_percent": float, "notes": str}, totals),
        used, f"forecast: oil in the months after {cutoff}, surface bbl",
        ("low_stb to high_stb is the 80 % range; the total's range is not the sum of the wells'. "
         "past_coverage is the share of past forecasts that fell inside (0.8 is as intended).",))


# ------------------------------------------------------------------ 4. diluent


@_numbers
def diluent_need(tests, *, as_of: date, target_api: float, crude_api: float | None = None,
                 diluent_api: float | None = None, wells=None, volume_method: str = "ideal",
                 maximum_test_age_days: int = 90,
                 compute_missing_rates: bool = False) -> FieldAnswer:
    """Diluent each well needs to reach ``target_api``, against what it gets.

    Crude and injected diluent are those of the latest valid test with an oil rate, as
    ``diluent_plan.diluent_balance`` takes them. Gravities of ``wells`` win over the single
    numbers. ``volume_method`` is that of ``wellkit.diluent``: ``"ideal"`` ignores shrinkage.
    Rows are ordered from the largest shortfall.
    """
    as_of = _date(as_of, "as_of")
    target = _diluent._gravity(target_api, "target_api")
    if volume_method not in get_args(VolumeMethod):
        raise _rejection("invalid_option", "volume_method",
                         f"volume_method must be one of {', '.join(get_args(VolumeMethod))}")
    given = _wells_table(wells)
    data = _read_tests(tests, as_of)
    _unmatched(data, "wells", given)
    stopped = _stopped(data.wells)
    dry = _no_oil(data.wells, stopped)
    records, balanced = [], []
    for well in data.names:
        crude = _per_well("crude_api", well, given, crude_api)
        light = _per_well("diluent_api", well, given, diluent_api)
        if well in data.broken:
            records.append(_failed(well, *data.broken[well]))
            continue
        if well not in data.wells:
            records.append(_failed(well, "no_recent_test", f"no test up to {as_of}"))
            continue
        if well in stopped:
            records.append(_failed(well, "stopped_well", stopped[well][1],
                                   test_date=stopped[well][2] and stopped[well][2].date))
            continue
        if well in dry:
            last = dry[well][2]
            records.append(_failed(well, dry[well][3], dry[well][1],
                                   test_date=last and last.date))
            continue
        if well in data.blocked:
            records.append(_failed(well, *data.blocked[well]))
            continue
        if crude is None or light is None:
            missing = "crude_api" if crude is None else "diluent_api"
            records.append(_failed(well, "missing_gravity",
                                   f"{missing} is in neither the wells table nor the call"))
            continue
        try:
            row = _diluent._well_diluents(
                {well: data.sound[well]}, crude_api=crude, diluent_api=light, as_of=as_of,
                maximum_test_age_days=maximum_test_age_days,
                compute_missing_rates=compute_missing_rates)[0]
        except WellkitError as error:
            records.append(_failed(well, error.code, str(error)))
            continue
        made = _failed(well, row.status, row.reason, test_date=row.test_date)
        if row.well_diluent is not None and row.well_diluent.diluent_stb_d is None:
            # What is needed does not depend on what is injected.
            need = _diluent.diluent_balance(
                (replace(row.well_diluent, diluent_stb_d=0.0),), target_api=target,
                volume_method=volume_method).wells[0]
            made.update(crude_stb_day=row.well_diluent.crude_stb_d,
                        needed_stb_day=need.needed_diluent_stb_d, computed=_joined(
                            [*data.computed.get((well, row.test_date), ()), *row.computed_rates]))
            made.update(status="need_only", reason="the test does not say the diluent injected: "
                        "the need is given and not compared; left out of the total")
        elif row.well_diluent is not None:
            try:
                balance = _diluent.diluent_balance((row.well_diluent,), target_api=target,
                                                   volume_method=volume_method)
            except WellkitError as error:
                made.update(status=error.code, reason=str(error))
            else:
                item = balance.wells[0]
                balanced.append(row.well_diluent)
                made.update({
                    "crude_stb_day": row.well_diluent.crude_stb_d,
                    "needed_stb_day": item.needed_diluent_stb_d,
                    "injected_stb_day": item.injected_diluent_stb_d,
                    "difference_stb_day": item.difference_stb_d,
                    "blend_api": item.injected_blend_api,
                    "computed": _joined([*data.computed.get((well, row.test_date), ()),
                                         *row.computed_rates]),
                    "notes": _joined(item.diagnostics)})
                if newer := _newer(data.sound[well], row.test_date):
                    made["notes"] = _joined([made["notes"], "newer_test_left_out"])
                    made["reason"] = "; ".join(filter(None, (made["reason"], (
                        f"{newer} newer valid test(s) have no oil rate and were not used"))))
        if made.get("needed_stb_day") is not None:
            _doubted(made, data, well, row.test_date)
        records.append(made)
    records.sort(key=lambda r: (r.get("difference_stb_day") is None,
                                r.get("difference_stb_day") or 0, r["well"]))
    total = {"wells": len(balanced), "wells_left_out": len(data.names) - len(balanced)}
    if balanced:
        whole = _diluent.diluent_balance(tuple(balanced), target_api=target,
                                         volume_method=volume_method)
        total.update(crude_stb_day=whole.crude_stb_d, needed_stb_day=whole.needed_diluent_stb_d,
                     injected_stb_day=whole.injected_diluent_stb_d,
                     difference_stb_day=whole.difference_stb_d, excess_stb_day=whole.excess_stb_d,
                     shortfall_stb_day=whole.shortfall_stb_d, pool_blend_api=whole.pool_blend_api,
                     notes=_joined(whole.diagnostics))
    used = {"as_of": as_of, "target_api": target, "crude_api": crude_api,
            "diluent_api": diluent_api, "volume_method": volume_method,
            "maximum_test_age_days": maximum_test_age_days,
            "compute_missing_rates": compute_missing_rates, "tests_after_as_of_ignored": data.later}
    numbers = dict.fromkeys(("crude_stb_day", "needed_stb_day", "injected_stb_day",
                             "difference_stb_day"), float)
    return FieldAnswer(
        _table(_schema(test_date=date, **numbers, blend_api=float), records),
        _table({"wells": int, "wells_left_out": int, **numbers, "excess_stb_day": float,
                "shortfall_stb_day": float, "pool_blend_api": float, "notes": str}, [total]),
        _with_unmatched(used, data), f"diluent_need: diluent for {target:g} API, stb/d, from tests up to {as_of}",
        ("difference = injected - needed: negative means the well is short. excess and shortfall "
         "are summed apart. Gravities are predicted, not measured.",))


# ------------------------------------------------------------------ 5. suspect tests


def _checks_made(test) -> dict:
    """The checks that need no past that this record lets ``quality.check_tests`` make, and the
    efficiency from the pump constant, which that function takes only when one is reported."""
    done = {"repeats": True, "negative_values": True}
    if next(iter(test.identities()), None):
        done["sums"] = True
    if test.water_cut is not None:
        done["water_cut_limit"] = True
    if sum(getattr(test, name) is not None for name in _quality_pressures) > 1:
        done["pressure_order"] = True
    if test.volumetric_efficiency is not None:
        done["efficiency_limit"] = True
    elif test.speed_rpm and test.displacement_bbl_day_per_rpm:
        rates = read_rates(test, True)
        pumped = rates.liquid_without_diluent_stb_day
        if pumped is not None and test.diluent_injection == "below_pump":
            pumped = pumped + (rates.diluent_rate_stb_day or 0)
        if pumped is not None:
            done["efficiency_limit"] = True
            if pumped > 1.05 * test.speed_rpm * test.displacement_bbl_day_per_rpm:
                done["_above_one"] = True
    return done


_quality_pressures = ("casing_pressure_psi", "intake_pressure_psi", "pump_discharge_pressure_psi",
                      "reservoir_pressure_psi", "wellhead_pressure_psi")


_NOT_COMPARED = {"first_test": "first of its well", "unreadable_well": "of a well with an unreadable row",
                 "unreadable_row": "unreadable", "too_few_misses": "with too little past to learn a range",
                 "no_test": "without the value or speed compared", "stale_test": "too long after the one before"}


def _compared_quantity(rows, compute_missing_rates: bool) -> str:
    """The rate a well reports most often: liquid with diluent, else oil."""
    rates = [read_rates(test, compute_missing_rates) for test in rows]
    liquid = sum(r.liquid_with_diluent_stb_day is not None for r in rates)
    oil = sum(r.oil_rate_stb_day is not None for r in rates)
    return "liquid_with_diluent" if liquid and liquid >= oil else "oil"


@_numbers
def suspect_tests(tests, *, balance_tolerance: float = 0.05, level: float = 0.95,
                  quantity: str | None = None, pumps=None,
                  compute_missing_rates: bool = False) -> FieldAnswer:
    """Which tests to check before believing them; nothing is changed.

    ``quality.check_tests`` finds impossible and inconsistent values and copies;
    ``last_test.compare_new_test`` finds a test that does not fit the earlier ones of its well, at
    ``level``. Without ``quantity`` each well is compared by the rate it reports most often,
    ``"liquid_with_diluent"`` or ``"oil"`` (column ``quantity``).
    One row per test, the flagged ones first.
    """
    level = _level(level)
    _pumped.PumpedWellTest().balance_failures(balance_tolerance)
    data = _read_tests(tests, None, pumps, balance_tolerance)
    every = tuple(test for rows in data.wells.values() for test in rows)
    if quantity is not None:
        _last._spec(quantity)
    flags: dict = {}
    if every:
        for flag in _quality.check_tests(every, balance_tolerance=balance_tolerance).flags:
            flags.setdefault(flag.index, []).append(flag)
    asked = {well: quantity or _compared_quantity(rows, compute_missing_rates)
             for well, rows in data.wells.items()}
    clean = {well: rows for well, rows in data.sound.items() if well not in data.broken}
    rates_of = ("liquid_with_diluent", "oil")
    learned, unlearned = {}, {}
    for name in sorted({asked[well] for well in clean} | (set() if quantity else set(rates_of))):
        try:
            learned[name] = _learn(clean, name, compute_missing_rates)
        except WellkitError as error:
            if error.code == "invalid_option":
                raise
            unlearned[name] = (error.code, f"{error.code}: {error}")
    records, index = [], 0
    why_not: Counter = Counter()
    stopped = _stopped(data.wells)
    dry = _no_oil(data.wells, stopped)
    for well, rows in data.wells.items():
        first = asked[well]
        other = first if quantity else rates_of[first == rates_of[0]]
        both = zip(rows, _earlier(data.sound[well], first, compute_missing_rates),
                   _earlier(data.sound[well], other, compute_missing_rates))
        for test, (_, mine), (_, theirs) in both:
            rates = read_rates(test, compute_missing_rates)
            name, earlier = first, mine
            if (not quantity and getattr(rates, _last._spec(first)[0]) is None
                    and getattr(rates, _last._spec(other)[0]) is not None):
                name, earlier = other, theirs
            misses = learned.get(name)
            found = flags.get(index, [])
            index += 1
            codes = [flag.code for flag in found]
            # check_tests counts rows of its own list, not of your table.
            reasons = [f"same values as another record of {test.date}"
                       if flag.code == "duplicate_row" else flag.reason for flag in found]
            rank = min((flag.rank for flag in found), default=5)
            for states in (stopped, dry):
                if well in states and test.date == states[well][0] and test.valid:
                    code = "stopped_well" if states is stopped else dry[well][3]
                    codes.append(code)
                    reasons.append(states[well][1])
                    rank = min(rank, 3)
            made = {"well": well, "date": test.date, "quantity": name,
                    "computed": _joined(data.computed.get((well, test.date), ()))}
            comparison, miss, why = None, 0.0, None
            if well in data.broken:
                why = "unreadable_well"
            elif not earlier:
                why = "first_test"
            elif misses is None:
                why = unlearned[name][0]
            else:
                try:
                    # Unwrapped: these inputs are already plain Python, and looking through
                    # every past miss again for each test is what the wrapper would do.
                    comparison = _last.compare_new_test.__wrapped__(
                        earlier, test, misses=misses,
                        well=well, level=level, compute_missing_rates=compute_missing_rates)
                except WellkitError as error:
                    why = error.code
            checks = _checks_made(test)
            if checks.pop("_above_one", None):
                codes.append("efficiency_above_one")
                reasons.append("the pump delivers more than constant x speed: check the constant, "
                               "the speed or the rates")
                rank = min(rank, 3)
            made["checks"] = "; ".join([*checks, *(("past_range",) if comparison else ())])
            if comparison is None:
                why_not[why] += 1
                made["notes"] = "not_compared_with_past"
            else:
                expected = comparison.expected
                made.update(tested=comparison.observed, expected_low=expected.low,
                            expected_high=expected.high)
                if comparison.outside_range:
                    codes.append("outside_expected_range")
                    reasons.append("does not fit the earlier tests of its well: the well changed "
                                   "or the test is wrong; test again")
                    rank = min(rank, 3)
                    miss = abs(log(comparison.observed / expected.value))
            if not codes and comparison is None:
                codes.append("not_compared")
                reasons.append("only the checks that need no past were made (column checks)")
            made.update(status=_joined(codes) or "ok", reason=_joined(reasons),
                        _order=(9 if codes in ([], ["not_compared"]) else rank, -miss))
            records.append(made)
    for well, day, code, reason in data.bad_rows:
        records.append({"well": well, "date": day, "status": code, "reason": reason,
                        "_order": (4.5, 0.0)})
    records.sort(key=lambda r: (r["_order"], r["well"], r["date"]))
    shown = {r.get("quantity") for r in records}
    limits = {name: misses.age_limits_days for name, misses in learned.items() if name in shown}
    used = {"balance_tolerance": balance_tolerance, "level": level,
            "quantity": quantity or "per well (column quantity)",
            "compute_missing_rates": compute_missing_rates,
            "age_limits_days": (next(iter(limits.values())) if len(limits) == 1 else limits) or None,
            "not_compared_because": "; ".join(
                said for name, (_, said) in unlearned.items() if name in shown) or None}
    schema = {"well": str, "date": date, "status": str, "reason": str, "quantity": str,
              "tested": float, "expected_low": float, "expected_high": float, "computed": str,
              "notes": str, "checks": str}
    flagged = sum(r["status"] not in ("ok", "not_compared") for r in records)
    missed = sum(why_not.values()) + len(data.bad_rows)
    if data.bad_rows:
        why_not["unreadable_row"] += len(data.bad_rows)
    compared = f"{len(records) - missed} of {len(records)} tests compared with the earlier ones"
    if missed:
        compared += f"; {missed} not compared: " + ", ".join(
            f"{count} {_NOT_COMPARED.get(code, code)}" for code, count in why_not.most_common())
    return FieldAnswer(
        _table(schema, records), None, _with_unmatched(used, data),
        f"suspect_tests: {flagged} of {len(records)} tests to check, {missed} not compared",
        (compared + ".", "Nothing was changed. Correct a value, drop the row or set valid=False, "
         "and ask again. A test outside expected_low to expected_high may be a real change of the "
         "well."))


FieldAnswer.__module__ = __name__
def __getattr__(name):
    _refuse_removed_attribute(__name__, name)


# ------------------------------------------------------------------ 6. job outcomes


def _job_tests(records) -> tuple:
    """The valid tests of a well as ``outcome.JobRate``."""
    made = []
    for test in records:
        if not test.valid or test.date is None:
            continue
        liquid = test.liquid_without_diluent_stb_day
        if liquid is None and None not in (test.oil_rate_stb_day, test.water_rate_stb_day):
            liquid = test.oil_rate_stb_day + test.water_rate_stb_day
        made.append(_outcome.JobRate(date=test.date, oil_rate_stb_day=test.oil_rate_stb_day,
                                     liquid_rate_stb_day=liquid,
                                     uptime_fraction=test.uptime_fraction))
    return tuple(made)


def _other_changes(result, jobs: list, job_date: date, as_of: date) -> str:
    """The other changes of a job in words; other jobs are named even when no events were given."""
    known = result.other_events
    if known is None:
        known = _outcome._overlapping(jobs, job_date, result.window_end, as_of)
    named = [f"{event.date} {event.kind}" for event in known]
    if result.other_events is None:
        named.append("other changes not known")
    return _joined(named) or "none listed"


def _job_months(well: str, months: dict, rate_basis: str, as_of: date) -> tuple:
    made = []
    for month, row in sorted(months.items()):
        if month.replace(day=monthrange(month.year, month.month)[1]) > as_of:
            continue
        if row is None:
            raise _rejection("conflicting_records", "monthly",
                             f"monthly has two rows of {well} in {month:%Y-%m}")
        if row.get("complete") is not False:
            made.append(_outcome.monthly_rate(
                month, oil_stb=row.get("oil_stb"), water_stb=row.get("water_stb"),
                producing_days=row.get("producing_days"), rate_basis=rate_basis))
    return tuple(made)


def _job_rows(table, name: str, required: tuple) -> dict:
    """well -> rows of the jobs or events table, in the order given."""
    rows = typed(table, name)
    found: dict = {}
    for index, row in enumerate(rows.iter_rows(named=True)):
        blank = [column for column in required if row[column] is None]
        if blank:
            raise _rejection("missing_value", f"{name}.{blank[0]}",
                             f"{name} row {index + 1} has no {blank[0]}")
        found.setdefault(row["well"], []).append(row)
    return found


@_numbers
def job_outcomes(jobs, *, as_of: date, review_days: int, tests=None, monthly=None, events=None,
                 rate_basis: str = "producing_day") -> FieldAnswer:
    """What was measured after each job: ``outcome.job_outcome`` for every row of ``jobs``.
    The oil volume covers only the measured days, a spot test standing for its own day: it is not
    the total gain of the window.

    Give the rates as ``tests`` (daily records or tests) or as ``monthly`` volumes, not both. The
    other wells of that table with no job and no event in the dates are the cohort of each job.
    ``events`` lists the other dated changes of the wells; an empty table says there were none.
    Other rows of ``jobs`` of the same well count as other changes; without ``events`` the column
    ``other_events`` names those and says that other changes are not known. A known gain has the
    status ``value_without_range``: no range and no verdict. Rows after ``as_of`` are not read: a job
    after it gets no row and is counted in ``used["jobs_after_as_of_ignored"]``. A
    blank cell is never read as zero.
    """
    _date(as_of, "as_of")
    if (tests is None) == (monthly is None):
        raise _rejection("invalid_tables", "tests", "give tests or monthly, one of the two")
    given = _job_rows(jobs, "jobs", ("well", "job_date"))
    listed = {well: kept for well, rows in given.items()
              if (kept := [row for row in rows if row["job_date"] <= as_of])}
    later_jobs = sum(map(len, given.values())) - sum(map(len, listed.values()))
    changes = None if events is None else {
        well: [row for row in rows if row["date"] <= as_of]
        for well, rows in _job_rows(events, "events", ("well", "date", "kind")).items()}
    data = None if tests is None else _read_tests(tests, as_of)
    months = None if monthly is None else _read_monthly(monthly, as_of)[0]
    read: dict = {}

    def rates_of(well: str) -> tuple:
        if well not in read:
            read[well] = (_job_tests(data.sound.get(well, ())) if data is not None
                          else _job_months(well, months.get(well, {}), rate_basis, as_of))
        return read[well]

    def cohort_of(job: dict) -> dict:
        """The wells of the table with no job, and no event from 30 days before this one on."""
        first = job["job_date"] - timedelta(days=30)
        found = {}
        for other in (data.wells if data is not None else months):
            touched = changes is not None and any(
                (row.get("end_date") or row["date"]) >= first for row in changes.get(other, ()))
            if other in listed or touched or (data is not None and other in data.broken):
                continue
            try:
                if rates_of(other):
                    found[other] = rates_of(other)
            except WellkitError:
                continue      # an unreadable neighbour is left out of the cohort
        return found

    records = []
    for well in sorted(listed):
        for index, job in enumerate(listed[well]):
            made = {"well": well, "job_date": job["job_date"]}
            try:
                if data is not None and well in data.broken:
                    records.append(_failed(well, *data.broken[well], job_date=job["job_date"]))
                    continue
                rates = rates_of(well)
                if not rates:
                    records.append(_failed(well, "no_rates", "no rates of this well up to as_of",
                                           job_date=job["job_date"]))
                    continue
                others = [_outcome.JobEvent(date=other["job_date"], kind="job",
                                            end_date=other.get("job_end_date"))
                          for k, other in enumerate(listed[well]) if k != index]
                if changes is not None:
                    others += [_outcome.JobEvent(date=row["date"], kind=row["kind"],
                                                 end_date=row.get("end_date"))
                               for row in changes.get(well, ())]
                result = _outcome.job_outcome(
                    rates, job_date=job["job_date"], job_end_date=job.get("job_end_date"),
                    as_of=as_of, review_days=review_days, rate_basis=rate_basis,
                    events=None if changes is None else others,
                    cohort=cohort_of(job))
            except WellkitError as error:
                if error.code in ("invalid_window", "invalid_option"):
                    raise
                records.append(_failed(well, error.code, str(error), job_date=job["job_date"]))
                continue
            made.update({name: getattr(result, name) for name in _JOB_NUMBERS},
                        measured_days=result.measured_days, unmeasured_days=result.unmeasured_days,
                        records_without_hours_before=result.records_without_hours_before,
                        records_without_hours_after=result.records_without_hours_after,
                        status=result.status, reason=result.reason,
                        other_events=_other_changes(result, others, job["job_date"], as_of),
                        missing=_joined(result.missing), notes=_joined(result.diagnostics))
            if result.status == "known":
                _short(made, "value_without_range",
                       "no range and no verdict: none passed its test on public data")
            records.append(made)
    used = {"as_of": as_of, "review_days": review_days, "rate_basis": rate_basis,
            "events_given": events is not None, "jobs_after_as_of_ignored": later_jobs}
    if data is not None:
        used = _with_unmatched(used, data)
    return FieldAnswer(
        _table(_schema(job_date=date, **dict.fromkeys(_JOB_NUMBERS, float), measured_days=int,
                       unmeasured_days=int,
                       records_without_hours_before=int, records_without_hours_after=int, other_events=str, missing=str, range_reason=str),
               records),
        None, used, f"job_outcomes: measured oil (stb/d and bbl) against the baseline fixed at the job date, as of {as_of}",
        ("gain = real minus baseline; volumes cover the measured days only. "
         "No verdict: who signed the job concludes.",))


_JOB_NUMBERS = ("field_ratio", "baseline_oil_rate_stb_day", "actual_oil_rate_stb_day", "gain_oil_rate_stb_day",
                "uptime_before", "uptime_after", "measured_gain_oil_bbl",
                "measured_gain_from_rate_bbl", "measured_gain_from_uptime_bbl")


_public(__name__)
