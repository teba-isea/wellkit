"""How much is a pumped well producing now, and is it time to test it again? Synthetic data."""

import random
from datetime import date, timedelta

from wellkit import last_test, pumped_test

START = date(2025, 1, 1)


def history(rng, rate):
    """Twelve tests, 10 to 60 days apart, of a well whose rate wanders and whose speed changes."""
    day, speed, rows = START, 120.0, []
    for _ in range(12):
        rows.append(pumped_test.PumpedWellTest(date=day, speed_rpm=speed,
                                       liquid_without_diluent_stb_day=rate * speed / 120))
        gap = rng.randint(10, 60)
        day += timedelta(gap)
        rate *= 2.718281828 ** rng.gauss(0, 0.015 * gap ** 0.5)
        speed = rng.choice((speed, speed, speed, 100.0, 140.0))
    return rows


rng = random.Random(5)
wells = {f"well-{i:02d}": history(rng, rng.uniform(100, 600)) for i in range(20)}
misses = last_test.learn_misses(wells, quantity="liquid_without_diluent", age_limits_days=(20, 40, 60))

name, tests = "well-00", wells["well-00"]
today = tests[-1].date + timedelta(25)
now = last_test.rate_now(tests, misses=misses, well=name, as_of=today, speed_rpm=130, level=0.8)
print(f"{name}: {now.value:.0f} STB/d, 80 % range {now.low:.0f} to {now.high:.0f} "
      f"(test {now.age_days} days old, {now.past_misses} past misses from {now.past_wells} wells)")

plan = last_test.next_test_due(tests, misses=misses, well=name, as_of=today,
                               max_relative_width=0.2, level=0.8)
for item in plan.ranges:
    print(f"  {item.from_days:3d} to {item.to_days:3d} days: range {item.relative_width:.0%} wide")
print("Range wider than 20 % from:", plan.due_date or plan.diagnostics)

new = pumped_test.PumpedWellTest(date=today, speed_rpm=130, liquid_without_diluent_stb_day=now.value * 0.6)
seen = last_test.compare_new_test(tests, new, misses=misses, well=name, level=0.8)
print(f"A test of {seen.observed:.0f} STB/d: p = {seen.p_value:.2f}, "
      f"outside the range: {seen.outside_range}. Test again before discarding it.")
