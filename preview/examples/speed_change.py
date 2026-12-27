"""Intake pressure and rate of a progressing cavity pump well at a new speed.

Synthetic wells. This is a calculation with a margin, not a recommendation of a speed.
"""
from datetime import date, timedelta

from wellkit_preview import pcp

# Past tests of six wells, two speed changes each.
tests = []
for number in range(6):
    start = date(2026, 1, 5) + timedelta(days=number)
    for step, (speed, rate, pressure) in enumerate((
            (100, 120.0 + 5 * number, 420.0),
            (125, 141.0 + 6 * number, 355.0 + 6 * number),
            (150, 165.0 + 5 * number, 300.0 - 4 * number))):
        tests.append(pcp.DatedSpeedTest(
            well=f"W{number + 1}", date=start + timedelta(days=30 * step), speed_rpm=speed,
            liquid_without_diluent_stb_day=rate, intake_pressure_psia=pressure,
            volumetric_efficiency=0.65 - 0.03 * step, diluent_rate_stb_day=0,
            diluent_injection=None, pump=None))

pairs = pcp.pair_speed_changes(tuple(tests), max_days=60, min_speed_change_fraction=0.05)
calibration = pcp.calibrate_speed_change(pairs.changes)

answer = pcp.speed_change(
    pcp.SpeedTest(speed_rpm=110, liquid_without_diluent_stb_day=130, intake_pressure_psia=400,
                  volumetric_efficiency=0.62, diluent_rate_stb_day=30, diluent_injection="below_pump"),
    new_speed_rpm=140, calibration=calibration, intake_pressure_limit_psia=250)

print(f"past changes: {len(pairs.changes)}, excluded pairs: {len(pairs.excluded)}")
print(f"effective reservoir pressure: {answer.reservoir_pressure_psia:.0f} psia "
      f"({answer.reservoir_pressure_source})")
print(f"proportional rate: {answer.proportional_liquid_without_diluent_stb_day:.0f} STB/d, range "
      f"{answer.proportional_liquid_without_diluent_low_stb_day:.0f} to {answer.proportional_liquid_without_diluent_high_stb_day:.0f}")
print(f"coupled rate: {answer.coupled_liquid_without_diluent_stb_day:.0f} STB/d. {answer.coupled_rate_note}")
print(f"intake pressure: {answer.intake_pressure_psia:.0f} psia, range "
      f"{answer.intake_pressure_low_psia:.0f} to {answer.intake_pressure_high_psia:.0f}")
limit = answer.limit
print(f"limit {limit.intake_pressure_limit_psia:.0f} psia: {limit.statement} {limit.depends_on}, "
      f"range below it {limit.range_below_limit}; frequency in past changes "
      f"{limit.past_changes_below_limit} of {limit.past_changes_same_direction}")
