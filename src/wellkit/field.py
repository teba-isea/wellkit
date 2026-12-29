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
from ._kernels.chosen_test import ChosenTest, WellTests
from ._kernels.decline.arps_monthly import MonthlyVolume
from ._kernels.field.show import render
from ._kernels.field.state import measured_oil, settle
from ._kernels.pumped_test import read_rates
from ._kernels.quality import verdict
from .diluent import VolumeMethod
from ._boundary import plain_number
from ._boundary import public as _public
from ._removed import refuse_removed_attribute as _refuse_removed_attribute
from ._validation import _date, _number, _rejection, point_out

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
    doubts: dict = field(default_factory=dict)      # (well, date) -> codes


def _names(rows, table: str) -> None:
    for name in ("well", "date" if table == "tests" else None):
        if name and rows[name].null_count():
            index = rows[name].is_null().arg_true()[0]
            raise _rejection("missing_value", f"{table}.{name}",
                             f"{table} row {index + 1} has no {name}")


def _split(text) -> list[str]:
    return [part for part in str(text or "").split("; ") if part]


def _judge(test, tolerance: float) -> tuple:
    """(code, reason, doubts): ``quality``'s verdict on one test, in the words of a row."""
    said = verdict(test, tolerance)
    code = reason = None
    if said.impossible:
        code = said.impossible[0].code
        broken = [check for check in said.impossible if check.code == code]
        if code == "negative_value":
            reason = f"{', '.join(check.field for check in broken)} below zero"
        elif code == "water_cut_above_one":
            reason = "water cut above 1: give it as a fraction, not a percent"
        else:
            code, reason = "unbalanced_test", (
                f"it fails {', '.join(check.code for check in said.impossible)} by more than {tolerance:g}")
        reason = f"the test of {test.date} is impossible: {reason}; correct it or set valid=False"
    return code, reason, tuple(dict.fromkeys(
        "efficiency_above_one" if check.kind == "efficiency_limit" else check.code
        for check in said.doubtful))


def _say(made: dict, reason: str, *notes: str) -> None:
    """Add to what the row already says."""
    made["notes"] = _joined([*_split(made.get("notes")), *notes])
    made["reason"] = "; ".join(filter(None, (made.get("reason"), reason)))


def _doubted(made: dict, data, well: str, *days) -> None:
    """Name on the row what is doubtful in the tests its values come from."""
    for day in days:
        if codes := data.doubts.get((well, day)):
            _say(made, f"the test of {day} is doubtful: {', '.join(codes)}", *codes)


def _marks(data, well: str, chosen: ChosenTest) -> str | None:
    """What was computed, by the table or here, behind the value of the test chosen."""
    return _joined([*data.computed.get((well, chosen.date), ()), *chosen.computed])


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
    # In an order of their own: that of the table must not choose between records of one date.
    listed = list(enumerate(rows.iter_rows(named=True)))
    records_on = Counter((row["well"], row["date"]) for _, row in listed)
    listed.sort(key=lambda item: (item[1]["well"], item[1]["date"],
                                  repr(sorted(item[1].items()))
                                  if records_on[item[1]["well"], item[1]["date"]] > 1 else ""))
    for index, row in listed:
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


def _reported(records, name: str, compute_missing_rates: bool) -> WellTests:
    """The tests of a well as a question reads them that asks for ``name`` and no speed."""
    return WellTests(records, (name,), compute_missing_rates=compute_missing_rates)


def _alone(tests: WellTests, value: float, columns: tuple, as_of: date, why: str, **more) -> dict:
    """The value of the newest of ``tests`` without a range, or that it is too old."""
    chosen, (name, value_last) = tests.answering[-1], columns
    age = (as_of - chosen.date).days
    if age > _OLDEST:
        return {"status": "stale_test", "reason": f"the last test is {age} days old, over {_OLDEST}"}
    return _short({name: value, value_last: chosen.values[0], "test_date": chosen.date,
                   "age_days": age, "reason": tests.why_passed(chosen.date)[1],
                   "notes": "later_test_skipped" if tests.passed_over(chosen.date) else None, **more},
                  "value_without_range", why)


def _learn(wells: dict, quantity: str, compute_missing_rates: bool):
    limits = _last.suggest_age_limits(wells, quantity=quantity, most_classes=3,
                                      compute_missing_rates=compute_missing_rates)
    return _last.learn_misses(wells, quantity=quantity, age_limits_days=limits,
                              compute_missing_rates=compute_missing_rates)


