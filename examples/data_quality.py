"""Review a synthetic well: wrong values apart from events, and a line that ignores them."""
from datetime import date, timedelta

from wellkit import quality, pumped_test

start = date(2025, 1, 6)
# Weekly total liquid, bbl/d. A speed increase at week 12, one shutdown,
# one test typed ten times too high and one that reads half of its neighbours.
rates = [210, 207, 209, 204, 206, 2030, 201, 203, 0, 199, 200, 197,
         262, 259, 260, 255, 257, 128, 252, 254, 249, 251, 247, 248]
series = [(start + timedelta(weeks=week), rate) for week, rate in enumerate(rates)]

review = quality.review_series(
    series, stopped_at_or_below=0, half_window_days=50, trend="line", scale="log",
    false_alarm_rate=0.01, slip_tolerance_decades=0.1,
    declared=[(start + timedelta(weeks=12), "speed 120 to 150 rpm")])

for row in review.rows:
    if not row.use:
        print(f"row {row.index:2d} {row.date} {row.value:6.0f}  not used: {', '.join(row.reasons)}")
for event in review.events:
    note = f" ({event.explained_by})" if event.explained_by else ""
    print(f"{event.date} {event.kind}{note}")
print(f"{len(review.used)} of {len(review.rows)} rows ready for a fit")

test = pumped_test.PumpedWellTest(oil_rate_stb_day=80, water_rate_stb_day=20, liquid_without_diluent_stb_day=100, diluent_rate_stb_day=40, liquid_with_diluent_stb_day=1400)
for flag in quality.check_tests([test], balance_tolerance=0.02).flags:
    print(f"{flag.code}: {flag.reason}")

speed = [100, 120, 140, 160, 180, 200, 220]
liquid = [150, 181, 209, 241, 100, 299, 331]
line = quality.fit_line(speed, liquid, method="ransac")
print(f"rate = {line.intercept:.1f} + {line.slope:.3f} rpm, from {len(line.inliers)} of 7 tests")
