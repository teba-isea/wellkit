"""Every stable operation gives one answer for a plain number and the NumPy number of equal value."""

import inspect
import pickle
import warnings
from collections import deque
from dataclasses import fields, is_dataclass, replace
from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from wellkit import (
    WellkitError, decline as d, multiphase as mp, production as p, production_clock as clock,
    series as s, well,
)
from wellkit._registry import OPERATIONS
from wellkit.serialize import _export

from .test_call import JAN, MONTHLY, REQUESTS, VOLUMES

STABLE = sorted(name for name, operation in OPERATIONS.items() if operation.tier == "stable")

# Each kind gives the NumPy value of a plain one, and the plain value it must be equal to.
KINDS = {
    "float64 and int64": ({float: np.float64, int: np.int64, bool: np.bool_}, lambda value: value),
    "float32 and int32": ({float: np.float32, int: np.int32, bool: np.bool_},
                          lambda value: float(np.float32(value)) if type(value) is float else value),
    "float64 for whole numbers": ({float: np.float64, int: np.float64, bool: np.bool_},
                                  lambda value: float(value) if type(value) is int else value),
}


def _replaced(value, change):
    """The same request with every number at any depth changed, built through the public constructors."""
    if type(value) in (bool, int, float):
        return change(value)
    if type(value) in (tuple, list):
        return type(value)(_replaced(item, change) for item in value)
    if type(value) is dict:
        return {key: _replaced(item, change) for key, item in value.items()}
    if is_dataclass(value):
        return replace(value, **{field.name: _replaced(getattr(value, field.name), change)
                                 for field in fields(value) if field.init and not field.name.startswith("_")})
    return value


def _exact(value):
    """Every bit and every type of a result, which == does not tell apart."""
    kind = type(value).__name__
    if isinstance(value, float):
        return kind, float(value).hex()
    if isinstance(value, (tuple, list)):
        return kind, [_exact(item) for item in value]
    if isinstance(value, dict):
        return kind, [(_exact(key), _exact(item)) for key, item in value.items()]
    if is_dataclass(value):
        return kind, [(field.name, _exact(getattr(value, field.name))) for field in fields(value)]
    assert not isinstance(value, (np.generic, np.ndarray)), value
    return kind, repr(value)


def _answer(name, request, change):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            return _exact(_export(name)(**_replaced(request, change)))
    except WellkitError as error:
        return error.code, error.field, str(error)


@pytest.mark.parametrize("name", STABLE)
def test_every_stable_operation_answers_the_same_with_numpy_numbers(name):
    request = REQUESTS[name]
    for label, (kinds, equal) in KINDS.items():
        expected = _answer(name, request, equal)
        if label == "float64 and int64":
            assert len(expected) == 2, expected
        assert _answer(name, request, lambda value: kinds[type(value)](value)) == expected, label


def _arrays(value):
    if type(value) in (tuple, list):
        if value and {type(item) for item in value} <= {int, float}:
            return np.array(value)
        return type(value)(map(_arrays, value))
    if type(value) is dict:
        return {key: _arrays(item) for key, item in value.items()}
    return value


@pytest.mark.parametrize("name", [name for name in STABLE if any(
    type(_arrays(value)) is np.ndarray for value in REQUESTS[name].values())])
def test_a_list_of_numbers_can_be_an_array(name):
    plain = {key: type(value)(map(float, value)) if type(_arrays(value)) is np.ndarray else value
             for key, value in REQUESTS[name].items()}
    given = {key: np.array(value) if type(_arrays(value)) is np.ndarray else value
             for key, value in plain.items()}
    assert _answer(name, given, lambda value: value) == _answer(name, plain, lambda value: value)


def test_a_complete_month_read_from_a_table_is_complete():
    rows = [d.MonthlyVolume(row.month, np.float64(row.volume_bbl), np.True_) for row in VOLUMES]
    assert p.forecast_monthly(**{**MONTHLY, "history": rows}) == p.forecast_monthly(**MONTHLY)
    with pytest.raises(WellkitError, match="partial"):
        p.forecast_monthly(**{**MONTHLY, "history": [*rows[:-1], replace(rows[-1], complete=np.False_)]})


NOT_NUMBERS = ["1", Decimal(1), np.bool_(True), True, np.array(1.0), np.array([1.0]), np.str_("1"),
               np.timedelta64(1, "D"), np.complex128(1)]