# ------------------------------------------------------------------ 1. rates now


def _speed_now(speed) -> dict:
    return {} if speed is None else {"speed_rpm": speed.rpm, "speed_date": speed.date, "speed_from": speed.source}


def _rare_basis(wells: Mapping) -> str:
    """The wells of the pressure basis that fewer of them use, with a test of each."""
    bases: dict = {}
    for well, tests in wells.items():
        for test in tests:
            if test.valid and test.pressure_basis:
                bases.setdefault(test.pressure_basis, {})[well] = test.date
    rare = min(bases, key=lambda basis: len(bases[basis]))
    return f"{rare} in: " + ", ".join(f"{well} ({day})" for well, day in list(bases[rare].items())[:6])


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
    read_on = {}         # well -> (day, speeds) of its latest reading
    if readings is not None:
        zone = frame(readings, "readings").collect_schema().get("time")
        zone = getattr(zone, "time_zone", None) or "UTC"
        read = typed(readings, "readings")
        _names(read, "readings")
        _unmatched(data, "readings", read["well"].to_list())
        if "speed_rpm" in read.columns:
            read = read.drop_nulls("time").sort("time")
            days = read["time"].dt.convert_time_zone(zone).dt.date().to_list()
            newest = {}
            for day, row in zip(days, read.iter_rows(named=True)):
                if day <= as_of and row["speed_rpm"] is not None:
                    if newest.get(row["well"]) != row["time"]:
                        newest[row["well"]], read_on[row["well"]] = row["time"], (day, set())
                    read_on[row["well"]][1].add(row["speed_rpm"])
    by_speed = _last._spec(quantity)[1]
    read_as = {well: _last._read(records, quantity, compute_missing_rates)
               for well, records in data.sound.items()}
    tested = {well: found.answering[-1] for well, found in read_as.items() if found.answering}
    states = settle(data, readings=read_on, tested=tested)
    wells = {well: records for well, records in data.sound.items() if well not in data.broken}
    used = {"as_of": as_of, "quantity": quantity, "level": level,
            "compute_missing_rates": compute_missing_rates, "tests_after_as_of_ignored": data.later}
    unlearned, answers = ("no_test", f"no test up to {as_of}"), {}
    if wells:
        try:
            misses = _learn(wells, quantity, compute_missing_rates)
            used.update(age_limits_days=misses.age_limits_days, past_misses=len(misses.misses))
            answers = {row.well: row for row in _last._rates_now(
                wells, misses=misses, as_of=as_of, speed_otherwise="last_test", level=level,
                speed_rpm={well: state.speed.rpm for well, state in states.items() if state.speed},
                compute_missing_rates=compute_missing_rates)}
        except WellkitError as error:
            if error.code == "invalid_option":
                raise
            unlearned = (error.code, str(error))
            if error.code == "mixed_pressure_basis":
                unlearned = (error.code, f"{error} {_rare_basis(wells)}")

    def last_known(well: str, tests) -> dict:
        """The value of the last test, beside the reason why there is none for now."""
        shown = _reported(tests, name, compute_missing_rates).answering[-1:]
        if not shown or shown[0].differs:
            return {}
        return {value_last: shown[0].values[0], "test_date": shown[0].date,
                "age_days": (as_of - shown[0].date).days, "computed": _marks(data, well, shown[0])}

    def without_range(well: str, code: str, tests) -> dict:
        """What the last test still gives without a range; {} when it gives nothing."""
        state, columns = states[well], (name, value_last)
        try:
            if code == "too_few_misses" and well in tested:
                chosen, now = tested[well], state.speed
                value = chosen.values[0]
                if by_speed:
                    value = value * now.rpm / chosen.values[1]
                return _alone(read_as[well], value, columns, as_of,
                              "no range: too few past comparisons of these wells to learn one",
                              computed=_marks(data, well, chosen), **_speed_now(now))
            if (by_speed and not state.stopped and not state.no_oil and not state.speed
                    and not state.speed_conflict and all(
                        test.speed_rpm is None for test in tests if test.valid)):
                found = _reported(tests, name, compute_missing_rates)
                if found.answering:
                    return _alone(found, found.answering[-1].values[0], columns, as_of,
                                  "no pump speed is recorded for this well: the last test as measured, "
                                  "not brought to a speed, with no range",
                                  computed=_marks(data, well, found.answering[-1]))
        except WellkitError as error:      # the records of the date of that test disagree
            return {"status": error.code, "reason": str(error)}
        return {}

    def row_of(well: str) -> dict:
        state, answer = states[well], answers.get(well)
        refusal = state.refusal(needs_oil=quantity == "oil", needs_speed=by_speed and well in tested)
        if refusal and refusal is not state.unreadable:
            return _failed(well, refusal.code, refusal.reason, **last_known(well, refusal.last))
        no_oil = None if quantity == "intake_pressure" else state.no_oil
        if answer and (rate := answer.rate_now):
            made = _failed(well, answer.status, answer.reason, **{
                name: rate.value, f"low_{name}": rate.low, f"high_{name}": rate.high,
                value_last: rate.test_value, "test_date": rate.test_date,
                "age_days": rate.age_days, **_speed_now(state.speed),
                "computed": _joined([*data.computed.get((well, rate.test_date), ()),
                                     *rate.computed_rates]),
                "notes": _joined(rate.diagnostics)})
            if no_oil:
                _say(made, no_oil.reason, no_oil.code)
            _doubted(made, data, well, rate.test_date)
            return made
        # An unreadable row refuses the well too, but its last readable test is shown.
        code, reason = (refusal.code, refusal.reason) if refusal else (
            (answer.status, answer.reason) if answer else unlearned)
        if code == "too_few_misses" and well in read_as and well not in tested:
            # Nothing was learned because the rates are blank: say so when they could be computed.
            said, why = read_as[well].why_passed(None)
            code, reason = (said, f"{said}: {why}") if said else (code, reason)
        tests = state.tests
        if code == "no_test" and any((test.water_cut or 0) > 1 for test in tests):
            reason += " A water cut is above 1: give it as a fraction, not a percent."
        made = {**_failed(well, code, reason), **last_known(well, tests),
                **({} if refusal else without_range(well, code, tests))}
        if made.get(name) is not None:
            _doubted(made, data, well, made["test_date"])
            if no_oil:
                _say(made, no_oil.reason, no_oil.code)
        return made

    records = [row_of(well) for well in data.names]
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

    ``after`` is the latest sound test up to ``as_of``, ``before`` the latest one from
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
                if found.before_date is not None:
                    answers[well], outside[well] = found, True
                    break
                if row.status == "no_earlier_test" != found.status:
                    answers[well] = row = found    # a test that could be used once put right
    records = []
    for well, state in settle(data).items():
        row = answers.get(well)
        if refusal := state.refusal(needs_oil=True):
            made = _failed(well, refusal.code, refusal.reason)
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
                # The verdict on each test says whether its efficiency is doubtful, not the split.
                unusable = any("efficiency_above_one" in data.doubts.get((well, day), ())
                               for day in used_dates)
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
                    "notes": _joined([*(code for code in change.diagnostics if unusable
                                        or code != "efficiency_above_one"), *row.diagnostics])})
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
                if newer := row.passed_over:
                    _say(made, f"{newer} newer sound test(s) have no oil rate and were not used",
                         "newer_test_left_out")
                if untested:
                    made["error_stb_day"] = None
                    made["notes"] = _joined(n for n in made["notes"].split("; ")
                                            if n != "within_reading_error") if made["notes"] else None
                    _short(made, "value_without_range", untested)
            elif row.status in ("missing_value", "invalid_rate", "rate_computable_not_reported",
                                "unknown_water_cut_basis") and row.pair:
                # The causes need more than the two tests say; the change of oil does not.
                pair = [_reported((test,), "oil_rate_stb_day", compute_missing_rates).answering[0]
                        for test in row.pair]
                oil = [chosen.values[0] for chosen in pair]
                if all(oil):
                    made.update(before_stb_day=oil[0], after_stb_day=oil[1],
                                change_stb_day=oil[1] - oil[0], reason=None)
                    _short(made, "value_without_range", "the change of oil only, with no causes and "
                           f"not tested against past noise: {row.reason.split(': ', 1)[-1]}")
                    made["computed"] = _joined(mark for chosen in pair
                                               for mark in _split(_marks(data, well, chosen)))
            if well in outside and made.get("change_stb_day") is not None:
                days = (row.after_date - row.before_date).days
                _short(made, "other_interval", f"compared with the test {days} days earlier: none "
                       f"is {min_days} to {max_days} days before the latest one")
            if made.get("change_stb_day") is not None:
                _doubted(made, data, well, row.before_date, row.after_date)
                left = [day for name, day in data.impossible
                        if name == well and (row.after_date - day).days <= max_days]
                if left:
                    _say(made, "left out as impossible: the test of " + ", ".join(map(str, left)),
                         "impossible_test_left_out")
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


