# tubing-flow

## Status and scope

`wellkit.tubing` is stable for liquid, in Python and `wellkit.call`. It integrates the steady pressure of liquid from the wellhead down to the end of the production tubing, and finds the rates where the inflow of `wellkit.well` and an optional pump balance that tubing. It does not cover gas lift, submersible or progressing cavity pump design, rod torque, surface lines, transient flow, downhill flow or injection. It recommends nothing.

Flow with free gas has its own stable function, `tubing.gas_liquid_pressure`, in the [gas-liquid tubing specification](gas-liquid-tubing.md). The older function of this specification is in `wellkit-preview`: `gas_tubing_pressure`, and its own records `GasFluidPoint`, `GasProfilePoint` and `GasTubingPressure`. It is not in Wellkit because the ranges where its correlation was compared with measurements come from separate sets of data, and in tubing of common size one measured well supports it. Its comparison holds no readable measurement of heavy oil with free gas in a vertical pipe, and it refuses there. Measured pressures in tubing of 2 to 4 in, with oil and gas, their fluid properties and temperatures, would bring it back.

`tubing_pressure` cannot tell whether a well has free gas. Its fluid has no field for it. The caller compares the profile with the bubblepoint.

## Inputs

A `Station` holds the length along the hole (MD) and the true vertical depth (TVD), both in ft below the wellhead, and the flowing temperature in degF. The first station is 0 and 0. All three vary linearly between stations. The caller declares the temperature.

A `TubingSection` holds its lower end in ft of MD, the inner diameter and absolute roughness in inches and, optionally, the diameter of a rod string taken as centred. Rods are not inferred.

A `FluidPoint` holds, at one temperature and pressure, the volume of flowing liquid per stock-tank barrel, its density in lb/ft3 and viscosity in cP. A `GasFluidPoint` adds the free gas in ft3 at those conditions per stock-tank barrel of liquid and, where it is above zero, gas density and viscosity, and surface tension in dyn/cm. The points form a full grid of temperatures and pressures. Liquid means everything that flows as one liquid: oil, diluent and water. The viscosity is that of the mixture as it flows. The library never estimates an emulsion from the water cut.

The caller gives the liquid rate in STB/d, the wellhead pressure in psia and the step tolerance in psi. None has a default.

## Rules

### Liquid

Velocity v is in ft/s, density rho in lb/ft3, viscosity mu in cP, hydraulic diameter D in ft and rise is the change of TVD per foot of MD:

```text
Re = 1488.16 * rho * v * D / mu
dp/dL = rho * rise / 144 + f * rho * v^2 / (2 * 32.174 * D * 144)
f = 64 / Re                                                     Re <= 2100
1 / sqrt(f) = -2 * log10(e / (3.7 * D) + 2.51 / (Re * sqrt(f)))    Re > 2100
```

The first friction factor is exact for laminar flow. The second is the equation of Colebrook. Between 2100 and 4000 no equation is established. There the function returns both answers, the turbulent one as `bottom_pressure_psia` and the laminar one as `bottom_pressure_low_psia`, and names `transition_zone`.

Around a rod of diameter ratio K, with D the inner diameter less the rod diameter, concentric laminar flow gives:

```text
f * Re = 64 * (1 - K)^2 * ln(1/K) / ((1 + K^2) * ln(1/K) - (1 - K^2))
```

Above a Reynolds number of 2100 a well with rods is rejected. The equation takes a smooth rod at rest in the centre. Couplings and centralizers add friction. A rod lying on the wall lowers it. Rotation is not included.

### Liquid with gas, preview

Beggs and Brill (1973), uphill or horizontal, with its acceleration term and without the later factors of Payne or Palmer. The pattern that it returns is the horizontal pattern, a step of the method. Its friction uses the factor above with the no-slip Reynolds number, so the transition rule applies there too. Gas around rods is rejected. A state where the acceleration term has no finite value is rejected as critical flow.

The ranges where a comparison with measurements was read are:

| Quantity | Range | Source |
| --- | --- | --- |
| Liquid viscosity | up to 6.557 cP | Colorado School of Mines thesis of Li, upward data |
| Inner diameter | 1 to 11.7 in | the original tests, as that thesis describes them, and Louisiana State University |
| Superficial liquid velocity | up to 14.3 ft/s | Louisiana State University |
| Superficial gas velocity | up to 98 ft/s | Louisiana State University |

