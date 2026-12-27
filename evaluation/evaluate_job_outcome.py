"""Check outcome.job_outcome on days through the installed package against its closed forms.

On a history that declines at the library's annual change, with an odd number of recent records, the
recent level is on that exponential, so the baseline, the gain and the volume are known exactly.
"""
from datetime import date, timedelta
from itertools import product
from math import exp, isclose

from wellkit import outcome

JOB = date(2025, 6, 1)
CHANGE = -0.08935584246798628


def check() -> int:
    cases = 0
    for q0, gain, up_after, review, field in product(
            (20.0, 800.0), (-10.0, 0.0, 35.0), (0.5, 1.0), (14, 90), (1.0, 0.75)):
        def base(k):
            return q0 * exp(CHANGE * k / 365.25)

        def well(after, uptime):
            return [outcome.JobRate(date=JOB + timedelta(k), oil_rate_stb_day=base(k), uptime_fraction=0.9)
                    for k in range(-121, 0)] + [
                outcome.JobRate(date=JOB + timedelta(k), oil_rate_stb_day=after(k), uptime_fraction=uptime)
                for k in range(1, review + 1)]

        cohort = None if field == 1.0 else {str(n): well(lambda k: field * base(k), 0.9) for n in range(5)}
        result = outcome.job_outcome(well(lambda k: base(k) + gain, up_after), job_date=JOB,
                                     as_of=JOB + timedelta(review), review_days=review, events=(),
                                     cohort=cohort)
        mean = field * sum(base(k) for k in range(1, review + 1)) / review
        real = sum((base(k) + gain) * up_after for k in range(1, review + 1))
        actual = sum(base(k) + gain for k in range(1, review + 1)) / review
        for got, expected in ((result.baseline_oil_rate_stb_day, mean),
                              (result.gain_oil_rate_stb_day, actual - mean),
                              (result.measured_gain_oil_bbl, real - mean * 0.9 * review)):
            assert isclose(got, expected, rel_tol=1e-9, abs_tol=1e-7), (got, expected)
        cases += 1
    return cases


if __name__ == "__main__":
    print(f"job outcome: {check()} closed-form cases agree")
