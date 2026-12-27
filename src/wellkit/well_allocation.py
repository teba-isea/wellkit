"""Well tests against monthly volumes: what the tests imply and how a total is shared."""

from ._kernels.well_allocation import (
    AllocatedShare,
    Allocation,
    ProducingTime,
    ReportedVolume,
    TestRate,
    TheoreticalVolume,
    VolumeComparison,
    allocate_total,
    compare_with_reported,
    theoretical_volumes,
)
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from ._boundary import public as _public
from .pumped_test import PumpedWellTest, _tests
from ._validation import _number, _rejection
from ._kernels.pumped_test import basis_missing, basis_reason, blank_reason, computable, read_rates

__stability__ = "stable"

__all__ = [
    "AllocatedShare",
    "Allocation",
    "ProducingTime",
    "ReportedVolume",
    "TestRate",
    "TestRateRow",
    "TheoreticalVolume",
    "VolumeComparison",
    "allocate_total",
    "compare_with_reported",
    "theoretical_volumes",
    "test_rates",
]

_QUANTITIES = ("oil", "liquid_without_diluent", "liquid_with_diluent")


@dataclass(frozen=True)
class TestRateRow:
    """One test record as ``TestRate``, or why it cannot be one."""

    well: str | None
    date: date | None
    status: str
    reason: str | None
    rate: TestRate | None
    computed_rates: tuple[str, ...] = ()


def test_rates(tests: Iterable[PumpedWellTest], *,
               quantity: Literal["oil", "liquid_without_diluent", "liquid_with_diluent"],
               relative_error: float | None,
               compute_missing_rates: bool = False) -> tuple[TestRateRow, ...]:
    """The rates of a table of test records for ``theoretical_volumes``, one row each.

    ``quantity`` is what your monthly volumes count. ``relative_error`` is one standard
    deviation of a test as a fraction, for example from ``quality.repeatability``; None leaves
    the volumes without uncertainty. Send the ``rate`` of the "ok" rows on. A blank rate is
    computed from the others only with ``compute_missing_rates``; the row then names it in
    ``computed_rates``, which ``theoretical_volumes`` does not carry on.
    """
    if quantity not in _QUANTITIES:
        raise _rejection("invalid_option", "quantity",
                         f"quantity must be one of {', '.join(_QUANTITIES)}")
    if relative_error is not None:
        _number(relative_error, "invalid_value", "relative_error", "fraction", minimum=0,
                maximum=1)
    name = "oil_rate_stb_day" if quantity == "oil" else f"{quantity}_stb_day"
    rows = []
    for test in _tests(tests):
        rates = read_rates(test, compute_missing_rates)
        value = getattr(rates, name)
        if not test.valid:
            status, reason = "test_not_valid", "the test is marked not valid"
        elif test.well is None or test.date is None:
            status, reason = "missing_value", "the test lacks its well or its date"
        elif value is None and quantity == "oil" and basis_missing(test, name):
            status, reason = "unknown_water_cut_basis", basis_reason("the test")
        elif value is None and computable(test, name):
            status, reason = "rate_computable_not_reported", blank_reason("the test", (name,))
        elif value is None:
            status, reason = "missing_value", f"the test lacks {name}"
        elif value < 0:
            status, reason = "invalid_value", f"{name} is negative"
        else:
            status, reason = "ok", None
        rows.append(TestRateRow(
            test.well, test.date, status, reason,
            TestRate(test.well, test.date, value, relative_error) if status == "ok" else None,
            (name,) if status == "ok" and name in rates.filled else ()))
    return tuple(rows)


for _record in (AllocatedShare, Allocation, ProducingTime, ReportedVolume,
                TestRate, TestRateRow, TheoreticalVolume, VolumeComparison):
    _record.__module__ = __name__


_public(__name__)
