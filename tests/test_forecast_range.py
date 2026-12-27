import json
from calendar import monthrange
from datetime import date
from pathlib import Path

import pytest

from wellkit import WellkitError, call, dumps, forecast_range, loads, production, to_dict

ROOT = Path(__file__).resolve().parents[1]
CASE = json.loads((ROOT / "specs/cases/forecast-range.json").read_text())["range_cases"][0]
AS_OF = date.fromisoformat(CASE["as_of"])
SIZE = CASE["forecast_bbl"]
from wellkit.decline import MonthlyVolume


def end(year, month):
    return date(year, month, monthrange(year, month)[1])


def forecast(total=SIZE, *, as_of=AS_OF, months=6, weight=0.25, diagnostics=()):
    rows = tuple(production.ScenarioVolume(end(as_of.year, as_of.month + j), total / months)
                 for j in range(1, months + 1))
    return production.ActivityForecast(as_of, rows, rows, rows, (1.0,) * months, 100.0, 0.03, 0.15,
                                       weight, weight, diagnostics)


def records():
    return [production.PastActivityForecast(well, SIZE, SIZE, observed, date.fromisoformat(issued),
                                            date.fromisoformat(last))
            for well, observed, issued, last in CASE["records"]]


def ranges(past=None, forecasts=None):
    return forecast_range.monthly_forecast_ranges(
        records() if past is None else past,
        {well: forecast() for well in CASE["wells"]} if forecasts is None else forecasts)


def test_hand_case():
    result, expected = ranges(), CASE["expected"]
    assert [row.well for row in result.wells] == sorted(CASE["wells"])
    for row in result.wells:
        assert (row.forecast_bbl, row.lower_bbl, row.upper_bbl) == pytest.approx(
            (SIZE, expected["lower_bbl"], expected["upper_bbl"]), rel=1e-12)
    for name in ("dependence", "total_lower_bbl", "total_upper_bbl"):
        assert getattr(result, name) == pytest.approx(expected[name], rel=1e-9)
    for name in ("cases", "past_wells", "cutoffs", "periods"):
        assert getattr(result, name) == expected[name]
    assert (result.months, result.as_of, result.total_centre_bbl) == (6, AS_OF, 2 * SIZE)
    assert result.counted_cases == 30
    assert (result.past_coverage, result.past_coverage_cases) == (None, 0)
    assert result.diagnostics == ("fewer_than_four_periods", "wells_without_past", "centre_by_default")
    assert result.past_coverage_by_phase == (None, None, None)
    assert result.centre == "activity_forecast"


def test_one_well_is_the_library_interval_and_its_own_total():
    result = ranges(forecasts={"w0": forecast(3_000.0)})
    calibration = [production.VolumeCalibration(SIZE, row.observed_bbl, SIZE**0.65) for row in records()]
    interval = production.volume_prediction_interval(calibration, forecast_bbl=3_000.0,
                                                     scale_bbl=3_000.0**0.65, coverage=0.8)
    well = result.wells[0]
    assert (well.lower_bbl, well.upper_bbl) == pytest.approx((interval.lower_bbl, interval.upper_bbl), rel=1e-9)
    assert (result.total_lower_bbl, result.total_upper_bbl) == pytest.approx((well.lower_bbl, well.upper_bbl), rel=1e-12)


def monthly(misses_of):
    """Records of 12 wells at quarter ends; ``misses_of(well, quarter)`` is observed over forecast."""
    out = []
    for q in range(12):
        year, month = 2021 + q // 4, 3 * (q % 4) + 3
        last_year, last_month = year + (month + 3 - 1) // 12, (month + 3 - 1) % 12 + 1
        out += [production.PastActivityForecast(f"w{w}", 1000.0, 1000.0, 1000.0 * misses_of(w, q),
                                                end(year, month), date(last_year, last_month, 1))
                for w in range(12)]
    return out


def checked(past):
    return forecast_range.monthly_forecast_ranges(
        past, {f"w{w}": forecast(1000.0, as_of=date(2024, 6, 30), months=3) for w in range(12)})


def test_wells_that_miss_together_add_their_limits():
    result = checked(monthly(lambda w, q: 0.5 + 0.1 * q))
    assert result.dependence == pytest.approx(1.0)
    assert result.total_lower_bbl == pytest.approx(sum(row.lower_bbl for row in result.wells))
    assert result.total_upper_bbl == pytest.approx(sum(row.upper_bbl for row in result.wells))


