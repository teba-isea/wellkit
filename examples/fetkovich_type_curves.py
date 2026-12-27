"""Fetkovich type curves: print the plate and match a synthetic well."""
from datetime import date, timedelta
from math import exp, sin

from wellkit.decline import FetkovichReservoir, FetkovichStem, RatePoint, fit_fetkovich

print("Plate: q_Dd at t_Dd (r_e/r_w curves with b = 0, then depletion curves b at r_e/r_w = 100)")
times = (0.001, 0.01, 0.1, 0.3, 1, 3, 10)
print("curve      " + "".join(f"{t:>9g}" for t in times))
curves = [(f"R={ratio:g}", FetkovichStem(ratio)) for ratio in (10, 100, 1000, 10000)]
curves += [(f"b={b:g}", FetkovichStem(100, b)) for b in (0.3, 0.6, 1.0)]
for label, stem in curves:
    print(f"{label:11}" + "".join(f"{stem.rate_dd(t):9.3g}" for t in times))
print("Q_Dd, R=100" + "".join(f"{FetkovichStem(100).cumulative_dd(t):9.3g}" for t in times))

# A synthetic well: r_e/r_w = 100, q_i = 345 bbl/d, D_i = 0.0007 per day, about 2 % scatter.
start = date(2024, 1, 1)
truth = FetkovichStem(100)
days = sorted({int(round(1.16**i)) for i in range(58)})
points = [RatePoint(start + timedelta(day), 345 * truth.rate_dd(0.0007 * day) * exp(0.02 * sin(7 * day)))
          for day in days]
well = FetkovichReservoir(
    thickness_ft=100, porosity=0.2, viscosity_cp=1.0, total_compressibility_per_psi=20e-6,
    formation_volume_factor_rb_stb=1.5, initial_pressure_psia=4000, bottomhole_pressure_psia=1000,
    wellbore_radius_ft=0.25, water_saturation=0.2)
for title, rows in (("All the history", points), ("Only the first 100 days", [
        p for p in points if (p.at - start).days <= 100])):
    fit = fit_fetkovich(rows, origin=start, reservoir=well)
    print(f"\n{title}: {fit.status}, {fit.coverage}")
    for name in ("re_over_rw", "b", "rate_match_bbl_day", "time_match_days", "permeability_md",
                 "skin", "drainage_area_acres", "oil_in_place_stb"):
        found = getattr(fit, name)
        if found is None or found.value is None:
            limits = "" if found is None else f" (between {found.low:.4g} and {found.high:.4g})"
            print(f"  {name}: cannot be determined{limits}")
        else:
            print(f"  {name}: {found.value:.4g} ({found.low:.4g} to {found.high:.4g})")
