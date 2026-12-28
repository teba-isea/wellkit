# Rod torque and pump choice for one well

[Back to the README](../README.md) · [Getting started](getting-started.md)

For an engineer who sizes a progressing cavity pump (PCP). From one well test and two laboratory viscosities you get the discharge pressure, the torque at the surface and which pumps of your list can lift the rate.

All numbers are invented. The whole script is [pump_design.py](../examples/pump_design.py). `rods` and `pump_choice` are [experimental](status.md): no torque from this route has been checked against a measured one.

## What you need

| Input | Where it comes from |
| --- | --- |
| Rates, speed and intake pressure | Your last well test |
| Two crude viscosities at two temperatures | Laboratory |
| Pump constant, rated pressure, highest speed and torque limit | The pump maker's sheet |
| Pump friction torque | A bench test or your supplier. It has no default |
| Torque limit of the rods, with your safety factor | The rod maker |

```python
"""Rod torque and pump choice for one well, on invented data. Guide: docs/pump-design.md."""

# --- The well ---
from wellkit import diluent, pcp, pump_choice, rods, tubing, viscosity

PUMP = 5.0  # pump constant, bbl/d per rpm. From m3/d per 100 rpm: value / 100 * 6.2898
SPEED = 150  # rpm
OIL, WATER, DILUENT = 360, 62, 100  # stb/d, from the last well test
LIQUID = OIL + WATER + DILUENT
INTAKE = 304 + 14.7  # psia, from 304 psig
```

## 1. The liquid in the tubing

The two laboratory points give the crude viscosity at the temperature of the well, and the diluent then thins it.

```python
# --- Step 1: the liquid in the tubing ---
crude = viscosity.fit_temperature([  # two laboratory points of the crude
    viscosity.ViscosityPoint(temperature_f=122, viscosity_cp=20000, density_lbm_ft3=61.6),
    viscosity.ViscosityPoint(temperature_f=176, viscosity_cp=2800, density_lbm_ft3=60.4)])
dead = viscosity.viscosity_at(crude, temperature_f=130, density_lbm_ft3=61.4, outside="refuse")
blend = diluent.blend_density(crude_api=8.5, diluent_api=47, fraction_basis="volume", volume_method="ideal",
                              diluent_fraction=DILUENT / (DILUENT + OIL))
mixed = diluent.blend_viscosity(
    temperature_f=130, crude_viscosity_cp=dead.viscosity_cp, diluent_viscosity_cp=1.0,
    crude_density_lbm_ft3=61.4, diluent_density_lbm_ft3=48.8,
    diluent_mass_fraction=blend.diluent_mass_fraction, rule="refutas")
gravity = blend.blend_specific_gravity
print(f"crude {dead.viscosity_cp:.0f} cP, with diluent {mixed.viscosity_cp:.0f} cP")
```

```text
crude 14363 cP, with diluent 399 cP
```

**Measure the blend at pump temperature if you can.** The blend rule is an estimate, and the torque depends on it directly.

## 2. The pressure the pump works against

```python
# --- Step 2: the pressure the pump works against ---
grid = [tubing.FluidPoint(t, p, 1.0, gravity * 62.37, mixed.viscosity_cp) for t in (110, 150) for p in (14.7, 6000)]
column = tubing.tubing_pressure(
    [tubing.Station(0, 0, 130), tubing.Station(3000, 2950, 130)],  # measured depth, vertical depth, degF
    [tubing.TubingSection(3000, 2.992, 0.0018, 1.25)], grid,  # rods of 1.25 in inside 2.992 in
    liquid_rate_stb_day=LIQUID, wellhead_pressure_psia=114.7, step_tolerance_psi=1)
DISCHARGE = column.bottom_pressure_psia
print(f"discharge pressure {DISCHARGE:.0f} psia")
```

```text
discharge pressure 1674 psia
```

`tubing_pressure` refuses with `fluid_outside_grid` when the pressure grid is too small. The message names the points to add. This route is for liquid only: with gas in the tubing, use [`gas_liquid_pressure`](python-api/tubing.md).

