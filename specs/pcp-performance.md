# pcp-performance

## Status and scope

`wellkit.pcp`, stable in Python and `wellkit.call`. `operating_check` and its records `OperatingCheck`, `ReadingEffect` and `CurveBalance` are in `wellkit-preview`. It states what a progressing cavity pump displaces, how its volumetric efficiency reads at surface and at intake conditions, what rate and slip the bench curve of the caller's own pump gives, what hydraulic torque a differential pressure asks for, and how reading errors move those answers. It does not choose a pump, compute tubing flow or rod stresses, select an elastomer, hold catalogue data, optimise, or name a cause of failure.

## Stability and evidence

The displacement is the geometric formula of a single lobe pump: Hirschfeldt prints 480 cm³ for
4 d E P, and Gamboa and coauthors print 96 % efficiency at 480 cP for a rigid stator pump with
clearance, which the clearance terms reproduce. The efficiencies are ratios of the rates and
volume factors you give to the displaced volume, checked against printed intake volumes. None of
this verifies a field well, a case with free gas and a progressing cavity pump, or the elastomer
interference, which the formula ignores. `volumetric_efficiency` does not use
`IntakeFluid.intake_pressure_psia`: it records the pressure at which the volume factors hold.

`pump_load` promises hydraulic torque and nothing else. The Petroleum Engineering Handbook prints the equation and an example whose friction, 20 % of the hydraulic torque at the rated pressure, gives that torque for three pumps: all three agree within the printed digits. The same example prints the hydraulic torque at 13,274 kPa, 663, 1026 and 1470 N m; its own constant gives 663.0, 1031.4 and 1473.4, so two rows are kept as a record and not used. It is not shaft torque: the name of the field and two codes on every result say so, because measured reports do not follow it.

`curve_rate` promises the rate of the caller's own bench test, between its readings. Its error is published below, from one measured pump. It has no error for a catalogue curve or another pump.

`operating_check` is a diagnosis defined by Wellkit that was never compared with a real well.

## Inputs

Rates are in bbl/d: surface rates in stock tank barrels, intake and pumped volumes in barrels at those conditions. Pressures are absolute, in psia, and differences in psi. Speed is in rpm, torque in lbf ft, viscosity in cP, pump dimensions in mm, and the pump constant in bbl/d per rpm.

The pump constant is above 0 and the speed is above 0. Oil and water rates are each 0 or more and their sum is above 0. A fluid row holds the intake pressure, the oil and water volume factors and the free gas that goes through the pump, in barrels at intake per stock tank barrel of oil; the caller removes dissolved gas and gas separated to the annulus before giving it. A curve holds readings of speed, differential pressure and rate with one test viscosity. Clearance, limits and reading errors have no default.

## Rules

A single lobe pump with rotor cross section diameter d, eccentricity e, stator pitch P and radial clearance c moves per turn:

```text
V = (4*e*d + 8*e*c + pi*(d*c + c^2)) * P
```

c = 0 gives the textbook 4 e d P, which ignores the interference of an elastomer stator. The clearance terms are those of Gamboa and coauthors with their interference w = -c. Their Eq. 1 defines w as half the difference of rotor and stator diameters, so c is radial: the stator diameter is d + 2c. With the pump constant D and speed N:

```text
q_th = D * N
q_surface = qo + qw
q_intake = qo*Bo + qw*Bw + qo*g
efficiency_surface = q_surface / q_th
efficiency_intake = q_intake / q_th
slip = q_th - q_bench
```

g is the free gas in barrels per stock tank barrel of oil. Efficiencies above 1 are returned.

A curve is read by straight lines in differential pressure at each of the two tested speeds around N, then by a straight line in speed. Nothing is read outside the tested speeds, or outside the pressures tested at either of those speeds. At a tested viscosity its curve answers. Between two tested viscosities both neighbouring curves are read and the smaller and larger rate are returned: no law of slip against viscosity is assumed, and nothing is read outside the tested viscosities. The two readings are not sure bounds: curves of different liquids can cross. The straight lines are a decision of Wellkit, not of a source.

At the pump, with differential pressure dp and pump constant D:

```text
dp = discharge - intake
hydraulic_torque = V_rev * dp / (2*pi)
```

V_rev is D in volume per turn. The exact unit definitions give 0.089358 lbf ft per bbl/d per rpm and psi. The sources print the rounded 0.0897, and 0.111 in N m, m3/d per rpm and kPa, where the units give 0.110524. `PumpLoad` names the value `hydraulic_torque_not_shaft_lbf_ft` and carries `not_shaft_torque` and `not_for_sizing_alone` in `diagnostics`.

