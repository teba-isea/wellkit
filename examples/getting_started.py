"""From a field workbook to seven answers. All data is invented. Guide: docs/getting-started.md."""

# --- Step 0: a small invented workbook, kept the way many engineers keep it ---
import calendar
import io
from datetime import date, timedelta

import polars as pl

from wellkit import diluent, field, pcp, pump_choice, rods, tubing, viscosity

WELLS = [f"X-{n:02d}" for n in range(1, 13)]
TODAY = date(2025, 1, 10)


def comma(value):
    return str(value).replace(".", ",")


def sample_tests():
    lines = ["well;date;rpm;liquid_bpd;water_cut;diluent_bpd;intake_psig"]
    for i, well in enumerate(WELLS):
        for k in range(14):
            day = date(2023, 12, 3) + timedelta(days=30 * k + i)
            # Wells X-01 to X-03 lose pump efficiency in the second half of the year.
            worn = 1 - 0.035 * max(0, k - 7) * (i < 3)
            wobble = 1 + ((5 * i + 3 * k) % 7 - 3) / 100
            liquid = round((500 + 20 * i) * worn * wobble, 1)
            water = 0.10 + 0.01 * (i % 5) + 0.002 * ((i + k) % 3)
            if i % 4 == 0:  # some rows were typed in percent
                water = round(water * 100, 1)
            if (i, k) == (4, 13):  # one test was typed in m3/d instead of bbl/d
                liquid = round(liquid / 6.2898, 1)
            lines.append(f"{well};{day:%d/%m/%Y};{150 + 5 * (i % 3)};{comma(liquid)};{comma(round(water, 3))};"
                         f"{comma(100 + i)};{'' if k == 5 else 330 + 8 * i - 2 * k}")
    return "\n".join(lines)


# --- Step 1: a table with the standard column names ---
PUMP = 5.0  # bbl/d per rpm. From m3/d per 100 rpm: value / 100 * 6.2898

sheet = pl.read_csv(io.StringIO(sample_tests()), separator=";", decimal_comma=True)
tests = sheet.select(
    "well", date=pl.col("date").str.to_date("%d/%m/%Y"), speed_rpm="rpm",
    liquid_with_diluent_stb_day="liquid_bpd",  # measured at surface, diluent included
    water_cut=pl.when(pl.col("water_cut") > 1).then(pl.col("water_cut") / 100).otherwise("water_cut"),
    water_cut_basis=pl.lit("with_diluent"),  # the sheet's cut is of the whole stream
    diluent_rate_stb_day="diluent_bpd", diluent_injection=pl.lit("below_pump"),
    displacement_bbl_day_per_rpm=pl.lit(PUMP), intake_pressure_psi="intake_psig",
    pressure_basis=pl.lit("gauge"))

# --- Question 1: which tests can I trust? ---
checked = field.suspect_tests(tests, compute_missing_rates=True)
print(checked)

# You checked the field sheets. X-02 and X-03 are real: their pumps are wearing.
# The X-05 test, on the first row, was typed in the wrong unit. Leave it out: drop its row, as
# here, or keep it with valid=False, which no question takes a value from.
wrong = checked.rows.row(0, named=True)
tests = tests.filter((pl.col("well") != wrong["well"]) | (pl.col("date") != wrong["date"]))

# --- Question 2: what does each well make today, with a range? ---
print(field.rates_now(tests, as_of=TODAY, compute_missing_rates=True))

# --- Question 3: which wells lost most oil, and why? ---
# Tests are taken while the well runs, so they miss downtime. Give the producing days of each month.
running = pl.DataFrame([  # X-12 was closed 6 days in each of the last three months
    {"well": well, "month": date(2024, m, 1),
     "producing_days": float(calendar.monthrange(2024, m)[1] - (6 if well == "X-12" and m >= 10 else 0))}
    for well in WELLS for m in range(1, 13)])
print(field.rate_changes(tests, as_of=TODAY, monthly=running, compute_missing_rates=True))

# --- Question 4: does the rod string hold the torque? ---
one = tests.filter(pl.col("well") == "X-01").sort("date")
last = one.row(-1, named=True)
intake_psia = last["intake_pressure_psi"] + 14.7  # the sheet has gauge pressure
oil = last["liquid_with_diluent_stb_day"] * (1 - last["water_cut"]) - last["diluent_rate_stb_day"]
crude = viscosity.fit_temperature([  # your two laboratory points
    viscosity.ViscosityPoint(temperature_f=122, viscosity_cp=20000, density_lbm_ft3=61.6),
    viscosity.ViscosityPoint(temperature_f=176, viscosity_cp=2800, density_lbm_ft3=60.4)])