def test_wells_that_miss_apart_give_a_narrower_total_than_the_sum():
    result = checked(monthly(lambda w, q: 0.5 + ((5 * w + q) % 12) / 11))
    assert result.dependence == 0.25
    assert result.total_lower_bbl > sum(row.lower_bbl for row in result.wells)
    assert result.total_upper_bbl < sum(row.upper_bbl for row in result.wells)


def test_past_coverage_applies_the_rule_with_what_had_ended():
    steady = checked(monthly(lambda w, q: 0.5 + ((5 * w + q) % 11) / 10))
    assert steady.past_coverage_cases > 0 and 0.7 <= steady.past_coverage <= 0.9
    assert "past_coverage_outside_70_90" not in steady.diagnostics
    broken = checked(monthly(lambda w, q: 0.5 + 0.1 * q))
    assert broken.past_coverage < 0.7 and "past_coverage_outside_70_90" in broken.diagnostics


def test_past_coverage_ignores_targets_not_ended_at_the_issue_date():
    base = monthly(lambda w, q: 0.5 + ((5 * w + q) % 11) / 10)
    last_date = max(row.issued for row in base)
    changed = [row if row.issued != last_date else production.PastActivityForecast(
        row.well, row.curve_bbl, row.path_bbl, 0.0, row.issued, row.last_target_month) for row in base]
    before, after = checked(base), checked(changed)
    hits = lambda result: round(result.past_coverage * result.past_coverage_cases)
    # Only the 12 forecasts of the last date may change their verdict.
    assert before.past_coverage_cases == after.past_coverage_cases
    assert abs(hits(before) - hits(after)) <= 12


def test_the_back_forecast_records_are_accepted():
    from wellkit import decline

    def history(k):
        rows = []
        for i in range(48):
            year, month = 2021 + i // 12, i % 12 + 1
            rate = (100 + 20 * k) * 0.98**i * (1 + ((7 * i + 3 * k) % 9 - 4) / 40)
            rows.append(decline.MonthlyVolume(date(year, month, 1), rate * monthrange(year, month)[1]))
        return rows

    wells = {f"w{k}": history(k) for k in range(10)}
    as_of = date(2024, 12, 31)
    past = production.back_forecast_activity(wells, as_of=as_of, months=6)
    now = {name: production.forecast_monthly_with_activity(rows, as_of=as_of, months=12)
           for name, rows in wells.items()}
    result = forecast_range.monthly_forecast_ranges(past.records, now)
    assert result.months == 6 and len(result.wells) == 10
    for row in result.wells:
        assert row.forecast_bbl == pytest.approx(sum(m.volume_bbl for m in now[row.well].forecast[:6]))
        assert 0 <= row.lower_bbl <= row.upper_bbl
    assert loads(dumps(result)) == result
    reply = call("forecast_range.monthly_forecast_ranges",
                 {"past": [to_dict(r) for r in past.records],
                  "forecasts": {name: to_dict(value) for name, value in now.items()}})
    assert reply["ok"], reply


def replaced(**changes):
    base = records()
    first = base[0]
    fields = {name: getattr(first, name) for name in
              ("well", "curve_bbl", "path_bbl", "observed_bbl", "issued", "last_target_month")}
    return [production.PastActivityForecast(**fields | changes), *base[1:]]


@pytest.mark.parametrize("past, forecasts, code", [
    (lambda: records()[:29], None, "insufficient_data"),
    (lambda: [r for r in records() if r.well != "w9"] + records()[:0], None, "insufficient_data"),
    (lambda: records() + records()[:1], None, "invalid_observation"),
    (lambda: replaced(last_target_month=date(2023, 3, 1)), None, "invalid_horizon"),
    (lambda: replaced(issued=date(2024, 1, 31), last_target_month=date(2024, 7, 1)), None, "invalid_date"),
    (lambda: replaced(curve_bbl=0, path_bbl=0), None, "numeric_range"),
    (lambda: ["x"] * 30, None, "invalid_observation"),
    (None, {}, "invalid_observation"),
    (None, {"": forecast()}, "invalid_well"),
    (None, {"a": "x"}, "invalid_observation"),
    (None, {"a": forecast(), "b": forecast(as_of=date(2024, 5, 31))}, "invalid_date"),
    (None, {"a": forecast(), "b": forecast(weight=0.5)}, "invalid_weight"),
    (None, {"a": forecast(diagnostics=("last_report_zero",))}, "invalid_observation"),
    (None, {"a": forecast(months=3)}, "invalid_horizon"),
    (None, {"a": forecast(0.0)}, "invalid_volume"),
])
def test_refusals(past, forecasts, code):
    with pytest.raises(WellkitError) as error:
        ranges(past and past(), forecasts)
    assert error.value.code == code


