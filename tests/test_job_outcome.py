"""outcome.job_outcome against exact exponential histories and the public monthly forecast."""
from calendar import monthrange
from datetime import date, timedelta
from math import exp
import random

import pytest

from wellkit import WellkitError, decline, outcome, production

JOB = date(2025, 6, 1)
CHANGE = -0.08935584246798628      # annual change of established leases, specs/job-outcome.md


def base(day: date) -> float:
    return 100.0 * exp(CHANGE * (day - JOB).days / 365.25)


def history(*, gain=50.0, before=91, after=14, up_before=1.0, up_after=1.0):
    old = [outcome.JobRate(date=JOB - timedelta(k), oil_rate_stb_day=base(JOB - timedelta(k)),
                           uptime_fraction=up_before) for k in range(1, before + 1)]
    new = [outcome.JobRate(date=JOB + timedelta(k), oil_rate_stb_day=base(JOB + timedelta(k)) + gain,
                           uptime_fraction=up_after) for k in range(1, after + 1)]
    return old + new


def run(rows, **options):
    options = {"job_date": JOB, "as_of": JOB + timedelta(30), "review_days": 14, "events": ()} | options
    return outcome.job_outcome(rows, **options)


def mean_base(days=14):
    return sum(base(JOB + timedelta(k)) for k in range(1, days + 1)) / days


def test_gain_volume_and_downtime_are_separate():
    result = run(history(up_after=0.8))
    assert result.status == "known" and result.baseline_method == "level"
    assert result.baseline_oil_rate_stb_day == pytest.approx(mean_base())
    assert result.gain_oil_rate_stb_day == pytest.approx(50.0)
    assert result.measured_gain_from_rate_bbl == pytest.approx(50.0 * 14 * 0.8)
    assert result.measured_gain_from_uptime_bbl == pytest.approx(mean_base() * 14 * -0.2)
    real = sum((base(JOB + timedelta(k)) + 50) * 0.8 for k in range(1, 15))
    assert result.measured_gain_oil_bbl == pytest.approx(real - mean_base() * 14)
    assert (result.measured_days, result.unmeasured_days) == (14, 0)


NO_VERDICT = "no_verdict_no_range_passed_its_test"


@pytest.mark.parametrize("rows", [history(gain=1000.0), history(gain=-90.0), history(before=3)])
def test_no_verdict_and_no_cause_only_why(rows):
    result = run(rows)
    assert NO_VERDICT in result.diagnostics
    assert not hasattr(result, "reached_expected") and not hasattr(result, "attributable")


@pytest.mark.parametrize("day_four", [
    [],
    [outcome.JobRate(date=JOB + timedelta(4), oil_rate_stb_day=None, uptime_fraction=1.0)],
])
def test_an_unmeasured_day_is_neither_produced_nor_zero(day_four):
    rows = [row for row in history(after=8) if row.date != JOB + timedelta(4)] + day_four
    result = run(rows, review_days=8)
    assert (result.measured_days, result.unmeasured_days) == (7, 1)
    assert result.measured_gain_oil_bbl == pytest.approx(50.0 * 7)
    assert "window_has_unmeasured_days" in result.diagnostics


def test_a_day_fully_down_is_measured():
    down = outcome.JobRate(date=JOB + timedelta(4), oil_rate_stb_day=None, uptime_fraction=0.0)
    rows = [row for row in history(after=8) if row.date != down.date] + [down]
    result = run(rows, review_days=8)
    assert (result.measured_days, result.unmeasured_days) == (8, 0)
    real = sum(base(JOB + timedelta(k)) + 50 for k in range(1, 9) if k != 4)
    without_job = sum(base(JOB + timedelta(k)) for k in range(1, 9))
    assert result.measured_gain_oil_bbl == pytest.approx(real - without_job)