A well that leaves any range at any depth is refused with `outside_gas_evidence`, which names the quantity, its value and the limit. No option calculates it. A heavy oil leaves the first range by a factor of tens to thousands. The viscosity limit is not raised for the 23 °API well below: it is one well, its temperature is not printed and its drop came out low. Being inside the ranges is not a guarantee: they are the ends of separate data sets and not a box filled with measurements. The fastest liquid and gas were run only in the 3.82 in pipe, and the two wider pipes reached 2.5 ft/s of liquid. The error inside them is stated below and grows with diameter and with slow liquid.

`diagnostics` names `tubing_size_rests_on_one_well` wherever there is gas in tubing wider than 1.5 in, the wider of the original test pipes, and narrower than 3.82 in, the narrowest of the air and water pipes. The one accepted measurement in between is the deviated 2.44 in well below, and it is refused at the coldest of its three assumed temperatures.

Two more places inside the ranges are named, because the measured error was largest there: `slow_liquid_under_fast_gas`, with liquid below 0.2 m/s and gas above 1 m/s, and `large_acceleration`, where acceleration is more than a fifth of the gradient. Both thresholds are ours, read from the air and water runs. A well without any of the three can still be wrong by tens of percent.

### Fluid between grid points

Properties are linear in temperature and pressure, with viscosity linear in its logarithm. In the preview function, free gas times pressure and gas density over pressure are the interpolated quantities, because both are constant in an ideal gas. Nothing is extrapolated.

### Integration

The march goes down from the wellhead by the midpoint rule, and every station and section end is a node. The gradient jumps where the equations change, and bends where the well passes a node of the fluid grid. A step that holds such a switch is cut there: its end is located to 1e-9 of the step and the march goes on from it. The step starts at 200 ft and halves until two halvings in a row change the bottom pressure by no more than the tolerance, which is at most 1 psi. `step_error_psi` is the larger of those two changes. After ten halvings without that, the call is rejected. Over 250 random wells that pass from distributed to intermittent flow, against the same march at a tolerance ten times finer, the true error was at most 0.28 of the reported one at a tolerance of 0.1 psi and 0.16 at 0.01 psi. No well of that sample is left out. It is drawn only from wells inside the ranges with measurements: an earlier sample that also held wells outside them left out 2 at 0.1 psi and 15 at 0.01 psi, because one of the two marches did not reach its tolerance. This is a measurement and not a proof. This error is that of the arithmetic only. It leaves out the error of a coarse fluid grid, which matters across the bubblepoint and where the viscosity of a heavy oil changes fast with temperature.

### Operating points

The node is the lower end of the tubing or the pump intake. With pi the inflow pressure at rate q, d the declared difference from the depth of the inflow to the node, a the pressure that the pump adds and po the outflow:

```text
surplus(q) = pi(q) - d + a - po(q)
```

A crossing has no surplus. It is stable when the surplus falls as the rate rises, unstable when it grows and neutral when the curves touch. The caller declares `pressure_tolerance_psi`, the error of the outflow as calculated, normally the step tolerance it was made with. A surplus within it counts as zero. Curves that come that close without passing beyond it on the other side give one neutral crossing at their closest point, and so do curves that coincide. Curves that pass beyond it give none or two. The tolerance is never taken below the rounding of the pressures, and the result returns the one applied. Where the searched rates end with the surplus inside the tolerance, one side is unknown and the crossing is neutral too. A neutral crossing returns the rates between which the surplus stays inside the tolerance, so a pair merged into it lies between them.

The tolerance is at most 1 psi, the largest step tolerance that `tubing_pressure` accepts. A larger error of an outflow, such as that of its correlation or of a gauge, belongs in its low and high ends.

A pump is a curve of rate against added pressure at one speed, in stock-tank barrels of liquid, so one of constant rate is valid. The caller converts a curve in barrels at pump conditions with the volume at the intake of one stock-tank barrel and its free gas. That volume depends on the intake pressure, which is part of the answer. The result promises the balance of the curve as given and nothing about that conversion: `pump_curve_not_corrected` says so on every answer with a pump, and `node_pressure_psia` is the intake pressure to compare with the one assumed. If they differ, the caller converts again at the new pressure. The curve is not corrected for viscosity, speed or wear either. Outflow and pump are linear between points. The inflow is concave in rate, so each interval has at most two crossings and both are found. A dip of the true outflow between two supplied points is missed.

With no crossing the status says which side is above: `outflow_above_inflow` or `inflow_above_outflow`, over the rates searched. `gap_in_searched_rates` says that the side changes across rates that the curves do not cover, which a pump curve that turns back can do. A single common rate is searched too.

