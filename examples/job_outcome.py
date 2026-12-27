"""What was measured after a job: one well's daily tests before and after, with its field. Synthetic data."""

from datetime import date, timedelta

from wellkit import outcome

job = date(2025, 6, 1)


def tests(after: float, down: int | None = None) -> list:
    """90 days of a slowly declining well, then 14 days at ``after`` times what it was making."""
    return [outcome.JobRate(date=job + timedelta(k), oil_rate_stb_day=(100.0 - 0.02 * k) * (after if k > 0 else 1),
                            uptime_fraction=0.5 if k == down else 1.0)
            for k in range(-90, 15) if k]


result = outcome.job_outcome(
    tests(1.45, down=3), job_date=job, as_of=date(2025, 6, 20), review_days=14,
    events=[outcome.JobEvent(date=date(2025, 6, 8), kind="diluent rate change")],
    # Five wells without a job: the field as a whole made 5 % less over the same days.
    cohort={f"N{n}": tests(0.95) for n in range(5)})

print(f"{result.status}: {result.baseline_oil_rate_stb_day:.0f} STB/d without the job, "
      f"{result.actual_oil_rate_stb_day:.0f} real, gain {result.gain_oil_rate_stb_day:.0f} (no range)")
print(f"field ratio {result.field_ratio:.2f} from {result.field_wells} wells")
print(f"volume of {result.measured_days} measured days ({result.unmeasured_days} not measured): "
      f"{result.measured_gain_oil_bbl:.0f} bbl; rate {result.measured_gain_from_rate_bbl:.0f}, "
      f"downtime {result.measured_gain_from_uptime_bbl:.0f}")
print(f"other changes: {', '.join(event.kind for event in result.other_events)}; no verdict")