`operating_check` takes the intake pressure p with its change S per foot of fluid level. The level error dL moves p by abs(S)*dL both ways, and the fluid table is read linearly at each pressure, never outside it. The speed error moves N. The rate error u scales oil and water by 1 - u and 1 + u, relative to the reading, as `wellkit.well` does. The gas fraction error moves the free gas share of the intake volume by that amount and keeps the liquid. Each error is taken at both ends, at the reading and at every fluid table pressure and curve node inside its range. Effects and `closes_alone` apply one error at a time; the last status combines all four. With a curve, a discharge pressure and a viscosity:

```text
unexplained = q_bench - q_intake
```

This takes free gas as displacing bench liquid barrel for barrel. The status is `agrees_with_curve` when the range of unexplained over the viscosity neighbours holds 0, which needs two viscosities around the one asked for; else `closed_by_one_reading_error` when one declared error alone brings it to 0; else `closed_by_reading_errors_together` when a combination of the four does; else `open_after_reading_errors`. None of them identifies a cause: one measured volume cannot separate slip, free gas and a wrong rate. The values a rate or a gas fraction would need to close the balance are q_bench / q_intake - 1 and 1 - q_liquid / q_bench.

## Surface efficiency

`surface_efficiency` takes all the measured liquid, the diluent in it, the pump constant, the speed and where the diluent enters. Pumped liquid is the measured liquid, less the diluent when it enters above the pump. Efficiency is pumped liquid over constant times speed, the ratio of actual to displaced volume of the sources below. Volumes are added as measured, without shrinkage, volume factors or free gas; Wellkit defines this convention. It needs no intake pressure or fluid properties. Liquid above 0, diluent from 0 to the liquid; an efficiency above 1 is returned with `above_displacement`. The expected values are worked by hand in the case file.

## Outputs

Frozen records. `displacement_from_geometry` returns the volume per turn and the pump constant. `volumetric_efficiency` returns each intake volume, the gas fraction and the surface, intake liquid and intake efficiencies as fractions. `curve_rate` returns low and high rate and slip and the viscosities read. `pump_load` returns the differential pressure, `hydraulic_torque_not_shaft_lbf_ft` and its diagnostics. `operating_check` returns the efficiency, the margins to the declared minimum intake pressure and maximum gas fraction as read and at the worst single error, the effect of each error and, with a curve, the balance.

## Rejections

`incomplete_curve_inputs`, `invalid_curve`, `invalid_displacement`, `invalid_fluid`, `invalid_geometry`, `invalid_option`, `invalid_limit`, `invalid_pressure`, `invalid_rate`, `invalid_speed`, `invalid_uncertainty`, `invalid_viscosity`, `numeric_range`, `pressure_outside_curve`, `pressure_outside_fluid_table`, `speed_outside_curve`, `viscosity_outside_curve`. Each carries the field, and the value, unit and limit where they apply. An error range that leaves the curve or the fluid table is refused too, not cut.

## Cases and acceptance

[Published cases](cases/pcp-performance.json) hold printed inputs and answers. The tolerance is half a unit of the last printed digit, plus the rounding of a source's printed constant where it applies. [The tests](../tests/test_pcp.py) run them. [The evaluation](../evaluation/evaluate_pcp_performance.py) computes a synthetic well with its own arithmetic and checks the installed package against it; on the published bench table it leaves out one tested speed, where interpolation misses by up to 6.1 %, or one pressure reading, up to 4.4 %.

The measured extract is checked for efficiency. On it, at 200 rpm, the readings at 68 cP fall between the curves of 0.5 and 180 cP (4 of 4), and at 180 cP one of 5 falls outside those of 68 and 600 cP, by 1.2 %. On all the annex readings of that pump, not stored here, 3 of 13 fall outside, by up to 1.3 %.

**The published error of `curve_rate`.** On the measured water readings, leaving out one pressure misses by up to 6.2 %, with a median of 1.5 % over the nine inner readings, about 400 psi apart. The largest is at 100 rpm and 1185 psi, where the curve bends down and the straight line reads low. Leaving out the tested speed of 200 rpm misses by up to 0.4 %. One pump and one liquid.

[The acceptance script](../evaluation/evaluate_pump_diluent_promotion.py) runs the stable functions through `wellkit.call`: the handbook torques, the torques of David Garcia less their printed friction, the bench table, the published error and the refusals outside the curve. [The comparison](../evaluation/compare_pump_diluent.py) reads the bench table with SciPy at 357 points: the largest gap is under 1e-9 bbl/d. No open library with a progressing cavity pump function was found, pyResToolbox 3.10.3 included.

