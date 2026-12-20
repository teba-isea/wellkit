"""Independent synthetic controls for the installed public production API."""

import json
from datetime import date
from fractions import Fraction
from math import copysign
from pathlib import Path

from wellkit import WellkitError, decline, production


def controls_for(defaults, case):
    controls = defaults | case.get("controls", {})
    for field in ("as_of", "start"):
        if controls[field] is not None:
            controls[field] = date.fromisoformat(controls[field])
    return controls


def wrappers_for(case):
    return [
        production.AvailabilityVolume(
            decline.MonthlyVolume(date.fromisoformat(month), volume, complete), hours
        )
        for month, volume, complete, hours in case["history"]
    ]


def audit_case(defaults, fields, case):
    controls = controls_for(defaults, case)
    wrappers = wrappers_for(case)
    try:
        report = production.audit_monthly_history(iter(wrappers), **controls)
    except WellkitError as exc:
        actual = [exc.code, exc.field, (exc.context or {}).get("index")]
        assert actual == case.get("error"), (actual, case.get("error"))
        return
    assert "error" not in case, case.get("error")
    assert report.as_of == controls["as_of"]
    assert report.requested_start == controls["start"]
    assert report.effective_start == date.fromisoformat(case["rows"][0][0])
    assert (report.volume_basis, report.volume_unit, report.rate_unit) == (
        "surface", "bbl", "bbl/d"
    )
    assert [report.leading_missing, report.internal_missing, report.trailing_missing] == case["counts"]
    assert report.months_since_last_observation == case["counts"][2]
    assert report.review_required is case["review"]
    assert [month.isoformat() for month in report.excluded_before] == case.get("before", [])
    assert [month.isoformat() for month in report.excluded_after] == case.get("after", [])
    original = next(
        wrapper.observation for wrapper in wrappers
        if wrapper.observation.month.isoformat() == case["last"]
    )
    assert report.last_observed == original
    assert report == production.audit_monthly_history(reversed(wrappers), **controls)
    for row, expected in zip(report.rows, case["rows"], strict=True):
        actual = [getattr(row, field) for field in fields]
        actual[0] = row.month.isoformat()
        actual[-1] = list(row.review_reasons)
        assert actual == expected, (actual, expected)
        if row.measured_zero:
            assert copysign(1, row.volume_bbl) == copysign(1, expected[2])
    if "april_bbl" in case:
        reference = production.persist_monthly(
            (wrapper.observation for wrapper in wrappers),
            as_of=controls["as_of"], start=controls["start"], months=1,
        )
        assert reference.last_observed == report.last_observed
        assert reference.months_since_last_observation == report.months_since_last_observation
        assert reference.rows[0].persistence_bbl == case["april_bbl"]


def balance_case(defaults, case):
    report = production.audit_monthly_history(wrappers_for(case), **controls_for(defaults, case))
    observed, calendar_rebuilt, active_total, active_rebuilt = (Fraction(0),) * 4
    for month in report.rows:
        if month.volume_bbl is None:
            continue
        volume = Fraction(month.volume_bbl)
        observed += volume
        calendar_rebuilt += Fraction(month.calendar_rate_bbl_day) * month.calendar_days
        if month.producing_rate_bbl_day is not None:
            active_total += volume
            active_rebuilt += Fraction(month.producing_rate_bbl_day) * Fraction(month.on_stream_hours) / 24
    # Rates in this case are ordinary binary64 values. Summing in exact
    # arithmetic isolates the single rounding error on each rate.
    assert observed > 0 and active_total > 0
    assert abs(calendar_rebuilt - observed) / observed <= Fraction(1, 2**53)
    assert abs(active_rebuilt - active_total) / active_total <= Fraction(1, 2**53)


def check_persistence(volume, source_days, row, target_days):
    exact = Fraction(volume) * target_days / source_days
    assert row.month_end.day == target_days
    assert row.persistence_bbl == volume * (target_days / source_days)
    assert abs(Fraction(row.persistence_bbl) - exact) / exact <= Fraction(3, 2**53)


def check(name, action, *args):
    try:
        action(*args)
    except Exception as exc:
        return {"id": name, "passed": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"id": name, "passed": True}


def checks():
    fixture = json.loads(Path(__file__).with_name("monthly_history_audit.json").read_text(encoding="utf-8"))
    for case in fixture["cases"]:
        yield check(case["id"], audit_case, fixture["defaults"], fixture["row_fields"], case)
    balance = next(case for case in fixture["cases"] if case["id"] == "single-rounding-and-balance")
    yield check("volume-balance", balance_case, fixture["defaults"], balance)

    # Keep the legacy two-rounding check distinct from the one-rounding audit.
    sources = ((2020, 2, 29), (2020, 3, 31), (2020, 4, 30), (2021, 2, 28))
    targets = ((0, 31), (1, 29), (3, 30), (13, 28))
    for year, month, source_days in sources:
        for volume in (0.1, 1.0, 10.0, 120.0, 310.0, 1e6):
            history = [decline.MonthlyVolume(date(year, month, 1), volume)]
            reference = production.persist_monthly(history, as_of=date(2023, 12, 31), months=14)
            for index, target_days in targets:
                yield check(
                    f"legacy.persistence.{source_days}.{volume}.{target_days}", check_persistence,
                    volume, source_days, reference.rows[index], target_days,
                )


if __name__ == "__main__":
    results = list(checks())
    passed = all(result["passed"] for result in results)
    print(json.dumps({"protocol": "monthly-history-audit-v1", "passed": passed, "checks": results}))
    raise SystemExit(0 if passed else 1)