def test_cutoffs_of_one_period_are_refused():
    same = [production.PastActivityForecast(f"w{i % 10}{i}", 10, 10, 9, date(2023, 12, 31), date(2024, 6, 1))
            for i in range(30)]
    with pytest.raises(WellkitError) as error:
        ranges(same)
    assert error.value.code == "insufficient_data"


def with_last_rate(rate_bbl):
    """A three-month forecast of 1000 bbl whose last rate gives ``rate_bbl`` in three months."""
    base = forecast(1000.0, as_of=date(2024, 6, 30), months=3)
    days = sum(row.month_end.day for row in base.forecast)
    fields = {name: getattr(base, name) for name in base.__dataclass_fields__
              if name not in ("volume_unit", "volume_basis", "last_rate_bbl_day")}
    return production.ActivityForecast(**fields, last_rate_bbl_day=(rate_bbl - 250.0) / 0.75 / days)


@pytest.mark.parametrize("follows", ["activity_forecast", "last_rate_mix"])
def test_the_centre_with_the_lower_past_score_is_chosen(follows):
    # One leg is exact and the other is wrong by a factor that changes from record to record.
    # The path is 1000 in every record.
    past = []
    for i, r in enumerate(monthly(lambda w, q: 1.0)):
        guide, other = 800.0 + 100 * (i % 7), 300.0 + 400 * ((i * 5) % 9)
        curve, last = (guide, other) if follows == "activity_forecast" else (other, guide)
        past.append(production.PastActivityForecast(r.well, curve, r.path_bbl, 0.75 * guide + 250.0,
                                                    r.issued, r.last_target_month, last))
    result = forecast_range.monthly_forecast_ranges(past, {f"w{w}": with_last_rate(400.0) for w in range(12)})
    assert result.centre == follows
    well = result.wells[0]
    assert well.forecast_bbl == pytest.approx(1000.0)
    assert well.centre_bbl == pytest.approx(400.0 if follows == "last_rate_mix" else 1000.0)
    assert well.lower_bbl == pytest.approx(well.centre_bbl) == pytest.approx(well.upper_bbl)
    assert "centre_by_default" not in result.diagnostics


def test_without_the_last_rate_the_forecast_is_the_centre():
    result = checked(monthly(lambda w, q: 0.5 + ((5 * w + q) % 11) / 10))
    assert result.centre == "activity_forecast" and "centre_by_default" in result.diagnostics
    assert all(row.centre_bbl == row.forecast_bbl for row in result.wells)