@pytest.mark.parametrize("value", NOT_NUMBERS, ids=lambda value: f"{type(value).__name__}-{value}")
@pytest.mark.parametrize("ask", [
    lambda value: mp.water_cut(oil_bbl=value, water_bbl=1),
    lambda value: p.forecast_monthly(**{**MONTHLY, "history": [replace(VOLUMES[0], volume_bbl=value), *VOLUMES[1:]]}),
    lambda value: s.reduce_values([1.0, value], s.Sum(), min_points=1, null_policy="omit"),
    lambda value: well.WellTest(JAN, value, 0.5, 100),
    lambda value: d.nominal_to_effective(value, interval=1, b=0, convention="secant", effective_unit="fraction"),
], ids=["water_cut", "forecast_monthly", "reduce_values", "WellTest", "nominal_to_effective"])
def test_what_is_not_a_number_stays_refused(ask, value):
    with pytest.raises(WellkitError):
        ask(value)


def test_an_integer_does_not_stand_for_a_flag():
    with pytest.raises(WellkitError):
        p.forecast_monthly(**{**MONTHLY, "history": [replace(VOLUMES[0], complete=np.int64(1)), *VOLUMES[1:]]})


def test_iterators_and_other_containers_are_read_once():
    values = [1.5, None, 2.5]
    expected = s.reduce_values(values, s.Sum(), min_points=1, null_policy="omit")

    class Table:
        def __iter__(self):
            return iter([np.float32(1.5), None, np.float32(2.5)])

    for given in (iter(Table()), Table(), deque(Table())):
        assert s.reduce_values(given, s.Sum(), min_points=1, null_policy="omit") == expected


MASKED = [np.ma.masked_invalid([1.5, np.nan, 2.5]), np.ma.array([1.5, 99.0, 2.5], mask=[0, 1, 0]),
          np.ma.array([1.0, 2.0], mask=[1, 1])]


@pytest.mark.parametrize("values", MASKED, ids=["invalid", "explicit", "all"])
@pytest.mark.parametrize("code,ask", [
    ("invalid_value", lambda values: s.reduce_values(values, s.Sum(), min_points=1, null_policy="omit")),
    ("invalid_number", lambda values: s.interpolate(**{**REQUESTS["series.interpolate"], "queries": values})),
], ids=["reduce_values", "interpolate"])
def test_a_masked_array_is_refused_instead_of_read(values, code, ask):
    with pytest.raises(WellkitError, match="pass None for a missing value, or fill the array") as refused:
        ask(values)
    assert refused.value.code == code


def test_the_input_is_not_changed_and_a_plain_one_is_not_copied():
    row = d.MonthlyVolume(JAN, np.float32(310))
    history = [row, *VOLUMES[1:]]
    p.forecast_monthly(**{**MONTHLY, "history": history})
    assert history[0] is row and type(row.volume_bbl) is np.float32
    grid = REQUESTS["spatial.contours"]["grid"]
    assert _answer("spatial.contours", REQUESTS["spatial.contours"], lambda value: value)
    assert type(grid.values) is tuple


def test_grouping_returns_what_it_was_given():
    array = np.array([1.0, 2.0])
    group, = s.group_observations([(JAN, array), (JAN, np.int64(3))], periods=[s.Period(JAN, date(2024, 2, 1))])
    assert group.observations[0][1] is array
    assert type(group.observations[1][1]) is int


@pytest.mark.parametrize("name", STABLE)
def test_a_stable_function_can_be_sent_to_another_process(name):
    function = _export(name)
    assert pickle.loads(pickle.dumps(function)) is function
    assert "args" not in inspect.signature(function).parameters
    assert function.__doc__ and function.__stability__ == "stable"


def test_a_warning_names_the_line_of_the_user(monkeypatch):
    """The shared boundary adds a call between the user and the function: the warning must skip it."""
    monkeypatch.setattr("wellkit._warnings._warned", set())
    january = clock.MonthlyReport(JAN, date(2024, 2, 1), date(2024, 2, 1), 310, 31)
    options = d.DuongRateOptions(origin=date(2023, 12, 1), anchor=date(2024, 2, 1), rate_bounds_bbl_day=(1, 100),
                                 a_bounds=(.1, 10), m_bounds=(1.01, 2), method="ordinary")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        d.compare_monthly_rate_curves([january], history_start=JAN, test_start=date(2024, 2, 1),
                                      test_stop=date(2024, 3, 1),
                                      candidates=[d.DuongRateCandidate(label="duong", options=options)])
    assert {item.filename for item in caught} == {__file__}
