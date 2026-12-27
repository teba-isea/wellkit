import json
import math
import random
from datetime import date
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from wellkit import WellkitError, call, dumps, loads, well_allocation as wa
from wellkit.pumped_test import PumpedWellTest
from wellkit._kernels.well_allocation import _shares
from wellkit.pumped_test import PumpedWellTest

CASES = json.loads((Path(__file__).resolve().parents[1] / "specs/cases/well_allocation.json").read_text())
REL = CASES["tolerance_relative"]
JAN = date(2024, 1, 1)


def months(count):
    return [date(2020 + i // 12, i % 12 + 1, 1) for i in range(count)]


@pytest.mark.parametrize("case", CASES["theoretical"], ids=lambda case: case["id"])
def test_theoretical_cases(case):
    tests = [wa.TestRate("a", date.fromisoformat(d), q, e) for d, q, e in case["tests"]]
    (row,) = wa.theoretical_volumes(tests, [wa.ProducingTime("a", date.fromisoformat(case["month"]), case["days"])],
                                    between_tests=case["between_tests"], maximum_test_age_days=31)
    assert row.volume_stb == pytest.approx(case["volume_stb"], rel=REL)
    if case["uncertainty_stb"] is None:
        assert row.uncertainty_stb is None
    else:
        assert row.uncertainty_stb == pytest.approx(case["uncertainty_stb"], rel=REL)


def volumes(booked, uncertainty):
    return [wa.TheoreticalVolume(f"w{i}", JAN, 31, b, u, 1, 0) for i, (b, u) in enumerate(zip(booked, uncertainty))]


@pytest.mark.parametrize("case", CASES["allocation"], ids=lambda case: case["id"])
@pytest.mark.parametrize("method", ["proportional", "by_uncertainty"])
def test_allocation_cases(case, method):
    result = wa.allocate_total(volumes(case["theoretical"], case["uncertainty"]), total_stb=case["total_stb"],
                               method=method)
    assert [s.allocated_stb for s in result.shares] == pytest.approx(case[method], rel=REL)
    assert result.imbalance_stb == case["total_stb"] - sum(case["theoretical"])
    assert result.factor == pytest.approx(case["total_stb"] / sum(case["theoretical"]), rel=REL)


def test_by_uncertainty_is_weighted_least_squares():
    rng = random.Random(3)
    booked = [rng.uniform(100, 900) for _ in range(7)]
    error = [rng.uniform(20, 30) for _ in range(7)]
    total = 1.03 * sum(booked)
    # Minimise sum(((Q - B) / U) ** 2) with sum(Q) = total: the Lagrange system.
    system = np.zeros((8, 8))
    system[:7, :7] = np.diag(2 / np.square(error))
    system[:7, 7] = system[7, :7] = 1
    expected = np.linalg.solve(system, [*(2 * np.array(booked) / np.square(error)), total])[:7]
    result = wa.allocate_total(volumes(booked, error), total_stb=total, method="by_uncertainty")
    assert [s.allocated_stb for s in result.shares] == pytest.approx(expected, rel=1e-10)


@pytest.mark.parametrize("method", ["proportional", "by_uncertainty"])
def test_shares_add_to_the_total_exactly(method):
    booked = [Fraction(n, 7) for n in (10, 22, 31)]
    assert sum(_shares(booked, [Fraction(1, 3)] * 3, Fraction(1000, 11), method)) == Fraction(1000, 11)


def test_compare_with_reported():
    rows = volumes([100, 300, 0, 50], [5, 5, 1, None])
    booked = [wa.ReportedVolume("w0", JAN, 110), wa.ReportedVolume("w1", JAN, 320),
              wa.ReportedVolume("w2", JAN, 4), wa.ReportedVolume("other", JAN, 1)]
    result = wa.compare_with_reported(rows, booked, coverage_factor=2)
    assert [r.within_error for r in result] == [True, False, False, None]
    assert [r.ratio for r in result] == [1.1, pytest.approx(16 / 15), None, None]
    assert [r.difference_stb for r in result] == [10, 20, 4, None]


def test_call_and_serialization():
    made = wa.theoretical_volumes([wa.TestRate("a", JAN, 10, 0.1)], [wa.ProducingTime("a", JAN, 31)],
                                  between_tests="previous", maximum_test_age_days=31)
    assert loads(dumps(made)) == made
    total = wa.allocate_total(made, total_stb=320, method="proportional")
    assert loads(dumps(total)) == total
    compared = call("well_allocation.compare_with_reported", {"volumes": made,
                    "reported": [wa.ReportedVolume("a", JAN, 300)], "coverage_factor": 2})
    assert loads(dumps(compared)) == compared


ONE_TEST = [wa.TestRate("a", JAN, 10, 0.1)]
ONE_TIME = [wa.ProducingTime("a", JAN, 31)]


def theoretical(tests=ONE_TEST, times=ONE_TIME, between_tests="previous", age=31):
    return wa.theoretical_volumes(tests, times, between_tests=between_tests, maximum_test_age_days=age)


def allocate(booked=(100, 300), error=(10, 10), total=400, method="proportional"):
    return wa.allocate_total(volumes(booked, error), total_stb=total, method=method)


def rows(*values):
    return [wa.ReportedVolume("a", month, value) for month, value in zip(months(len(values)), values)]


@pytest.mark.parametrize("request_, status", [
    (lambda: theoretical(tests=[wa.TestRate("a", date(2024, 1, 2), 10, None)]), "no_prior_test"),
    (lambda: theoretical(tests=ONE_TEST + [wa.TestRate("a", JAN, 11, 0.1)]), "conflicting_tests"),
    (lambda: theoretical(age=29), "stale_test"),
])
def test_a_row_without_a_volume_says_why(request_, status):
    row, = request_()
    assert row.status == status and row.volume_stb is None and row.reason


def test_an_exactly_repeated_test_counts_once():
    assert theoretical(tests=ONE_TEST * 2) == theoretical()


@pytest.mark.parametrize("request_, code", [
    (lambda: theoretical(tests=[]), "insufficient_data"),
    (lambda: theoretical(tests=None), "invalid_observation"),
    (lambda: theoretical(tests=[1]), "invalid_observation"),
    (lambda: theoretical(tests=[wa.TestRate("", JAN, 10, None)]), "invalid_observation"),
    (lambda: theoretical(tests=[wa.TestRate("a", "2024-01-01", 10, None)]), "date_required"),
    (lambda: theoretical(tests=[wa.TestRate("a", JAN, -1, None)]), "invalid_value"),
    (lambda: theoretical(tests=[wa.TestRate("a", JAN, 1, math.nan)]), "invalid_value"),
    (lambda: theoretical(age=-1), "invalid_option"),
    (lambda: theoretical(between_tests="next"), "invalid_option"),
    (lambda: theoretical(times=[wa.ProducingTime("a", JAN, 31.5)]), "days_above_calendar"),
    (lambda: theoretical(times=[wa.ProducingTime("a", JAN, None)]), "invalid_value"),
    (lambda: theoretical(times=[wa.ProducingTime("a", date(2024, 1, 2), 3)]), "invalid_month"),
    (lambda: theoretical(times=ONE_TIME * 2), "duplicate_month"),
    (lambda: allocate(method="equal"), "invalid_option"),
    (lambda: allocate(total=-1), "invalid_value"),
    (lambda: allocate(booked=(0, 0)), "zero_theoretical_total"),
    (lambda: allocate(error=(0, 0), total=500, method="by_uncertainty"), "zero_uncertainty"),
    (lambda: allocate(error=(None, 1), method="by_uncertainty"), "missing_uncertainty"),
    (lambda: allocate(error=(100, 1), total=200, method="by_uncertainty"), "negative_allocation"),
    (lambda: wa.allocate_total([wa.TheoreticalVolume("a", m, 1, 1, None, 1, 0) for m in months(2)],
                               total_stb=2, method="proportional"), "month_mismatch"),
    (lambda: wa.compare_with_reported(volumes([1], [1]), rows(1), coverage_factor=0), "invalid_value"),
])
def test_rejections(request_, code):
    with pytest.raises(WellkitError) as error:
        request_()
    assert error.value.code == code


def test_zero_uncertainty_with_no_imbalance_keeps_the_volumes():
    result = allocate(error=(0, 0), method="by_uncertainty")
    assert [s.allocated_stb for s in result.shares] == [100, 300]


def test_relative_error_typed_as_a_percentage_is_refused():
    with pytest.raises(WellkitError) as error:
        theoretical(tests=[wa.TestRate("a", JAN, 100, 5)])
    assert (error.value.code, error.value.field) == ("invalid_value", "relative_error")


def test_one_stale_well_does_not_refuse_the_others():
    tests = [wa.TestRate("A", date(2025, 12, 20), 100, 0.05),
             wa.TestRate("B", date(2025, 1, 5), 100, 0.05)]
    times = [wa.ProducingTime(w, date(2026, 1, 1), 31) for w in "ABC"]
    rows = wa.theoretical_volumes(tests, times, between_tests="previous",
                                  maximum_test_age_days=90)
    assert [(r.well, r.status) for r in rows] == [
        ("A", "ok"), ("B", "stale_test"), ("C", "no_prior_test")]
    assert rows[0].volume_stb == pytest.approx(3100) and rows[1].volume_stb is None
    compared = wa.compare_with_reported(rows, [wa.ReportedVolume("B", date(2026, 1, 1), 5)],
                                        coverage_factor=2)
    assert compared[1].status == "stale_test" and compared[1].reported_stb == 5
    assert compared[1].difference_stb is None
    with pytest.raises(WellkitError) as error:
        wa.allocate_total(rows, total_stb=5000, method="proportional")
    assert error.value.code == "incomplete_volumes"


def test_rates_from_test_records():
    records = [PumpedWellTest(well="A", date=date(2026, 1, 1), oil_rate_stb_day=90,
                              water_rate_stb_day=10, diluent_rate_stb_day=40,
                              liquid_with_diluent_stb_day=140),
               PumpedWellTest(well="A", date=date(2026, 2, 1), valid=False),
               PumpedWellTest(well="A", date=date(2026, 3, 1))]
    rows = wa.test_rates(records, quantity="liquid_with_diluent", relative_error=0.05)
    assert [r.status for r in rows] == ["ok", "test_not_valid", "missing_value"]
    assert rows[0].rate == wa.TestRate("A", date(2026, 1, 1), 140, 0.05)