dead = viscosity.viscosity_at(crude, temperature_f=130, density_lbm_ft3=61.4, outside="refuse")
blend = diluent.blend_density(
    crude_api=8.5, diluent_api=47, fraction_basis="volume", volume_method="ideal",
    diluent_fraction=last["diluent_rate_stb_day"] / (last["diluent_rate_stb_day"] + oil))
mixed = diluent.blend_viscosity(
    temperature_f=130, crude_viscosity_cp=dead.viscosity_cp, diluent_viscosity_cp=1.0,
    crude_density_lbm_ft3=61.4, diluent_density_lbm_ft3=48.8,
    diluent_mass_fraction=blend.diluent_mass_fraction, rule="refutas")
sg = blend.blend_specific_gravity
grid = [tubing.FluidPoint(t, p, 1.0, sg * 62.37, mixed.viscosity_cp) for t in (110, 150) for p in (14.7, 6000)]
column = tubing.tubing_pressure(
    [tubing.Station(0, 0, 130), tubing.Station(3000, 2950, 130)],
    [tubing.TubingSection(3000, 2.992, 0.0018, 1.25)], grid,
    liquid_rate_stb_day=last["liquid_with_diluent_stb_day"], wellhead_pressure_psia=114.7, step_tolerance_psi=1)
load = pcp.pump_load(displacement_bbl_day_per_rpm=PUMP, intake_pressure_psia=intake_psia,
                     discharge_pressure_psia=column.bottom_pressure_psia)
string = [rods.RodSection(length_ft=3000, rod_diameter_in=1.25, tubing_inner_diameter_in=2.992,
                          viscosity_cp=mixed.viscosity_cp, fluid_specific_gravity=sg)]
torque = rods.rod_torque(string, hydraulic_torque_lbf_ft=load.hydraulic_torque_not_shaft_lbf_ft,
                         pump_friction_torque_lbf_ft=200,  # from your pump supplier
                         speed_rpm=last["speed_rpm"])
margin = rods.torque_margin(torque_lbf_ft=torque.surface_torque_lbf_ft,
                            torque_limit_lbf_ft=2000)  # your rod maker's value, with your safety factor
print(f"surface torque {torque.surface_torque_lbf_ft:.0f} lbf ft, {100 * margin.share_of_limit:.0f} % of the limit")

# --- Question 5: how much diluent does each well need? ---
print(field.diluent_need(tests, as_of=TODAY, target_api=16, crude_api=8.5, diluent_api=47,
                         compute_missing_rates=True))

# --- Question 6: how much oil in 6 and 12 months, with a range? ---
monthly = []
for i, well in enumerate(WELLS):
    for k in range(48):
        year, month = 2021 + k // 12, k % 12 + 1
        rate = (300 + 12 * i) * 0.99**k * (1 + ((7 * i + 3 * k) % 9 - 4) / 40)
        monthly.append({"well": well, "month": date(year, month, 1),
                        "oil_stb": float(round(rate * calendar.monthrange(year, month)[1]))})
print(field.forecast(pl.DataFrame(monthly), as_of=TODAY))

# --- Question 7: which of my three pumps fits? ---
catalogue = {"small": (60, 1800, 350, 1100), "medium": (120, 1800, 300, 2000), "large": (200, 1500, 250, 2400)}
options = tuple(pump_choice.PumpOption(
    name, displacement_bbl_day_per_rpm=m3 / 100 * 6.2898, rated_differential_pressure_psi=psi,
    maximum_speed_rpm=rpm, torque_limit_lbf_ft=limit) for name, (m3, psi, rpm, limit) in catalogue.items())
efficiency = one["liquid_with_diluent_stb_day"] / (PUMP * one["speed_rpm"])
choice = pump_choice.check_pumps(
    options, intake_rate_with_diluent_bbl_day=600, intake_pressure_psia=intake_psia,
    discharge_pressure_psia=column.bottom_pressure_psia, efficiency_range=(efficiency.min(), efficiency.max()),
    friction_share_of_rated_torque=0.15)
for fit in choice.pumps:
    print(f"{fit.name}: {fit.speed_low_rpm:.0f} to {fit.speed_high_rpm:.0f} rpm; broken {fit.violates}; "
          f"partly broken {fit.violates_in_part}; unknown {fit.unknown}")
