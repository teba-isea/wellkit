# Crude with diluent: `wellkit.diluent`

Every function and record is stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). Stable means that names and results will not change without notice, not that the answers are exact: the viscosity rules were checked on Canadian heavy oil and bitumen, not on naphtha or Venezuelan crude, and no published solved case of net crude was found. The method and sources are in the [specification](../../specs/diluent.md). [`examples/diluted_well.py`](../../examples/diluted_well.py) goes from a well test to the viscosity of the blend.

Units are in the names. Volumes and API gravities are at 60 °F. Viscosities and densities of the viscosity functions are at the temperature you give.


## implied_crude_api

`implied_crude_api(blend_api=, diluent_api=, crude_stb_d=, diluent_stb_d=)` gives the gravity of the crude without diluent that a blend reading implies, with its sensitivity to each input. It is a rearrangement of the balance, not a measurement, and checks nothing.
## Gravity of the blend

`blend_density(crude_api=, diluent_api=, diluent_fraction=, fraction_basis=, volume_method=)` returns `BlendDensity`: API gravity, specific gravity, both diluent fractions and the shrinkage. It balances mass and never averages API gravities.

| `volume_method` | What it does | Where |
| --- | --- | --- |
| `"ideal"` | Adds the two volumes | Any crude with a lighter diluent |
| `"api_12_3"` | Subtracts the shrinkage of API MPMS 12.3 | Crude of 13 to 88 °API, diluent of 27.5 to 111.8 °API |

Crude heavier than 13 °API is outside the API data and is refused with `"api_12_3"`. In four blends of 990 and 1012 kg/m³ oil with 3 and 6 % condensate, at 25 °C, the measured shrinkage was 0.01 to 0.47 %. With 30 % condensate at 50 °C and 2.5 MPa it was 0.95 %. `"ideal"` misses all of it.

`diluent_for_api(crude_api=, diluent_api=, target_api=, volume_method=)` returns `DiluentForApi`, with the barrels of diluent per barrel of crude.

## Dead viscosity of the blend

`blend_viscosity(temperature_f=, crude_viscosity_cp=, diluent_viscosity_cp=, crude_density_lbm_ft3=, diluent_density_lbm_ft3=, diluent_mass_fraction=, rule=)` returns `BlendViscosity`. You name the rule, and `by_rule` shows both together. `diluent_for_viscosity` takes `target_viscosity_cp` instead of the fraction and returns the mass fraction.

**Measure both viscosities.** `wellkit_preview.fluids.heavy_oil` estimated viscosity at the bubblepoint 35 to 78 % low on six independent heavy oils, and an error in the crude passes to the blend. Below 131 °F only a measured viscosity is sound. `fluids.oil_dead_viscosity` covers 16 to 58 °API and is a rough estimate.

| `rule` | What it is | What checks it |
| --- | --- | --- |
| `"refutas"` | Double logarithm of the kinematic viscosity, averaged by mass | One solved case of Haverly Systems, and the measurements below |
| `"shu"` | Shu's rule for bitumen with a light solvent | Six calculated rows of a patent, and the measurements below: four agree, naphtha agrees only within the rounding of the bitumen density, heptane does not |

Error against measured blends, in percent, at 25 to 175 °C. The rules are older than the measurements.

| Diluent, mass % | `"refutas"`: points | median, absolute | range | `"shu"`: points | median, absolute | range |
| --- | --- | --- | --- | --- | --- | --- |
| Condensate, 3 to 30 | 14 | 9 | -20 to +19 | 33 | 12 | -37 to +44 |
| n-Heptane, 15 and 30 | 6 | 8 | -10 to +12 | 9 | 15 | -14 to +51 |
| n-Pentane, 15 and 30 | 2 | 23 | -14 to +32 | 10 | 24 | -55 to +61 |
| Toluene, 5 to 50 | 9 | 8 | -9 to +17 | 18 | 47 | +4 to +185 |
| Toluene, 7 to 82, second laboratory, 30 °C | 5 | 28 | +7 to +33 | not scored | | |
| Light crude, 30, in deasphalted bitumen, 25 °C | 1 | 50 | -50 | 1 | 46 | -46 |

- **The range of `"refutas"` depends on a limit chosen on the same data.** The rule is used only when both fluids have at least 0.3 cSt, and that limit was picked by looking at these blends. It leaves the 14, 6, 2 and 9 points of the first four rows. Between 0.2 and 0.3 cSt its error reached -39 % with condensate and -43 % with pentane.
- **Two theses print viscosities 2.38 times apart for one bitumen, WC-B-B2,** and neither explains it. The table compares each blend with the crude of its own thesis. With the higher viscosity the condensate rows would be -13 to +19 % for `"refutas"` and -27 to +70 % for `"shu"`.
- A rule with no sound value is refused with `rule_not_applicable`, which names the fluid, its value and the limit. `"refutas"` also needs the crude above the diluent in cSt. `"shu"` needs a crude viscous enough for its weight to stay at or below 1.
- The light crude row is one blend, and both rules give about half the measured value. With a crude as diluent, measure the blend.
- The gap between the rules is not the error. Both can be wrong on the same side.
- `outside_evaluated` names the inputs beyond these measurements. A naphtha heavier than 0.62 cSt is one of them.