## 3. Does the rod string hold the torque?

The surface torque is the torque to lift the liquid, plus the friction of the pump, plus the drag of the liquid on the rods.

```python
# --- Step 3: does the rod string hold the torque? ---
load = pcp.pump_load(displacement_bbl_day_per_rpm=PUMP, intake_pressure_psia=INTAKE,
                     discharge_pressure_psia=DISCHARGE)
string = [rods.RodSection(length_ft=3000, rod_diameter_in=1.25, tubing_inner_diameter_in=2.992,
                          viscosity_cp=mixed.viscosity_cp, fluid_specific_gravity=gravity)]
torque = rods.rod_torque(string, hydraulic_torque_lbf_ft=load.hydraulic_torque_not_shaft_lbf_ft,
                         pump_friction_torque_lbf_ft=200,  # from your pump supplier
                         speed_rpm=SPEED)
margin = rods.torque_margin(torque_lbf_ft=torque.surface_torque_lbf_ft,
                            torque_limit_lbf_ft=2000)  # from your rod maker, with your safety factor
print(f"surface torque {torque.surface_torque_lbf_ft:.0f} lbf ft, {100 * margin.share_of_limit:.0f} % of the limit")
```

```text
surface torque 822 lbf ft, 41 % of the limit
```

**A share below 100 % does not prove that the rods are safe.** Fatigue, couplings, bending and contact with the tubing are not included. `rod_torque` refuses with `rod_drag_not_laminar` when the liquid is too thin, or the speed too high, for its drag formula. [What `rods` leaves out](python-api/rods.md#what-it-does-not-tell-you).

## 4. Which pump of your list fits?

Give the rate **at the pump intake**, free gas included. It is not the surface rate. The efficiency range should come from your own tests.

```python
# --- Step 4: which pump of your list fits? ---
CATALOGUE = {  # m3/d per 100 rpm, psi, rpm, lbf ft
    "small": (60, 1800, 180, 1100), "medium": (120, 1800, 300, 2000), "large": (200, 1200, 250, 2400)}
options = [pump_choice.PumpOption(
    name, displacement_bbl_day_per_rpm=constant / 100 * 6.2898, rated_differential_pressure_psi=pressure,
    maximum_speed_rpm=speed, torque_limit_lbf_ft=limit)
    for name, (constant, pressure, speed, limit) in CATALOGUE.items()]
choice = pump_choice.check_pumps(
    options, intake_rate_with_diluent_bbl_day=600,  # with the free gas at the intake
    intake_pressure_psia=INTAKE, discharge_pressure_psia=DISCHARGE,
    efficiency_range=(0.65, 0.85),  # what your tests show
    friction_share_of_rated_torque=0.15)
for fit in choice.pumps:
    print(f"{fit.name}: {fit.speed_low_rpm:.0f} to {fit.speed_high_rpm:.0f} rpm; broken {fit.violates}; "
          f"partly broken {fit.violates_in_part}; unknown {fit.unknown}")
```

```text
small: 187 to 245 rpm; broken ('maximum_speed',); partly broken (); unknown ('surface_torque_limit',)
medium: 94 to 122 rpm; broken (); partly broken (); unknown ('surface_torque_limit',)
large: 56 to 73 rpm; broken ('rated_differential_pressure',); partly broken (); unknown ('surface_torque_limit',)
```

Each pump gets the speed range it needs and the limits it meets:

- `broken`: a limit that the pump breaks at any efficiency of your range. The small pump would have to turn faster than its maker allows, and the large one is not rated for this pressure.
- `partly broken`: a limit that it breaks only at the low end of the efficiency range.
- `unknown`: a limit you did not give. Here that is the surface torque, which needs the rod string: pass `rod_sections` and `surface_torque_limit_lbf_ft`.

The medium pump fits these limits. That is not yet a choice: elastomer, casing clearance and rod stress are for you to check. [What `pump_choice` leaves out](python-api/pump_choice.md#what-it-does-not-tell-you).
