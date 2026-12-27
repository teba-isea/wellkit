"""One record for a test of a pumped well, in one place for every calculation that reads tests.

The record holds what was reported and keeps what is missing as missing. It is accepted as is by
``quality.check_tests``, ``quality.repeatability`` and ``last_test``; ``changes``, ``pcp``,
``well_allocation`` and ``diluent_plan`` each convert it with one call that names what it lacks.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date

from ._boundary import public as _public
from ._kernels.pumped_test import PumpedWellTest, Rates
from ._validation import _iterable, shown
from .well import _date, _number, _rejection

__stability__ = "stable"

__all__ = ["PumpedWellTest", "Rates", "PumpInstallation", "by_well", "displacement_in_force",
           "with_pump_displacement"]


def _tests(tests, field: str = "tests") -> tuple[PumpedWellTest, ...]:
    rows = tuple(_iterable(tests, field, code="invalid_tests"))
    for index, row in enumerate(rows):
        if type(row) is not PumpedWellTest:
            raise _rejection("invalid_tests", f"{field}[{index}]",
                             f"{field} must hold pumped_test.PumpedWellTest records")
    return rows


def _wells(value, field: str = "wells") -> None:
    if not isinstance(value, Mapping) or not value or any(type(k) is not str for k in value):
        raise _rejection("invalid_wells", field, f"{field} must map well names, got {shown(value)}")


def _whole_days(value, name: str, least: int = 0) -> None:
    if type(value) is not int or value < least:
        raise _rejection("invalid_option", name,
                         f"{name} must be a whole number of at least {least}")


def by_well(tests: Iterable[PumpedWellTest]) -> dict[str, tuple[PumpedWellTest, ...]]:
    """Group a table of tests by well, each well in date order; same-day tests keep their order.

    Every test needs a well and a date here.
    """
    wells: dict[str, list[PumpedWellTest]] = {}
    for index, test in enumerate(_tests(tests)):
        for name in ("well", "date"):
            if getattr(test, name) is None:
                raise _rejection("invalid_tests", f"tests[{index}].{name}",
                                 f"tests[{index}] has no {name}, so it belongs to no history")
        wells.setdefault(test.well, []).append(test)
    return {well: tuple(sorted(rows, key=lambda test: test.date))
            for well, rows in sorted(wells.items())}


@dataclass(frozen=True, kw_only=True)
class PumpInstallation:
    """A pump run into a well. None says its constant is not known."""

    well: str
    installed_on: date
    displacement_bbl_day_per_rpm: float | None

    def __post_init__(self):
        if type(self.well) is not str or not self.well:
            raise _rejection("invalid_well", "well", "well must be a non-empty name")
        _date(self.installed_on, "installed_on")
        if self.displacement_bbl_day_per_rpm is not None:
            _number(self.displacement_bbl_day_per_rpm, "invalid_displacement",
                    "displacement_bbl_day_per_rpm", "bbl/d/rpm", above=0)


def _installed(installations) -> dict[str, list[PumpInstallation]]:
    rows = tuple(_iterable(installations, "installations", code="invalid_installations"))
    wells: dict[str, list[PumpInstallation]] = {}
    for index, row in enumerate(rows):
        if type(row) is not PumpInstallation:
            raise _rejection("invalid_installations", f"installations[{index}]",
                             "installations must hold pumped_test.PumpInstallation records")
        wells.setdefault(row.well, []).append(row)
    return {well: sorted(found, key=lambda row: row.installed_on)
            for well, found in wells.items()}


def _in_force(found: list[PumpInstallation], on: date) -> float | None:
    past = [row for row in found if row.installed_on <= on]
    if not past:
        return None
    last = [row for row in past if row.installed_on == past[-1].installed_on]
    if len({row.displacement_bbl_day_per_rpm for row in last}) > 1:
        raise _rejection("conflicting_installations", "installations",
                         f"{last[0].well} has two pump constants installed on "
                         f"{last[0].installed_on}")
    return last[0].displacement_bbl_day_per_rpm


def displacement_in_force(installations: Iterable[PumpInstallation], *, well: str,
                          on: date) -> float | None:
    """The pump constant of the latest installation of the well on or before ``on``.

    None before the first installation listed, and when that installation has no constant: an
    earlier pump's constant is not carried over. A pump is taken to stay until the next
    installation; a missing entry in your list cannot be seen.
    """
    return _in_force(_installed(installations).get(well, []), _date(on, "on"))


def with_pump_displacement(tests: Iterable[PumpedWellTest],
                           installations: Iterable[PumpInstallation]
                           ) -> tuple[PumpedWellTest, ...]:
    """The tests, each without a pump constant given the one in force on its date.

    A constant the test already reports is kept. A test without well or date, or with no
    installation in force, stays without.
    """
    wells = _installed(installations)
    result = []
    for test in _tests(tests):
        if (test.displacement_bbl_day_per_rpm is None and test.well is not None
                and test.date is not None):
            found = _in_force(wells.get(test.well, []), test.date)
            if found is not None:
                test = replace(test, displacement_bbl_day_per_rpm=found)
        result.append(test)
    return tuple(result)


for _record in (PumpedWellTest, Rates, PumpInstallation):
    _record.__module__ = __name__


_public(__name__)