The six rows for `"shu"` come from Table 4 of [US patent 10017698B2](https://patents.google.com/patent/US10017698B2/en): bitumen of 75,762 mPa·s and 998 kg/m³ with an equal mass of solvent, at 35 °C. **It is a calculated example, not a measurement,** so it checks the arithmetic of the rule and says nothing of its error.

| Solvent | Printed, mPa·s | Wellkit, mPa·s | Status |
| --- | --- | --- | --- |
| Propane | 0.40 | 0.403 | agrees |
| Butane | 1.10 | 1.098 | agrees |
| Pentane | 2.02 | 2.022 | agrees |
| Hexane | 3.21 | 3.210 | agrees |
| Heptane | 4.70 | 4.777 | **disagrees** by 1.6 %. The printed density of this blend does not follow from the printed density of heptane either |
| Naphtha | 15.12 | 15.173 | agrees only within the rounding of the bitumen density: 0.35 % off with 998 kg/m³ as printed, and inside if that was rounded from less than 998 |

One measured blend of your own fluids is better than any rule. The result goes into `dead_oil_viscosity_cp` of `fluids.oil` and `wellkit_preview.fluids.heavy_oil`, at the same temperature.

## Net crude

`net_crude` returns `NetCrude`: the crude produced, its share of the gross liquid, its error, and what each input adds to that error. `diagnostics` holds `not_distinguishable_from_zero` when the net crude is at most twice its error, a limit chosen by Wellkit. An empty `diagnostics` does not mean that the inputs are right.

| Argument | Meaning |
| --- | --- |
| `gross_liquid_stb` | Crude, diluent, water and sediment, at 60 °F |
| `water_sediment_fraction` | Fraction by volume |
| `water_sediment_basis` | `"blend"` if sampled from the gross liquid, `"crude"` if sampled before the diluent enters |
| `diluent_stb` | Injected over the same interval, at 60 °F. None is refused as unknown. Write 0 if none was injected |
| `interval_days` | The interval of both volumes |
| `volume_method` | As in `blend_density` |
| `crude_api`, `diluent_api` | Used only by `"api_12_3"`. None with `"ideal"` if you do not know them |
| `gross_liquid_relative_error`, `diluent_relative_error` | One standard deviation, as a fraction of the volume |
| `water_sediment_error` | One standard deviation, in fraction of volume: 0.02 is two points |

The net crude is a difference between large numbers. With 1000 STB/d of gross liquid, ideal volumes, and errors of 2 % in each volume and two points in the water:

| Water, basis | Diluent, STB/d | Net crude, STB/d | Error, STB/d | Error, % |
| --- | --- | --- | --- | --- |
| 30 %, blend | 70 | 630 | 25 | 4 |
| 30 %, blend | 350 | 350 | 25 | 7 |
| 30 %, blend | 600 | 100 | 27 | 27 |
| 80 %, blend | 100 | 100 | 20 | 20 |
| 80 %, crude | 100 | 180 | 18 | 10 |

The last two rows are the same readings with a different basis. Taking one basis for the other moves the answer by far more than the declared errors.

No published solved case of this balance was found. What supports it: the balance is worked by hand in the [cases](../../specs/cases/diluent.json), two published shrinkage cases (Directive 017 and James) solved backwards return the printed crude, the sign of the shrinkage follows section 14.3.2 of Directive 017, and the error agrees with finite differences and random sampling. None of this is a measured well.

A negative net crude is refused with `negative_net_crude`. The message says by how much and whether the declared errors could explain it.

## What it does not tell you

- Whether the diluent has reached the surface. Diluent still in the well makes the net crude too low, and diluent from an earlier period makes it too high.
- The shrinkage that `"ideal"` ignores. It makes the net crude too low by up to about 1 % of the oil and diluent together in the blends above, and the declared error leaves it out. Crude below 13 °API has no other method here.
- Errors in the gravities, in the shrinkage equation, or shared by two meters. The declared errors are independent.
- Vapour lost from a volatile diluent, solution gas and gas gravity of the blend, water-in-oil emulsions, or asphaltenes that precipitate. An emulsion can be far more viscous than the oil.
- Properties above 22.3 °API from `wellkit_preview.fluids.heavy_oil`, where it stops. A diluted crude often passes that gravity.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context`. The codes are listed in the [specification](../../specs/diluent.md#rejections).

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `RuleViscosity` | Dead viscosity of the blend by one rule, or None with the reason. | `rule`, `viscosity_cp`, `reason` |
| `RuleFraction` | Diluent mass fraction that one rule asks for, or None with the reason. | `rule`, `diluent_mass_fraction`, `reason` |
| `DiluentForViscosity` | Diluent mass fraction that reaches a dead viscosity, with both rules side by side. | `temperature_f`, `target_viscosity_cp`, `diluent_mass_fraction`, `rule`, `by_rule`, `outside_evaluated` |
| `ErrorPart` | What the declared error of one input adds to the error of the net crude. | `field`, `error_stb_d` |
| `ImpliedCrude` | The gravity the crude would need for the blend read, and how much it moves. | `crude_api`, `diluent_per_crude`, `per_blend_api`, `per_diluent_api`, `per_percent_diluent_ratio`, `diagnostics` |