Not verified: field accuracy and shaft torque. Measured torque was compared and does not follow the formula. The annex reports torque as a percentage of the drive torque, and on water at 300 rpm its rise over V dP / 2 pi is about 2.2 for the pump of 1.391 bbl/d/rpm (PDF page 140, 294 lbf ft over 1060 psi), 0.9 for that of 2.608 (page 145, 348 over 1660) and 0.5 for that of 5.797 (page 150, 411 over 1580). The rise per psi barely grows with the pump, so the column does not behave like pump torque and is not used. That does not confirm the formula. The classroom bench table reproduces the arithmetic of a classroom exercise: its rates at 500 psi are 0.95 of those at 0 psi, its slip uses 3.98 bbl/d/rpm and its torque 4, and only its 100 rpm torques equal friction plus 0.0897 D dp. The intake volume case comes from an electrical pump design; no progressing cavity pump case with free gas and printed answers was read. A single phase curve does not carry over to gas: Gamboa and coauthors report that free gas raised the total rate of a rigid stator pump at some differential pressures and lowered it at others.

## Sources and decisions

- J. Gamboa, A. Olivet, J. Iglesias and P. Gonzalez, "Understanding the Performance of a Progressive Cavity Pump with a Metallic Stator", 20th International Pump Users Symposium, 2003: Eq. 1 (page 20), Fig. 3 and Eqs. 2 to 4 (page 21), Table 1 and the 300 rpm readings at 38 psi.
- M. Hirschfeldt, manual of progressing cavity pumping, in Spanish, OilProduction.net, 2008, annex 1: 4 d E P with printed dimensions and constant. [Copy on SlideShare](https://es.slideshare.net/slideshow/pc-pump-handbook2008/34528922).
- J. L. David Garcia, monograph on rod driven progressing cavity pumping, in Spanish, Industrial University of Santander: Eqs. 3.1, 3.2 and 5.3 to 5.8, of which the torque is used, exercises 10 and 13. [Repository](https://noesis.uis.edu.co).
- Petroleum Engineering Handbook, Society of Petroleum Engineers, chapter Progressing Cavity Pumping Systems, as published by [PetroWiki](https://petrowiki.spe.org/PEH:Progressing_Cavity_Pumping_Systems), read in an archived copy without its images: Eq. 15.8, hydraulic torque with the constant 0.0897, the solved example of pumps C, D and E, and the share of friction. The handbook says that friction hardly changes with pressure on test, which the measured reports below do not show.
- J. R. Buitrago Esparza and H. G. Masias Manquillo, thesis on progressing cavity pumping of heavy oil in Colombia, in Spanish, Industrial University of Santander: intake and discharge pressures of one well.
- E. Chaparro Fonseca, thesis on water cut, viscosity and volumetric efficiency of progressing cavity pumps, in Spanish, Industrial University of Santander, 2008: annex B, measured bench reports, scanned. [Repository](https://noesis.uis.edu.co).
- [production-technology.org](https://production-technology.org/esp-design-hand-calculations/), hand calculation of an electrical pump design: oil, water and free gas volumes at intake. Its own solution gas ratio gives 3.40 Mscf of free gas where it prints 3.29, so the case starts from the printed 10.15 bbl/d.

Read and not used for a value: C. A. Sanchez, thesis on a rigid stator pump, in Spanish, Central University of Venezuela, 2002.

Not opened, the sites refused automated access: a Texas A&M University thesis on multiphase progressing cavity pumps, the PetroWiki page on electrical pump design and a Southwestern Petroleum Short Course paper.

Left out. Pump friction, total torque, shaft power, hydraulic power and overall efficiency, which `pump_load` returned while it was experimental: shaft values rested on a friction that no measurement confirmed. Any slip model: no published equation with a worked case for elastomer pumps was read, and the measured data do not follow a simple one. What matters is the rate lost to pressure, the rate at 0 psi minus the rate under load, since part of the shortfall against the pump constant is already there at 0 psi. In the Chaparro Fonseca extract at 200 rpm, that loss at 68 cP is between 0.75 and 2.17 times the loss at 180 cP from 400 to 1590 psi, where inverse viscosity gives 2.65, and the loss at 180 cP is between 1.43 and 1.99 times that at 600 cP, where it gives 3.33. The thesis states that slip at a given pressure does not depend on speed; on water the loss at 1180 psi grows from 39 to 63 to 79 bbl/d at 100, 200 and 300 rpm, so the library interpolates the curve in speed and assumes neither. Sanchez prints slip of a rigid stator pump at two viscosities, 22 and 36 bbl/d at 134 and 75 cP for one rotor and 209 and 267 bbl/d for another: the ratios are 1.64 and 1.28, where slip proportional to the inverse of viscosity gives 1.79. Multilobe geometry is left out for lack of a printed displacement case. The hydraulic power factor of Hirschfeldt, 0.0014 for m3/d and kg/cm2, is not used: the unit definitions give about 0.00152.