The declared range solves every combination of the nominal inflow and its alternatives with the nominal, low and high outflow and pump. It takes the stable crossing of largest rate in each and counts the combinations that have none. `inflow_corners` supplies the alternatives, one for each combination of the ends of the reservoir pressure, tested pressure and tested rate errors: always eight, equal where an error is zero. It is the calibration of [well inflow](well-inflow.md) repeated, with its domain, and each corner carries the diagnostics of the declared calibration. On the straight line a corner is q/(Pr - Pwf) at those ends, which [the acceptance check](../evaluation/evaluate_well_promotion.py) works by hand. The range covers what was declared and is not a probability.

## Outputs

`tubing_pressure` returns the bottom pressure and its low end, the gravity and friction parts, the step and its error, a profile at each node and the diagnostics, where only `transition_zone` can appear. `gas_tubing_pressure` adds the acceleration part, the length with free gas, the holdup and pattern at each node, and the three diagnostics of the correlation. `operating_points` returns the status, every crossing with its stability, the rates searched, the declared range and diagnostics. `inflow_errors_not_in_range` appears when the inflow has declared errors and no alternatives were passed, and `pump_curve_not_corrected` with any pump. `inflow_diagnostics` holds the diagnostics of the inflow received, unchanged, and not those of the alternatives. Records are frozen.

## Rejections

`annulus_not_laminar`, `fluid_outside_grid`, `incomplete_fluid_grid`, `invalid_fluid`, `invalid_inflow`, `invalid_outflow`, `invalid_pressure`, `invalid_pump`, `invalid_rate`, `invalid_section`, `invalid_station`, `invalid_test`, `invalid_tolerance`, `no_common_rates`, `numeric_range`, `step_not_converged`. The preview function adds `critical_flow`, `gas_properties_required`, `gas_with_rods` and `outside_gas_evidence`. Each carries the field, and the value, unit and limit where they apply. `inflow_corners` can also raise the rejections of `well.calibrate_inflow`.

## Cases and acceptance

[Published cases](cases/tubing-flow.json) hold printed inputs, answers and measurements, and the reason for each tolerance. [The tests](../tests/test_tubing.py) run them, with constructed curves whose crossings are known by hand. [The evaluation](../evaluation/evaluate_tubing_flow.py) measures the errors below, with `--wells 250` for the step. [The acceptance cases](../evaluation/evaluate_tubing_promotion.py) of the stable functions go through `wellkit.call` and JSON, and check that gas is refused there.

The rows with gas measure the preview function and support no stable result. The natural flow example does not use it: its outflow is the printed curve, as a user would supply it, and `operating_points` calculates no pressure along that tubing.

| Case | Result |
| --- | --- |
| Printed well, 1,000 ft at 15° with 40 °API oil | 350.15 against 350 psi printed. Friction is 1.2 % of it |
| Printed drillpipe, 10,000 ft with 20 cP at 400 gal/min | friction of 756.3 against 756 psi printed |
| Laminar pipe, 500 cP | the closed form of Hagen and Poiseuille, within 0.01 % |
| Laminar annulus, four printed ratios | equal to the printed digits |
| Smooth pipe, 18 Princeton surveys, Reynolds 7.4e4 to 3.6e7 | friction 0.6 to 3.7 % low |
| Beggs and Brill, printed horizontal example | 0.00233 against 0.00236 psi/ft printed, holdup 0.13 |
| Fully rough sand-coated pipe, five runs of Nikuradse | friction within 1.7 % |
| Vertical air and water, 3.82 in, 40 runs | mean +3 %, mean absolute 17 %, largest 87 % |
| Vertical air and water, 7.80 in, 28 runs | mean -7 %, mean absolute 11 %, largest 28 % |
| Vertical air and water, 11.7 in, 63 runs | mean +14 %, mean absolute 25 %, largest 53 % |
| Three Forties wells, pressure drop with assumed fluid correlations | +1.5 to +6.1 % |
| Deviated 33 °API well, 2.44 in, assumed temperatures and fluid correlations | +2.0 and +4.8 % |
| Vertical 23 °API well, 2.99 in, the same | -15 % at the hottest assumption, refused at the others |
| Natural flow example after Mach and coauthors, printed outflow | 872 STB/d, as printed |
| Two printed pump and pipe systems | 0.0925 against 0.0926 m3/s printed, and 0.285 as printed |
| Step error where the flow pattern switches, 250 random wells | true error at most 0.28 of the reported one |
| Synthetic heavy oil, liquid only, against a closed form | true error below the reported step error |