def test_months_report_the_part_of_the_window_without_a_whole_month():
    months = [date(2024 + m // 12, m % 12 + 1, 1) for m in range(16)]
    rows = [outcome.monthly_rate(month, oil_stb=3000.0, rate_basis="calendar_day") for month in months]
    result = outcome.job_outcome(rows, job_date=date(2025, 2, 10), as_of=date(2025, 5, 31), review_days=110,
                                 rate_basis="calendar_day", events=())
    assert (result.measured_days, result.unmeasured_days) == (61, 110 - 61)


@pytest.mark.parametrize("basis", ["producing_day", "calendar_day"])
def test_oil_with_no_producing_days_is_not_zero_time(basis):
    record = outcome.monthly_rate(date(2025, 4, 1), oil_stb=300.0, producing_days=0, rate_basis=basis)
    assert record.uptime_fraction is None


def test_records_after_as_of_are_dropped_before_they_are_checked():
    late = outcome.JobRate(date=JOB + timedelta(20), oil_rate_stb_day=1.0)
    month = outcome.monthly_rate(date(2025, 7, 1), oil_stb=1.0)
    as_of = JOB + timedelta(14)
    early = run(history(), as_of=as_of)
    later_event = outcome.JobEvent(date=JOB + timedelta(15), kind="later")
    again = run(history() + [late, late, month], as_of=as_of, events=(later_event,),
                cohort={"a": history() + [late, late]})
    assert again.gain_oil_rate_stb_day == early.gain_oil_rate_stb_day and again.other_events == ()


def neighbour(share: float):
    """A well that makes ``share`` of its own baseline after the date."""
    return [outcome.JobRate(date=row.date, oil_rate_stb_day=base(row.date) * (1 if row.date < JOB else share))
            for row in history()]


def test_five_neighbours_move_the_baseline_and_four_do_not():
    cohort = {name: neighbour(share) for name, share in zip("abcde", (0.7, 0.8, 0.8, 0.9, 3.0))}
    result = run(history(), cohort=cohort)
    assert (result.field_wells, result.field_ratio) == (5, pytest.approx(0.8))
    assert result.baseline_oil_rate_stb_day == pytest.approx(0.8 * mean_base())
    cohort.pop("e")
    few = run(history(), cohort=cohort)
    assert few.field_ratio is None and "too_few_field_wells" in few.diagnostics
    assert few.baseline_oil_rate_stb_day == pytest.approx(mean_base())


def test_months_take_the_recommended_forecast():
    months = [date(2024 + m // 12, m % 12 + 1, 1) for m in range(16)]
    rows = [outcome.monthly_rate(month, oil_stb=3000.0 - 60 * k, rate_basis="calendar_day")
            for k, month in enumerate(months)]
    job = date(2025, 2, 10)
    result = outcome.job_outcome(rows, job_date=job, as_of=date(2025, 5, 31), review_days=110,
                                 rate_basis="calendar_day", events=())
    volumes = [decline.MonthlyVolume(month, 3000.0 - 60 * k) for k, month in enumerate(months[:13])]
    forecast = production.forecast_monthly_with_fallback(volumes, as_of=date(2025, 1, 31), months=3).forecast
    window = forecast[1:]            # March and April; February holds the job
    expected = sum(row.volume_bbl for row in window) / sum(monthrange(2025, m)[1] for m in (3, 4))
    assert result.baseline_method == "forecast" and result.records_after == 2
    assert result.baseline_oil_rate_stb_day == pytest.approx(expected)
    assert result.measured_gain_from_uptime_bbl is None and "downtime_not_separated" in result.diagnostics
    assert result.measured_gain_oil_bbl == pytest.approx(result.gain_oil_rate_stb_day * 61)


def test_other_changes_are_named_and_unknown_is_said():
    change = outcome.JobEvent(date=JOB + timedelta(5), kind="speed change")
    old = outcome.JobEvent(date=JOB - timedelta(90), kind="old")
    open_ended = outcome.JobEvent(date=JOB - timedelta(20), kind="diluent")
    result = run(history(), events=(change, old, open_ended))
    assert [event.kind for event in result.other_events] == ["diluent", "speed change"]
    assert run(history(), events=()).other_events == ()
    unsaid = run(history(), events=None)
    assert unsaid.other_events is None and "event_list" in unsaid.missing
    assert "other changes are not known" in unsaid.reason


def test_missing_hours_leaves_the_volume_unknown_and_never_reads_zero():
    result = run(history(up_after=None))
    assert result.gain_oil_rate_stb_day == pytest.approx(50.0)
    assert result.measured_gain_oil_bbl is None and result.uptime_after is None
    assert "hours_on_after_job" in result.missing


@pytest.mark.parametrize("rows, options, code", [
    (history(before=3), {}, "oil_rates_before_job"),
    (history(before=12), {}, "longer_baseline"),
    (history(after=1), {}, "oil_rates_after_job"),
    (history(after=5), {}, "days_after_job"),
    (history(), {"as_of": JOB + timedelta(10)}, "review_window_end"),
])
def test_not_known_yet_says_what_is_missing(rows, options, code):
    result = run(rows, **options)
    assert result.status == "not_known_yet"
    assert code in result.missing and result.gain_oil_rate_stb_day is None
    assert result.reason.startswith("missing: ")


@pytest.mark.parametrize("last", [
    outcome.JobRate(date=JOB - timedelta(1), oil_rate_stb_day=0.0),
    outcome.JobRate(date=JOB - timedelta(1), oil_rate_stb_day=None, uptime_fraction=0.0),
])
def test_a_well_stopped_before_the_job(last):
    rows = [row for row in history() if row.date != last.date] + [last]
    result = run(rows)
    assert result.status == "not_known_yet" and "production_before_job" in result.missing


def test_monthly_rate_leaves_blanks_blank():
    record = outcome.monthly_rate(date(2025, 4, 1), oil_stb=300.0)
    assert record.oil_rate_stb_day is None and record.uptime_fraction is None
    known = outcome.monthly_rate(date(2025, 4, 1), oil_stb=300.0, water_stb=100.0, producing_days=20)
    assert (known.oil_rate_stb_day, known.liquid_rate_stb_day) == (15.0, 20.0)
    assert known.uptime_fraction == pytest.approx(2 / 3)


@pytest.mark.parametrize("change, code", [
    ({"review_days": 0}, "invalid_window"),
    ({"job_end_date": JOB - timedelta(1)}, "invalid_date"),
    ({"rate_basis": "month"}, "invalid_option"),
    ({"cohort": [1]}, "invalid_rates"),
    ({"cohort": {"a": [outcome.monthly_rate(date(2025, 1, 1), oil_stb=1.0)]}}, "invalid_rates"),
])
def test_refusals(change, code):
    with pytest.raises(WellkitError) as refused:
        run(history(), **change)
    assert refused.value.code == code


def test_two_records_of_a_date_are_refused():
    with pytest.raises(WellkitError) as refused:
        run(history() + history()[:1])
    assert refused.value.code == "conflicting_records"


def test_table_form_takes_the_other_wells_as_cohort_and_names_other_jobs():
    pl = pytest.importorskip("polars")
    from wellkit import field

    wells = {"A": history()} | {name: neighbour(0.8) for name in "bcdef"}
    tests = pl.DataFrame([{"well": well, "date": row.date, "oil_rate_stb_day": row.oil_rate_stb_day,
                           "uptime_fraction": 1.0} for well, rows in wells.items() for row in rows])
    jobs = pl.DataFrame({"well": ["A", "A", "Z"], "job_date": [JOB, JOB + timedelta(10), JOB]})
    answer = field.job_outcomes(jobs, tests=tests, as_of=JOB + timedelta(30), review_days=14)
    first, second, unknown = answer.rows.to_dicts()
    assert first["status"] == "value_without_range" and NO_VERDICT in first["notes"]
    assert "attributable" not in first and "reached_expected" not in first
    assert first["field_ratio"] == pytest.approx(0.8)
    assert first["gain_oil_rate_stb_day"] == pytest.approx(50.0 + 0.2 * mean_base())
    assert first["other_events"] == f"{JOB + timedelta(10)} job; other changes not known"
    assert second["status"] == "not_known_yet"
    assert unknown["status"] == "no_rates" and unknown["measured_gain_oil_bbl"] is None
    with pytest.raises(WellkitError):
        field.job_outcomes(jobs, as_of=JOB, review_days=14)


@pytest.mark.parametrize("later_job", [JOB + timedelta(10), JOB + timedelta(39)])
def test_table_without_events_never_says_the_changes_are_known(later_job):
    pl = pytest.importorskip("polars")
    from wellkit import field

    tests = pl.DataFrame([{"well": "A", "date": row.date, "oil_rate_stb_day": row.oil_rate_stb_day,
                           "uptime_fraction": 1.0} for row in history()])
    jobs = pl.DataFrame({"well": ["A", "A"], "job_date": [JOB, later_job]})
    row = field.job_outcomes(jobs, tests=tests, as_of=JOB + timedelta(45), review_days=14).rows.to_dicts()[0]
    assert "event_list" in row["missing"] and row["other_events"].endswith("other changes not known")
    none = pl.DataFrame(schema={"well": pl.String, "date": pl.Date, "kind": pl.String})
    row = field.job_outcomes(jobs.head(1), tests=tests, events=none, as_of=JOB + timedelta(45),
                             review_days=14).rows.to_dicts()[0]
    assert row["other_events"] == "none listed"


def test_table_rows_after_as_of_do_not_change_the_answer():
    pl = pytest.importorskip("polars")
    from wellkit import field

    wells = {"A": history()} | {name: neighbour(0.8) for name in "bcdef"}
    tests = pl.DataFrame([{"well": well, "date": row.date, "oil_rate_stb_day": row.oil_rate_stb_day,
                           "uptime_fraction": 1.0} for well, rows in wells.items() for row in rows])
    later = JOB + timedelta(60)
    jobs = pl.DataFrame({"well": ["A", "b"], "job_date": [JOB, later]})
    events = pl.DataFrame({"well": ["c"], "date": [later], "kind": ["later"]})
    row = field.job_outcomes(jobs, tests=tests, events=events, as_of=JOB + timedelta(30),
                             review_days=14).rows.to_dicts()[0]
    assert row["field_ratio"] == pytest.approx(0.8) and row["other_events"] == "none listed"


def test_no_stable_manual_points_at_a_removed_name():
    import re
    from pathlib import Path

    root = Path(__file__).parents[1]
    moved = re.compile(r"(?<!wellkit_preview\.)\bpcp\.(speed_change|calibrate_speed_change|pair_speed_changes|speed_test)\b")
    pages = [*(root / "docs/python-api").glob("*.md"), *(root / "specs").glob("*.md")]
    assert [page.name for page in pages if moved.search(page.read_text())] == []


def verifier_well(after):
    before = [outcome.JobRate(date=JOB - timedelta(7 * k), oil_rate_stb_day=100.0, uptime_fraction=1.0)
              for k in range(1, 7)]
    return before + [outcome.JobRate(date=JOB + timedelta(k), oil_rate_stb_day=q, uptime_fraction=u)
                     for k, q, u in after]


def level_base(k):
    """The baseline of six weekly tests of 100 STB/d, whose median day is 24.5 before the job."""
    return 100.0 * exp(CHANGE * (k + 24.5) / 365.25)


@pytest.mark.parametrize("blank", [[], [(4, None, None)]])
def test_two_spot_tests_are_summed_record_by_record(blank):
    result = run(verifier_well([(1, 120.0, 1.0), (8, 160.0, 0.5), *blank]), review_days=8)
    assert (result.measured_days, result.unmeasured_days) == (2, 6)
    assert result.measured_gain_oil_bbl == pytest.approx(200.0 - level_base(1) - level_base(8))
    assert result.measured_gain_oil_bbl == pytest.approx(1.41383, abs=5e-6)


@pytest.mark.parametrize("basis", ["producing_day", "calendar_day"])
@pytest.mark.parametrize("seed", range(40))
def test_volume_is_the_sum_over_measured_records(seed, basis):
    draw = random.Random(seed)
    after = [(1, draw.uniform(0, 300), 1.0), (30, draw.uniform(0, 300), draw.uniform(0.1, 1))]
    for k in draw.sample(range(2, 30), draw.randint(0, 28)):
        q, u = draw.uniform(0, 300), draw.uniform(0.05, 1)
        after.append(draw.choice([(k, q, u), (k, None, 0.0), (k, None, u), (k, q, None), (k, None, None)]))
    calendar = basis == "calendar_day"

    def measured(q, u):
        return q is not None if calendar else u == 0 or (q is not None and u is not None)

    counted = [(k, q or 0.0, u) for k, q, u in after if measured(q, u)]
    expected = sum((q - level_base(k)) if calendar else (q * u - level_base(k)) for k, q, u in counted)
    result = run(verifier_well(after), review_days=30, rate_basis=basis)
    assert (result.measured_days, result.unmeasured_days) == (len(counted), 30 - len(counted))
    assert result.measured_gain_oil_bbl == pytest.approx(expected, abs=1e-8)
    if not calendar:
        assert result.measured_gain_oil_bbl == pytest.approx(
            result.measured_gain_from_rate_bbl + result.measured_gain_from_uptime_bbl, abs=1e-8)
    # A record that is not measured changes the counts of days only, never the sum.
    only = run(verifier_well([row for row in after if measured(row[1], row[2])]), review_days=30,
               rate_basis=basis)
    assert only.measured_gain_oil_bbl == result.measured_gain_oil_bbl


def test_table_gives_no_row_to_a_job_after_as_of_and_counts_it():
    pl = pytest.importorskip("polars")
    from wellkit import field

    tests = pl.DataFrame([{"well": "A", "date": row.date, "oil_rate_stb_day": row.oil_rate_stb_day,
                           "uptime_fraction": 1.0} for row in history()])
    jobs = pl.DataFrame({"well": ["A", "A"], "job_date": [JOB, JOB + timedelta(39)]})
    answer = field.job_outcomes(jobs, tests=tests, as_of=JOB + timedelta(14), review_days=14)
    assert answer.rows["job_date"].to_list() == [JOB]
    assert answer.used["jobs_after_as_of_ignored"] == 1
    later = field.job_outcomes(jobs.tail(1), tests=tests, as_of=JOB, review_days=14)
    assert later.rows.height == 0 and later.used["jobs_after_as_of_ignored"] == 1 and str(later)


@pytest.mark.parametrize("name", ["job_outcome", "field.job_outcomes"])
def test_the_summary_says_what_the_volume_covers(name):
    from inspect import getdoc

    from wellkit import field

    function = field.job_outcomes if name.startswith("field") else outcome.job_outcome
    summary = " ".join(getdoc(function).split("\n\n")[0].split())
    assert "only the measured days" in summary and "its own day" in summary
    assert "not the total gain of the window" in summary


def partial_hours():
    before = [outcome.JobRate(date=JOB - timedelta(7 * k), oil_rate_stb_day=100.0,
                              uptime_fraction=0.5 if k == 1 else None) for k in range(1, 7)]
    return before + [outcome.JobRate(date=JOB + timedelta(k), oil_rate_stb_day=q, uptime_fraction=u)
                     for k, q, u in ((1, 120.0, 0.25), (4, 130.0, None), (8, 160.0, 0.75))]


@pytest.mark.parametrize("basis", ["producing_day", "calendar_day"])
def test_records_without_hours_are_counted_beside_the_mean(basis):
    result = run(partial_hours(), review_days=8, rate_basis=basis)
    assert (result.uptime_before, result.uptime_after) == (0.5, 0.5)
    assert (result.records_without_hours_before, result.records_without_hours_after) == (5, 1)
    assert result.status == "known" and result.measured_gain_oil_bbl is not None
    named = {"hours_on_before_job", "hours_on_after_job"} & set(result.missing)
    if basis == "producing_day":
        assert len(named) == 2
        assert "5 without them" in result.reason and "1 without them" in result.reason
    else:
        assert not named


def test_the_table_and_the_json_call_say_which_records_lack_hours():
    pl = pytest.importorskip("polars")
    from wellkit import call, field, to_dict

    rows = partial_hours()
    tests = pl.DataFrame([{"well": "A", "date": row.date, "oil_rate_stb_day": row.oil_rate_stb_day,
                           "uptime_fraction": row.uptime_fraction} for row in rows])
    row = field.job_outcomes(pl.DataFrame({"well": ["A"], "job_date": [JOB]}), tests=tests,
                             as_of=JOB + timedelta(30), review_days=8).rows.to_dicts()[0]
    assert (row["records_without_hours_before"], row["records_without_hours_after"]) == (5, 1)
    assert "hours_on_before_job" in row["missing"] and "hours_on_after_job" in row["missing"]
    assert "5 without them" in row["reason"] and "1 without them" in row["reason"]
    assert row["status"] == "value_without_range"

    reply = call("outcome.job_outcome", {
        "rates": [to_dict(item) for item in rows], "job_date": JOB.isoformat(),
        "as_of": (JOB + timedelta(30)).isoformat(), "review_days": 8, "events": []})
    data = reply["result"]["data"]
    assert (data["records_without_hours_before"], data["records_without_hours_after"]) == (5, 1)
    assert "1 without them" in data["reason"] and "hours_on_after_job" in str(data["missing"])


def _table_row(rates_of, **options):
    """The answer of ``field.job_outcomes`` for one well whose tests are ``history()``."""
    pl = pytest.importorskip("polars")
    from wellkit import field

    tests = pl.DataFrame([{"well": "A", "date": row.date, "uptime_fraction": 1.0, **rates_of(row)}
                          for row in history()], infer_schema_length=None)
    return field.job_outcomes(pl.DataFrame({"well": ["A"], "job_date": [JOB]}), tests=tests,
                              as_of=JOB + timedelta(30), review_days=14, **options).rows.to_dicts()[0]


def _without_oil(row):
    return {"water_rate_stb_day": 20.0,
            "liquid_without_diluent_stb_day": row.oil_rate_stb_day + 20.0}


def test_table_computes_blank_rates_only_when_asked():
    reported = _table_row(lambda row: {"oil_rate_stb_day": row.oil_rate_stb_day})
    blank = _table_row(_without_oil)
    assert blank["status"] == "rate_computable_not_reported"
    assert "compute_missing_rates=True" in blank["reason"] and "oil_rate_stb_day" in blank["reason"]
    assert blank["gain_oil_rate_stb_day"] is None
    computed = _table_row(_without_oil, compute_missing_rates=True)
    assert computed["status"] == "value_without_range"
    assert computed["gain_oil_rate_stb_day"] == pytest.approx(reported["gain_oil_rate_stb_day"])
    assert computed["computed"] == "oil_rate_stb_day" and reported["computed"] is None


def test_table_names_a_blank_rate_beside_a_gain_that_is_known_without_it():
    last = history()[-1].date
    row = _table_row(lambda row: _without_oil(row) if row.date == last
                     else {"oil_rate_stb_day": row.oil_rate_stb_day})
    assert row["status"] == "value_without_range" and row["gain_oil_rate_stb_day"] is not None
    assert f"the test of {last} does not report oil_rate_stb_day" in row["reason"]


@pytest.mark.parametrize("computing", [False, True])
def test_table_computes_the_liquid_only_when_asked(computing):
    row = _table_row(lambda row: {"oil_rate_stb_day": row.oil_rate_stb_day,
                                  "water_rate_stb_day": 20.0}, compute_missing_rates=computing)
    assert ("liquid_gain_not_known" in row["notes"]) is not computing


def test_table_takes_records_of_a_date_that_agree_in_the_rates_as_one():
    pl = pytest.importorskip("polars")
    from wellkit import field

    rows = [{"well": "A", "date": row.date, "oil_rate_stb_day": row.oil_rate_stb_day,
             "uptime_fraction": 1.0, "speed_rpm": 100.0} for row in history()]
    jobs = pl.DataFrame({"well": ["A"], "job_date": [JOB]})
    ask = lambda *more: field.job_outcomes(jobs, tests=pl.DataFrame([*rows, *more]),
                                           as_of=JOB + timedelta(30), review_days=14).rows.to_dicts()[0]
    assert ask({**rows[0], "speed_rpm": 120.0}) == ask()
    assert ask({**rows[0], "oil_rate_stb_day": 1.0})["status"] == "conflicting_tests"