def _no_range(error: WellkitError, past, today, horizon: int) -> str:
    """Why the past forecasts teach no range: all that is missing, in the words of the answer."""
    if error.code != "insufficient_data":
        return f"no range: {error}"
    wells = {record.well for record in past}
    counted = len({_ranges._quarter(record) for record in past})
    missing = []
    if len(wells) < _ranges._MIN_WELLS:
        missing.append(f"at least {_ranges._MIN_WELLS} wells with past forecasts, got {len(wells)}")
    if counted < _ranges._MIN_CASES:
        missing.append(f"at least {_ranges._MIN_CASES} past forecasts of different wells or calendar "
                       f"quarters, got {counted}")
    if not missing:
        return (f"no range: it is learned from past forecasts of two periods of {horizon} months "
                "that do not overlap; more months are needed")
    first = ("" if wells.issuperset(today) else
             f". A well has its first after {_production._BACK_FORECAST_PRODUCING} producing months "
             f"and the {horizon} that follow")
    return f"no range: it is learned from {', and '.join(missing)}{first}"


def _point(made: dict, history, cutoff: date, horizon: int) -> None:
    """The forecast alone, from the ``history`` that follows a missing month."""
    try:
        found = _production.forecast_monthly_with_activity(history, as_of=cutoff, months=horizon)
    except WellkitError:
        return
    if "last_report_zero" in found.diagnostics:
        return
    made["oil_stb"] = _ranges._monthly_total(found.forecast, cutoff, horizon, "months")
    made["reason"] = None
    _short(made, "value_without_range",
           f"from the months since {history[0].month} only: an earlier month is missing")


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
    monthly_forecast_ranges`` taught by repeating past forecasts of your wells month by month,
    which takes at least 10 wells; with less, ``range_reason`` says what is missing. A well that
    produced no oil in the last month has no forecast or range and is not in the total.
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
        ranges = None
        no_range = "no range: every forecast is from the months after a missing one"
        if today:
            try:
                ranges = _ranges.monthly_forecast_ranges(tuple(past), today)
            except WellkitError as error:    # the wells and the total are given without a range
                no_range = _no_range(error, past, today, horizon)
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
                _short(made, "value_without_range", no_range)
            if made["status"] in ("insufficient_data", "missing_month") and well in tails:
                _point(made, tails[well], cutoff, horizon)
            made["notes"] = _joined(notes)
            records.append(made)
        total = {"months": horizon, "wells": len(bounds), "wells_left_out": len(names) - len(bounds)}
        if ranges is None:
            given = [r["oil_stb"] for r in records
                     if r["months"] == horizon and r.get("oil_stb") is not None]
            if given:
                total.update(oil_stb=sum(given), wells=len(given),
                             wells_left_out=len(names) - len(given),
                             status="value_without_range", reason=no_range)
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

    Crude and injected diluent are those of the latest sound test with an oil rate, as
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
    records, balanced = [], []
    for well, state in settle(data).items():
        crude = _per_well("crude_api", well, given, crude_api)
        light = _per_well("diluent_api", well, given, diluent_api)
        if refusal := state.refusal(needs_oil=True):
            records.append(_failed(well, refusal.code, refusal.reason,
                                   test_date=refusal.last[0].date if refusal.last else None))
            continue
        if not state.tests:
            records.append(_failed(well, "no_recent_test", f"no test up to {as_of}"))
            continue
        if crude is None or light is None:
            missing = "crude_api" if crude is None else "diluent_api"
            records.append(_failed(well, "missing_gravity",
                                   f"{missing} is in neither the wells table nor the call"))
            continue
        try:
            row = _diluent._well_diluents(
                {well: state.tests}, crude_api=crude, diluent_api=light, as_of=as_of,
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
                if newer := row.passed_over:
                    _say(made, f"{newer} newer sound test(s) have no oil rate and were not used",
                         "newer_test_left_out")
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
    asked = {well: quantity or _compared_quantity(
        [test for test in data.sound[well] if test.valid] or rows, compute_missing_rates)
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
    states = settle(data)
    for well, rows in data.wells.items():
        first, state = asked[well], states[well]
        other = first if quantity else rates_of[first == rates_of[0]]
        read_as = {name: _last._read(data.sound[well], name, compute_missing_rates)
                   for name in {first, other}}
        for test, judged in zip(rows, data.sound[well]):
            rates = read_rates(test, compute_missing_rates)
            name = first
            if (not quantity and getattr(rates, _last._spec(first)[0]) is None
                    and getattr(rates, _last._spec(other)[0]) is not None):
                name = other
            misses = learned.get(name)
            found = flags.get(index, [])
            index += 1
            codes = [flag.code for flag in found]
            # check_tests counts rows of its own list, not of your table.
            reasons = [f"same values as another record of {test.date}"
                       if flag.code == "duplicate_row" else flag.reason for flag in found]
            rank = min((flag.rank for flag in found), default=5)
            if (said := state.stopped or state.no_oil) and test.date == said.date and judged.valid:
                codes.append(said.code)
                reasons.append(said.reason)
                rank = min(rank, 3)
            made = {"well": well, "date": test.date, "quantity": name,
                    "computed": _joined(data.computed.get((well, test.date), ()))}
            comparison, miss, why = None, 0.0, None
            if well in data.broken:
                why = "unreadable_well"
            elif test.date == rows[0].date:
                why = "first_test"
            elif misses is None:
                why = unlearned[name][0]
            else:
                try:
                    comparison = _last._compare(
                        read_as[name].before(test.date),
                        _last._new(test, name, compute_missing_rates), misses, well, level)
                except WellkitError as error:
                    why = error.code
            made["checks"] = "; ".join(["repeats", *verdict(test, balance_tolerance).checks,
                                        *(("past_range",) if comparison else ())])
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
    records.sort(key=lambda r: (r["_order"], r["well"], r["date"] or date.min))    # a pump has none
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


def _job_tests(records, compute_missing_rates: bool) -> tuple[dict, list]:
    """(day -> its ``outcome.JobRate``, or the error it raises if read; tests with oil below zero).

    The records of a day are read together, each rate and the uptime from those that state it: they
    conflict only when two state it differently."""
    valid = [test for test in records if test.valid]
    below = [test for test in valid if (measured_oil(test) or 0) < 0]
    valid = [test for test in valid if test not in below]
    names = ("oil_rate_stb_day", "liquid_without_diluent_stb_day", "uptime_fraction")
    read: dict = {test.date: {} for test in valid}
    for name in names:
        for found in _reported(valid, name, compute_missing_rates).answering:
            read[found.date][name] = found
    made: dict = {}
    for day, found in read.items():
        try:
            oil, liquid, uptime = (found[name].values[0] if name in found else None for name in names)
        except WellkitError as error:
            made[day] = error
            continue
        try:
            made[day] = _outcome.JobRate(
                date=day, oil_rate_stb_day=oil, uptime_fraction=uptime,
                liquid_rate_stb_day=None if liquid is not None and liquid < 0 else liquid)
        except WellkitError as error:
            point_out(error, f"the test of {day}")
            made[day] = error
    return made, below


# What a job lacks when its oil rates are blank: computing them may give the answer.
_LACKS_RATES = {"production_before_job", "oil_rates_before_job", "longer_baseline",
                "oil_rates_after_job", "days_after_job"}


def _about_tests(made: dict, tests: tuple, below: list, result, data, reads,
                 compute_missing_rates: bool) -> None:
    """Say of the tests the job reads which oil rates were computed or could be, which test was left
    out because its oil is below zero, and which are doubtful."""
    oil = _reported([test for test in tests if test not in below], "oil_rate_stb_day",
                    compute_missing_rates)
    made["computed"] = _joined(mark for found in oil.answering if reads(found.date)
                               for mark in _split(_marks(data, made["well"], found)))
    blank = [item for item in oil.could_answer if reads(item[0])]
    if blank:
        _, code, reason = blank[-1]
        made["reason"] = "; ".join(filter(None, (reason, made["reason"])))
        if result.status != "known" and _LACKS_RATES & set(result.missing) \
                and "review_window_end" not in result.missing:
            made["status"] = code
    if left := sorted({test.date for test in below if reads(test.date)}):
        _say(made, f"left out: in {_tests_of(left)} water and diluent are more than the liquid, so "
             "oil is below zero", "oil_below_zero_left_out")
    doubts = {found.date: codes for found in oil.answering if reads(found.date)
              and (codes := data.doubts.get((made["well"], found.date)))}
    if doubts:
        codes = list(dict.fromkeys(code for found in doubts.values() for code in found))
        _say(made, f"doubtful: {_tests_of(list(doubts))} ({', '.join(codes)})", *codes)


def _tests_of(days: list) -> str:
    shown = ", ".join(map(str, days[:3])) + (f" and {len(days) - 3} more" if len(days) > 3 else "")
    return f"the test{'s' if len(days) > 1 else ''} of {shown}"


def _other_changes(result, jobs: list, job_date: date, as_of: date) -> str:
    """The other changes of a job in words; other jobs are named even when no events were given."""
    known = result.other_events
    if known is None:
        known = _outcome._overlapping(jobs, job_date, result.window_end, as_of)
    named = [f"{event.date} {event.kind}" for event in known]
    if result.other_events is None:
        named.append("other changes not known")
    return _joined(named) or "none listed"


def _job_months(well: str, months: dict, rate_basis: str, as_of: date) -> dict:
    """month -> its ``outcome.JobRate``, or the error it raises if read."""
    made: dict = {}
    for month, row in sorted(months.items()):
        if month.replace(day=monthrange(month.year, month.month)[1]) > as_of:
            continue
        try:
            if row is None:
                raise _rejection("conflicting_records", "monthly",
                                 f"monthly has two rows of {well} in {month:%Y-%m}")
            if row.get("complete") is not False:
                made[month] = _outcome.monthly_rate(
                    month, oil_stb=row.get("oil_stb"), water_stb=row.get("water_stb"),
                    producing_days=row.get("producing_days"), rate_basis=rate_basis)
        except WellkitError as error:
            made[month] = error
    return made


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
                 rate_basis: str = "producing_day",
                 compute_missing_rates: bool = False) -> FieldAnswer:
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
    blank cell is never read as zero, and a blank rate that the others of its test would give is
    computed only with ``compute_missing_rates``: without it the row says
    ``rate_computable_not_reported``.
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

    def records_of(well: str) -> tuple[dict, list]:
        if well not in read:
            read[well] = (_job_tests(data.sound.get(well, ()), compute_missing_rates)
                          if data is not None
                          else (_job_months(well, months.get(well, {}), rate_basis, as_of), []))
        return read[well]

    def reader(job: dict):
        """Whether the calculation of a job reads a day, or the month that starts on it."""
        end, start, stop = _outcome._window(job["job_date"], job.get("job_end_date"), review_days)
        first = job["job_date"] - timedelta(days=_outcome._HISTORY_DAYS)

        def reads(day: date) -> bool:
            last = day if months is None else day.replace(day=monthrange(day.year, day.month)[1])
            return (last < job["job_date"] and (day >= first or months is not None)
                    or start <= day and last <= stop)
        return reads

    def rates_of(well: str, reads) -> tuple:
        """The records of a well; one that cannot be used refuses only when the job reads it."""
        made = []
        for day, record in records_of(well)[0].items():
            if not isinstance(record, WellkitError):
                made.append(record)
            elif reads(day):
                raise record
        return tuple(made)

    def cohort_of(job: dict, reads) -> dict:
        """The wells of the table with no job, and no event from 30 days before this one on."""
        first = job["job_date"] - timedelta(days=30)
        found = {}
        for other in (data.wells if data is not None else months):
            touched = changes is not None and any(
                (row.get("end_date") or row["date"]) >= first for row in changes.get(other, ()))
            if other in listed or touched or (data is not None and other in data.broken):
                continue
            try:
                if rates := rates_of(other, reads):
                    found[other] = rates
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
                reads = reader(job)
                rates = rates_of(well, reads)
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
                    cohort=cohort_of(job, reads))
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
            if data is not None:
                _about_tests(made, data.sound[well], records_of(well)[1], result, data, reads,
                             compute_missing_rates)
            records.append(made)
    used = {"as_of": as_of, "review_days": review_days, "rate_basis": rate_basis,
            "events_given": events is not None, "compute_missing_rates": compute_missing_rates,
            "jobs_after_as_of_ignored": later_jobs}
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