No printed case of a laminar well in units of pressure was found, so laminar friction rests on its closed form and on the printed annulus. The printed drillpipe works the pressure loss alone and prints a roughness of 0.000013 in, nearly smooth.

The measured wells of 2.44 and 2.99 in are the only ones here in tubing of common size with oil and gas. Their source prints pressures by depth and the fluid at the wellhead, and no temperature. The comparison assumes three pairs of temperatures, from 100 and 140 °F to 150 and 180 °F, and takes solution gas, volume and viscosity from correlations. The vertical well prints 13.09 cP at the wellhead, so with its own viscosity it is refused. At commit 39515ab, which still had an option to calculate outside the evidence, its drop came out 9 to 15 % low over the three pairs, and that of the deviated well 2 to 7 % high. Beggs and Brill as that source prints it for the deviated well is 3.5 % low.

The worked example of Beggs and Brill is horizontal and 16 in wide, so `gas_tubing_pressure` refuses it and the test runs the private function that holds the equations. The vertical measurements check the inclination correction only as part of the total gradient. The report prints neither the pressure nor the fluid properties of those runs. The comparison takes the gradient at 14.7 psia, with water and air at 60 degF.

The correlation fails in two separate places in those runs. Where the liquid is slower than 0.2 m/s and the gas faster than 1 m/s, 19 runs, its mean absolute error is 28 %, and in the 3.82 in pipe all six are low, by 32 % on average. Where acceleration is more than a fifth of the total, 12 runs, it can be far too high, up to 87 %. That second share is a feature of a test near the atmosphere. Both are named in `diagnostics`.

Colebrook is not exact for every wall. Commercial tubing is not sand-coated, and the roughness of a used string is rarely known.

Two open libraries ran the same cases, each in its own environment. pyResToolbox 3.10.3 calculates a well with its own fluid correlations. For an oil well it takes density and viscosity from its own correlations, so the printed values of the two liquid cases cannot be imposed. `fluids` 1.3.0 has friction and the gradient of Beggs and Brill, not a pressure along a well. It takes the same inputs as Wellkit. The figures are mean absolute errors:

| Method | 3.82 in | 7.80 in | 11.7 in | Forties |
| --- | --- | --- | --- | --- |
| Wellkit, Beggs and Brill | 16.6 % | 11.0 % | 25.1 % | 3.8 % |
| fluids, Beggs and Brill | 16.8 % | 11.0 % | 28.2 % | no well |
| pyResToolbox, Beggs and Brill | 15.9 % | 15.0 % | 22.4 % | 7.7 % |
| pyResToolbox, Hagedorn and Brown | 36.0 % | 40.3 % | 71.8 % | 5.8 % |
| pyResToolbox, Woldesemayat and Ghajar | 46.1 % | 31.1 % | 8.2 % | 8.4 % |
| pyResToolbox, Gray | 23.2 % | 51.5 % | 63.8 % | 6.5 % |

With weight by hand, `fluids` gives 350.15 psi for the printed well and 756.27 psi for the printed drillpipe, the same as Wellkit.

Over the three assumed temperatures, the error of the pressure drop in the two measured wells is:

| Method | Vertical, 2.99 in | Deviated, 2.44 in |
| --- | --- | --- |
| Wellkit | refused, refused, -15.4 % | refused, +4.8 %, +2.0 % |
| pyResToolbox, Beggs and Brill | -5.9 %, -9.2 %, -12.9 % | +4.4 %, +1.8 %, -0.9 % |
| pyResToolbox, Hagedorn and Brown | -8.4 %, -13.2 %, -17.6 % | -3.6 %, -7.2 %, -10.5 % |
| pyResToolbox, Woldesemayat and Ghajar | -3.9 %, -7.1 %, -10.6 % | +12.9 %, +10.9 %, +8.9 % |
| pyResToolbox, Gray | -7.6 %, -11.2 %, -15.2 % | -0.8 %, -3.6 %, -6.6 % |

With Beggs and Brill, pyResToolbox is slightly closer at 3.82 and 11.7 in, and Wellkit at 7.80 in and on the three Forties wells. The Woldesemayat and Ghajar method of pyResToolbox is much closer than either at 11.7 in, a size wider than production tubing. The wells do not separate the flow correlation from the fluid correlations, which differ between the two libraries. Five wells do not rank methods. For an oil of 10 °API with 100 scf/STB of gas in 2.992 in, pyResToolbox gives a number with each of its four methods and no warning about their evidence. Its `operating_point` finds one crossing of its own inflow and outflow. It takes neither an outflow from the user nor a pump, and does not say whether the crossing is stable.

