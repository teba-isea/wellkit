# Progressing cavity pumps: `wellkit.pcp`

Everything is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). The formulas reproduce printed cases. No field well, and no progressing cavity pump case with free gas, has checked them. The method, sources and rejections are in the [specification](../../specs/pcp-performance.md); [`examples/pcp_performance.py`](../../examples/pcp_performance.py) goes from a fluid level to hydraulic torque.

Units are in the names. Rates are bbl/d, pressures psia, differences psi, torque lbf ft. A pump constant in m3/d per rpm is multiplied by 6.2898 to get bbl/d per rpm.

## What the pump displaces

`displacement_from_geometry(eccentricity_mm=, rotor_diameter_mm=, stator_pitch_mm=, radial_clearance_mm=)` returns `PumpDisplacement` for a single lobe pump. The diameter is that of the rotor's cross section, the pitch is the stator's, and the clearance, the gap on one side (half the difference of diameters), is 0 unless the stator is rigid with a gap. Prefer the maker's or the bench pump constant when you have it.

`volumetric_efficiency(displacement_bbl_day_per_rpm=, speed_rpm=, oil_rate_stb_day=, water_rate_stb_day=, fluid=)` returns `VolumetricEfficiency` with `surface_efficiency` (stock tank liquid), `intake_liquid_efficiency` and `intake_efficiency` (liquid and free gas). `fluid` is an `IntakeFluid`: intake pressure, `oil_fvf_rb_per_stb`, `water_fvf_rb_per_stb` and `free_gas_bbl_per_stb_oil`, the free gas that goes through the pump.

## A test with diluent

`surface_efficiency(displacement_bbl_day_per_rpm=, speed_rpm=, liquid_with_diluent_stb_day=, diluent_rate_stb_day=, diluent_injection=)` returns `SurfaceEfficiency` with `theoretical_rate_bbl_day`, `pumped_liquid_stb_day`, `surface_efficiency` and `diagnostics`. It needs only what a surface test reads. `liquid_with_diluent_stb_day` includes the diluent. With `"below_pump"` the diluent goes through the pump and stays in; with `"above_pump"` it is taken off. Say which: the two differ by the diluent share of the liquid.

```python
pcp.surface_efficiency(displacement_bbl_day_per_rpm=4, speed_rpm=150, liquid_with_diluent_stb_day=390,
                       diluent_rate_stb_day=90, diluent_injection="above_pump").surface_efficiency  # 0.5
```

No shrinkage, volume factor or free gas is applied. For net crude, after water, see [`diluent.net_crude`](diluent.md).

## What the curve gives

`CurvePoint(speed_rpm, differential_pressure_psi, rate_bbl_day)` and `PumpCurve(viscosity_cp, points)` hold the bench readings of your own pump. `curve_rate(curves, displacement_bbl_day_per_rpm=, speed_rpm=, differential_pressure_psi=, viscosity_cp=)` returns `CurveRate`: rate and slip. Slip is the pump constant times speed minus the rate, so with a nameplate constant it includes the shortfall the pump already has at 0 psi. To see only what pressure takes, pass the bench constant: the rate at 0 psi divided by its speed. Between two tested viscosities it returns the two readings as `low` and `high`. They are not sure bounds: on a measured pump, curves of different liquids crossed and a tested viscosity fell just outside its neighbours. It refuses anything outside the tested speeds, pressures and viscosities.

**Expect an error of up to about 6 % between readings.** On one measured pump with water, leaving out one pressure reading and reading it from its neighbours missed by up to 6.2 %, with a median of 1.5 % over nine readings. The largest was at 100 rpm and 1185 psi, where the rate falls fast: the straight line was below the measured rate. The readings were about 400 psi apart, and wider gaps can miss by more. A catalogue curve, or that of another pump of the same model, is not the curve of your pump, and this error does not cover the difference.

## Hydraulic torque

`pump_load(displacement_bbl_day_per_rpm=, intake_pressure_psia=, discharge_pressure_psia=)` returns `PumpLoad`, with `differential_pressure_psi`, `hydraulic_torque_not_shaft_lbf_ft` and `diagnostics`.

**It is not shaft torque. Do not size rods, drive or motor with it alone.** It is `V dP / 2 pi`, the part of the torque that raises the pressure. The shaft also carries:

- the friction of rotor against stator, which the Petroleum Engineering Handbook puts at 10 to 40 % of the hydraulic torque for a well fitted pump, and says it can exceed the hydraulic torque when the fit is poor or too tight;
- viscous drag in the pump, and the friction of rods and fluid up to the wellhead.

In the bench reports of three pumps the reported torque rose 2.2, 0.9 and 0.5 times as fast with pressure as this formula. The reports give a percentage of the drive torque, and the difference is not explained. Every record carries `not_shaft_torque` and `not_for_sizing_alone` in `diagnostics`.

Take the intake pressure from `wellkit.well` or your gauge; supply the discharge pressure.

## A fluid level, a speed and a test

The check of readings against the curve is in the preview package,
[operating check](../../preview/docs/operating-check.md).

## What it does not tell you

- Why a pump delivers less than its curve. Slip, wear, swelling, free gas, a wrong rate, a wrong speed and a wrong discharge pressure can look the same, and no status names one.
- Anything about a pump it has no curve for. Without a curve, a shortfall cannot be split at all.
- What free gas does to slip. The curve is a single phase liquid test.
- Fluid properties, gas separation and discharge pressure. You supply them; no API gravity or diluent is assumed. The rate must be what went through the pump: take off diluent that joins above it.
- Shaft torque, shaft power, pump friction, rod torque from friction with the fluid and tubing, axial load, or tubing pressure loss.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context`. The codes are listed in the [specification](../../specs/pcp-performance.md#rejections).
