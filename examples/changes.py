"""Which synthetic well lost most net crude between two tests, and on which factor.

The split is arithmetic (additive LMDI): it does not say why a factor changed. The diluent of
these wells joins above the pump, so the pumped liquid ("pumped_liquid") leaves it out and its own effect is 0.
"""
from datetime import date

from wellkit import changes

ERRORS = dict(displacement_bbl_day_per_rpm=0.03, speed_rpm=0.01, liquid_with_diluent_stb_day=0.03,
              water_fraction=0.05, diluent_rate_stb_day=0.02, uptime_fraction=0.02)


def test_of(day, speed, gross, water, diluent, uptime):
    return changes.RateState(
        date=day, displacement_bbl_day_per_rpm=2.0, speed_rpm=speed, liquid_with_diluent_stb_day=gross,
        water_fraction=water, diluent_rate_stb_day=diluent, diluent_injection="above_pump",
        uptime_fraction=uptime)


before, after = date(2026, 3, 1), date(2026, 6, 1)
wells = {
    "A": (test_of(before, 150, 240, 0.10, 40, 0.95), test_of(after, 150, 235, 0.30, 40, 0.95)),
    "B": (test_of(before, 120, 200, 0.05, 30, 0.90), test_of(after, 140, 190, 0.06, 30, 0.60)),
    "C": (test_of(before, 100, 150, 0.20, 25, 0.90), test_of(after, 110, 168, 0.19, 27, 0.92)),
}
explained = {name: changes.explain_change(*tests, relative_errors=ERRORS)
             for name, tests in wells.items()}
ranked = sorted(explained, key=lambda name: explained[name].change_stb_day)
for rank, name in enumerate(ranked, 1):
    result = explained[name]
    print(f"{rank}. well {name}: {result.change_stb_day:+6.1f} +- {result.error_stb_day:.1f} bbl/d "
          f"net ({result.before_net_stb_day:.1f} -> {result.after_net_stb_day:.1f})")
    water, downtime = (next(e for e in result.effects if e.cause == cause)
                       for cause in ("water", "downtime"))
    for part in (result.pumped_liquid, water, downtime):
        print(f"     {part.cause:13} {part.change_stb_day:+6.1f} +- {part.error_stb_day:.1f}")