def test_the_back_forecast_and_the_forecast_hold_the_same_last_rate():
    from wellkit import decline

    rows = [decline.MonthlyVolume(date(2022 + i // 12, i % 12 + 1, 1), 3000.0 - 40 * i) for i in range(36)]
    past = production.back_forecast_activity({"a": rows}, as_of=date(2024, 12, 31), months=6).records[-1]
    then = production.forecast_monthly_with_activity(rows[:30], as_of=past.issued, months=6)
    days = sum(row.month_end.day for row in then.forecast)
    assert past.issued == date(2024, 6, 30)
    assert then.last_rate_bbl_day == pytest.approx(rows[29].volume_bbl / 30)
    assert past.last_rate_bbl == pytest.approx(then.last_rate_bbl_day * days)


def two_legs():
    """Records in which the decline leg is exact and the last-rate leg is not; the path is 1000."""
    past = []
    for i, r in enumerate(monthly(lambda w, q: 1.0)):
        guide, other = 800.0 + 100 * (i % 7), 300.0 + 400 * ((i * 5) % 9)
        past.append(production.PastActivityForecast(r.well, guide, r.path_bbl, 0.75 * guide + 250.0,
                                                    r.issued, r.last_target_month, other))
    return past


NOW = {f"w{w}": with_last_rate(400.0) for w in range(12)}


@pytest.mark.parametrize("centre, value", [("activity_forecast", 1000.0), ("last_rate_mix", 400.0)])
def test_a_requested_centre_is_used_and_checked_on_its_own_past(centre, value):
    result = forecast_range.monthly_forecast_ranges(two_legs(), NOW, centre=centre)
    assert (result.centre, result.requested_centre) == (centre, centre)
    assert result.wells[0].centre_bbl == pytest.approx(value)
    assert "centre_by_default" not in result.diagnostics
    if centre == "activity_forecast":
        assert result.past_coverage == 1.0  # every miss of this leg is zero
    else:
        assert result.past_coverage < 1.0


def test_from_past_is_the_default():
    default = forecast_range.monthly_forecast_ranges(two_legs(), NOW)
    named = forecast_range.monthly_forecast_ranges(two_legs(), NOW, centre="from_past")
    assert default == named and default.requested_centre == "from_past"


def test_an_unknown_centre_is_refused():
    with pytest.raises(WellkitError) as error:
        forecast_range.monthly_forecast_ranges(two_legs(), NOW, centre="last_rate")
    assert error.value.code == "invalid_model" and error.value.field == "centre"


def test_a_zero_last_rate_leaves_from_past_with_the_forecast():
    past = two_legs()
    first = past[0]
    past[0] = production.PastActivityForecast(first.well, first.curve_bbl, 0.0, first.observed_bbl,
                                              first.issued, first.last_target_month, 0.0)
    result = forecast_range.monthly_forecast_ranges(past, NOW)
    assert result.centre == "activity_forecast" and "centre_by_default" in result.diagnostics
    with pytest.raises(WellkitError) as error:
        forecast_range.monthly_forecast_ranges(past, NOW, centre="last_rate_mix")
    assert error.value.code == "insufficient_data"


def changed_forecast(**changes):
    base = with_last_rate(400.0)
    fields = {name: getattr(base, name) for name in base.__dataclass_fields__
              if name not in ("volume_unit", "volume_basis")}
    return production.ActivityForecast(**fields | changes)


@pytest.mark.parametrize("changes, code", [
    ({"last_rate_bbl_day": -5.0}, "invalid_volume"),
    ({"last_rate_bbl_day": "x"}, "invalid_volume"),
    ({"activity_path": ()}, "invalid_horizon"),
    ({"activity_path": (production.ScenarioVolume(date(2025, 1, 31), 1.0),) * 3}, "invalid_month"),
    ({"forecast": (production.ScenarioVolume(date(2024, 7, 31), -1.0),) * 3}, "invalid_volume"),
])
def test_a_hand_built_forecast_is_checked(changes, code):
    with pytest.raises(WellkitError) as error:
        forecast_range.monthly_forecast_ranges(two_legs(), {"w0": changed_forecast(**changes)})
    assert error.value.code == code


def test_volumes_beyond_floating_point_are_refused_with_a_code():
    past = [production.PastActivityForecast(r.well, r.curve_bbl, r.path_bbl, 1e308, r.issued,
                                            r.last_target_month) for r in two_legs()]
    with pytest.raises(WellkitError) as error:
        forecast_range.monthly_forecast_ranges(past, NOW)
    assert error.value.code == "numeric_range"


def every_month(misses_of):
    """``monthly`` with each forecast repeated in the three months of its quarter."""
    out = []
    for row in monthly(misses_of):
        for back in (2, 1, 0):
            month = row.issued.month - back
            last_year, last_month = row.issued.year + (month + 2) // 12, (month + 2) % 12 + 1
            out.append(production.PastActivityForecast(
                row.well, row.curve_bbl, row.path_bbl, row.observed_bbl, end(row.issued.year, month),
                date(last_year, last_month, 1)))
    return out


def spread_misses(w, q):
    return 0.5 + ((5 * w + 7 * q) % 23) / 22


def test_overlapping_records_of_a_quarter_count_once():
    once, thrice = checked(monthly(spread_misses)), checked(every_month(spread_misses))
    assert (thrice.cases, thrice.counted_cases) == (3 * once.cases, once.counted_cases)
    for a, b in zip(once.wells, thrice.wells, strict=True):
        assert (a.lower_bbl, a.upper_bbl) == pytest.approx((b.lower_bbl, b.upper_bbl))
    ten = [production.PastActivityForecast(f"w{i // 3}", 10, 10, 9, end(2022 + i % 3, 3 - i % 3),
                                           date(2022 + i % 3, 9 - i % 3, 1)) for i in range(30)]
    same_quarter = [production.PastActivityForecast(f"w{w}", 10, 10, 9, end(2022, m), date(2022, m + 6, 1))
                    for w in range(10) for m in (1, 2, 3)]
    for past in (same_quarter,):
        with pytest.raises(WellkitError) as error:
            ranges(past)
        assert error.value.code == "insufficient_data" and len(ten) == 30


def test_past_coverage_is_split_by_the_phase_of_the_issue_month():
    once, thrice = checked(monthly(spread_misses)), checked(every_month(spread_misses))
    assert [share is None for share in once.past_coverage_by_phase] == [True, True, False]
    assert "past_coverage_one_phase" in once.diagnostics
    assert None not in thrice.past_coverage_by_phase and "past_coverage_one_phase" not in thrice.diagnostics
    assert min(thrice.past_coverage_by_phase) <= thrice.past_coverage <= max(thrice.past_coverage_by_phase)


def test_one_bad_phase_is_flagged_even_when_the_average_holds():
    past = every_month(spread_misses)
    worse = [row if row.issued.month % 3 != 1 or row.issued.year < 2022 else production.PastActivityForecast(
        row.well, row.curve_bbl, row.path_bbl, 3.0 * row.observed_bbl, row.issued, row.last_target_month)
        for row in past]
    result = checked(worse)
    assert result.past_coverage_by_phase[0] < 0.7 < result.past_coverage
    assert "past_coverage_outside_70_90" in result.diagnostics


def test_leaving_each_well_out_of_its_own_past():
    past = monthly(lambda w, q: 3.0 if w < 2 else 0.8 + ((w + q) % 9) / 20)
    now = {f"w{w}": forecast(1000.0, as_of=date(2024, 6, 30), months=3) for w in range(12)}
    kept = forecast_range.monthly_forecast_ranges(past, now)
    left = forecast_range.monthly_forecast_ranges(past, now, leave_own_out=True)
    assert left.wells[0].upper_bbl < kept.wells[0].upper_bbl  # w0 no longer learns its own misses
    assert (left.total_lower_bbl, left.total_upper_bbl) == (kept.total_lower_bbl, kept.total_upper_bbl)
    others = [row for row in past if row.well != "w0"]
    assert (left.wells[0].lower_bbl, left.wells[0].upper_bbl) == pytest.approx(
        (lambda w: (w.lower_bbl, w.upper_bbl))(
            forecast_range.monthly_forecast_ranges(others, {"w0": now["w0"]}).wells[0]))


def test_the_total_centre_is_the_sum_of_the_centres_used():
    result = forecast_range.monthly_forecast_ranges(two_legs(), NOW, centre="last_rate_mix")
    assert result.total_centre_bbl == pytest.approx(sum(row.centre_bbl for row in result.wells))
    assert result.total_centre_bbl != pytest.approx(sum(row.forecast_bbl for row in result.wells))


@pytest.mark.parametrize("step", (30_000, 100_000, 10**30))
def test_a_step_beyond_the_calendar_keeps_the_last_cutoff_only(step):
    rows = tuple(MonthlyVolume(date(2016 + i // 12, i % 12 + 1, 1), 100) for i in range(48))
    result = production.back_forecast_activity({"a": rows}, as_of=date(2019, 12, 31), months=6,
                                               step_months=step)
    assert [record.issued for record in result.records] == [date(2019, 6, 30)]


def test_back_forecasts_every_month_hold_those_every_third_month():
    from wellkit import decline

    rows = [decline.MonthlyVolume(date(2022 + i // 12, i % 12 + 1, 1), 3000.0 - 40 * i) for i in range(36)]
    options = {"as_of": date(2024, 12, 31), "months": 6}
    third = production.back_forecast_activity({"a": rows}, **options).records
    every = production.back_forecast_activity({"a": rows}, step_months=1, **options).records
    assert [r.issued.month for r in every[-4:]] == [3, 4, 5, 6]
    assert set(third) < set(every) and len(every) > 2 * len(third)
    horizons = production.back_forecast_horizons({"a": rows}, as_of=date(2024, 12, 31), horizons=(6,),
                                                 step_months=1)
    assert horizons[0].records == every
    for bad in (0, 1.5, True):
        with pytest.raises(WellkitError) as error:
            production.back_forecast_activity({"a": rows}, step_months=bad, **options)
        assert error.value.field == "step_months"
