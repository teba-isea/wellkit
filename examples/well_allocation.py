"""Well tests against booked monthly volumes, for four synthetic wells."""

from datetime import date

from wellkit import well_allocation as wa
MONTHS = [date(2025, month, 1) for month in range(1, 13)]
TOTALS = [21000, 19500, 23000, 18000, 22500, 17500, 24000, 20500, 16500, 21500, 19000, 23500]
FACTORS = {"w1": 0.1, "w2": 0.2, "w3": 0.3, "w4": 0.4}


def main():
    booked = [wa.ReportedVolume(w, m, round(f * total)) for w, f in FACTORS.items() for m, total in zip(MONTHS, TOTALS)]
    tests = [wa.TestRate(w, MONTHS[0], q, 0.1) for w, q in zip(FACTORS, (60, 150, 170, 260))]
    times = [wa.ProducingTime(w, MONTHS[0], 30) for w in FACTORS]
    implied = wa.theoretical_volumes(tests, times, between_tests="previous", maximum_test_age_days=45)
    for row in wa.compare_with_reported(implied, booked, coverage_factor=2):
        print(f"{row.well}: tests imply {row.theoretical_stb:,.0f} stb, booked {row.reported_stb:,.0f}, "
              f"ratio {row.ratio:.2f}, within error {row.within_error}")
    # A measured total of the month, shared two ways.
    for method in ("proportional", "by_uncertainty"):
        result = wa.allocate_total(implied, total_stb=TOTALS[0], method=method)
        print(method, ", ".join(f"{share.well} {share.allocated_stb:,.0f}" for share in result.shares))


main()
