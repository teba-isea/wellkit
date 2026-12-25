"""Check 5AB against synthetic calendar arithmetic through the public API."""

from datetime import date

from wellkit import production_clock as clock


JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG, SEP, OCT = (
    date(2024, month, 1) for month in range(1, 11)
)


def reports():
    return (
        clock.MonthlyReport(JAN, FEB, FEB, 1200, 10),
        clock.MonthlyReport(FEB, MAR, MAR, None, 15),
        clock.MonthlyReport(MAR, APR, APR, 1200, 20),
        clock.MonthlyReport(APR, MAY, MAY, 0, 0),
        clock.MonthlyReport(MAY, JUN, JUN, 0, 10),
        clock.MonthlyReport(JUN, JUL, JUL, 450, 10),
        clock.MonthlyReport(JUL, AUG, AUG, None, 10),
        clock.MonthlyReport(AUG, SEP, OCT, 300, 10),
        clock.MonthlyReport(JAN, FEB, SEP, 9600, 10),
    )


def check_measured():
    rows = clock.prepare_monthly_history(reports(), start=JAN, cutoff=AUG)
    assert [row.calendar_days for row in rows] == [31, 29, 31, 30, 31, 30, 31]
    assert [row.volume for row in rows] == [1200, None, 1200, 0, 0, 450, None]
    assert [row.cumulative_active_days for row in rows] == [10, 25, 45, 45, 55, 65, 75]
    assert rows[3].closed and rows[3].measured_zero
    assert rows[4].measured_zero and not rows[4].closed


if __name__ == "__main__":
    check_measured()
    print("5U measured-history control passed.")