Not verified: heavy oil with gas, any well of a progressing cavity pump, rods in service and emulsions.

## Sources and decisions

- US Department of Energy report DOE/BC/14600-42, Eq. 3.21: the friction factors.
- B. Guo and coauthors, Petroleum Production Engineering, Example Problem 4.1, read in slides 21 to 26 of a [third-party upload](https://www.slideshare.net/slideshow/meb-and-wellbore-performance/127130605): the printed well. The book was not opened, and that the example is from it is our reading of the deck.
- T. Nguyen, New Mexico Institute of Mining and Technology, slides 11 and 12 of a [third-party upload](https://www.slideshare.net/Xavierr/4-turbulent-flow): the printed drillpipe.
- C. Wassgren, Purdue University, [pump_12](https://engineering.purdue.edu/~wassgren/teaching/ME30800/Examples/pump_12.pdf) and [pump_13](https://engineering.purdue.edu/~wassgren/teaching/ME30800/Examples/pump_13.pdf): the printed pump and pipe systems.
- J. Cao, Colorado School of Mines [thesis](https://repository.mines.edu/server/api/core/bitstreams/92d4ebd8-3bab-4c42-850e-01f8ac9fe4cf/content), Tables 7-2 and 7-4: the wells of 2.99 and 2.44 in, after Hasan and Kabir (2002).
- P. Ricco, [arXiv 2607.22171](https://arxiv.org/abs/2607.22171), Eq. 3.6: the laminar annulus. J. P. du Plessis and M. R. Collins, [R&D Journal, 1992](https://scielo.org.za/pdf/rd/v8/02.pdf), Table 2: printed values after Shah and London.
- Princeton University, [Superpipe data](https://smits.princeton.edu/superpipe-turbulence-data/): smooth pipe friction. J. Nikuradse, [NACA TM 1292](https://ntrs.nasa.gov/citations/19930093938), from the [Princeton table](https://smits.princeton.edu/nikuradse-data/): rough pipe.
- University of Aberdeen, Upstream Process Engineering EG5099, multiphase flow notes, slides 100 to 104: the equations of Beggs and Brill and the worked example. [pengtools](https://wiki.pengtools.com/index.php?title=Beggs_and_Brill_correlation): the same equations with the acceleration term.
- Louisiana State University for the US Bureau of Ocean Energy Management, final reports of [31 December 2016](https://www.boem.gov/sites/default/files/oil-and-gas-energy-program/Resource-Evaluation/Worst-Case-Discharge/Louisiana-State-University-Final-Report-12-31-16.pdf), Tables 12 and 13, which take the Forties wells from Asheim (1986), and [29 August 2018](https://www.boem.gov/sites/default/files/oil-and-gas-energy-program/Resource-Evaluation/Worst-Case-Discharge/Louisiana-State-University-Final-Report-08-29-18.pdf), Table A.1.
- Li, Colorado School of Mines thesis, 2013, Tables 5.1 and 5.2: Beggs and Brill against upward data and field wells. Its mean absolute error on field wells was 23.8 %.
- pengtools, [Well nodal analysis](https://wiki.pengtools.com/index.php?title=Well_Nodal_Analysis), after J. Mach, E. Proano and K. E. Brown, SPE 8025: the natural flow example.
- RFour Energy, [Nodal analysis](https://rfourenergy.com/blog/nodal-analysis): the stability rule.

Not opened, for lack of a readable authorised copy: H. Asheim, "MONA, an accurate two-phase well flow model based on phase slippage", SPE Production Engineering, 1986, the origin of the Forties data; Beggs and Brill, JPT, 1973; Hagedorn and Brown, JPT, 1965; Brill and Mukherjee, Multiphase Flow in Wells; Hasan and Kabir, Fluid Flow and Heat Transfer in Wellbores, 2002, the origin of two measured wells; Economides and coauthors, Petroleum Production Systems.

Two readings of the sources are ours. Table A.1 heads the liquid and gas velocities in exchanged order: the text of the report gives liquid up to 4.35 m/s and gas up to 30 m/s, which fits only the other order. The second Forties well prints 197500 STB/d, taken as 19750 because the printed value gives a tenth of the gas-oil ratio of its neighbours.

Left out. Hagedorn and Brown: no readable worked case, and at least twice the error of Beggs and Brill on the air and water runs. Turbulent flow and gas around rods, couplings and eccentric rods: no readable equation with a case. The factors of Payne and Palmer: no readable measured case that supports them. Downhill flow: outside production tubing that rises to the wellhead.
