# Crude with diluent: `wellkit.diluent`

`blend_density` and `diluent_for_api`, with `BlendDensity` and `DiluentForApi`, are stable in Python and through [`wellkit.call`](serialization.md#call-with-json-values). The rest is experimental and may change in any minor release: the viscosity rules were checked on Canadian heavy oil and bitumen, not on naphtha or Venezuelan crude, and no published solved case of net crude was found. The method and sources are in the [specification](../../specs/diluent.md). [`examples/diluted_well.py`](../../examples/diluted_well.py) goes from a well test to the viscosity of the blend.

Units are in the names. Volumes and API gravities are at 60 °F. Viscosities and densities of the viscosity functions are at the temperature you give.

## Gravity of the blend

`blend_density(crude_api=, diluent_api=, diluent_fraction=, fraction_basis=, volume_method=)` returns `BlendDensity`: API gravity, specific gravity, both diluent fractions and the shrinkage. It balances mass and never averages API gravities.

| `volume_method` | What it does | Where |
| --- | --- | --- |
| `"ideal"` | Adds the two volumes | Any crude with a lighter diluent |
| `"api_12_3"` | Subtracts the shrinkage of API MPMS 12.3 | Crude of 13 to 88 °API, diluent of 27.5 to 111.8 °API |

Crude heavier than 13 °API is outside the API data and is refused with `"api_12_3"`. In four blends of 990 and 1012 kg/m³ oil with 3 and 6 % condensate, at 25 °C, the measured shrinkage was 0.01 to 0.47 %. With 30 % condensate at 50 °C and 2.5 MPa it was 0.95 %. `"ideal"` misses all of it.

`diluent_for_api(crude_api=, diluent_api=, target_api=, volume_method=)` returns `DiluentForApi`, with the barrels of diluent per barrel of crude.

## Dead viscosity of the blend

`blend_viscosity(temperature_f=, crude_viscosity_cp=, diluent_viscosity_cp=, crude_density_lbm_ft3=, diluent_density_lbm_ft3=, diluent_mass_fraction=, rule=)` returns `BlendViscosity`. You name the rule, and `by_rule` shows the three together. `diluent_for_viscosity` takes `target_viscosity_cp` instead of the fraction and returns the mass fraction.

**Measure both viscosities.** `fluids.heavy_oil` estimated viscosity at the bubblepoint 35 to 78 % low on six independent heavy oils, and an error in the crude passes to the blend. Below 131 °F only a measured viscosity is sound. `fluids.oil_dead_viscosity` covers no diluent above 58 °API.

Error against measured blends, in percent, at 25 to 175 °C. The rules are older than the measurements in every row but the second laboratory, whose data may have been used to fit Wallace-Henry.

| Diluent, mass % | Points | `"wallace_henry"` | `"refutas"` | `"shu"` |
| --- | --- | --- | --- | --- |
| Condensate, 3 to 30 | 33 | -16 to +9 | -20 to +19 | -37 to +44 |
| n-Heptane, 15 and 30 | 9 | 0 to +24 | -10 to +12 | -14 to +51 |
| n-Pentane, 15 and 30 | 10 | -7 to +68 | -14 to +32 | -55 to +61 |
| Toluene, 5 to 50 | 18 | -10 to +32 | -9 to +17 | +4 to +185 |
| Toluene, 7 to 82, second laboratory, 30 °C | 5 | +11 to +39 | +7 to +33 | not scored |
| Light crude, 30, in deasphalted bitumen, 25 °C | 1 | -53 | -50 | -46 |

- **The -20 to +19 % of `"refutas"` depends on a limit chosen on the same data.** The rule is used only when both fluids have at least 0.3 cSt, and that limit was picked by looking at these blends. It leaves 14, 6, 2 and 9 points in the first four rows. Between 0.2 and 0.3 cSt its error reached -39 % with condensate and -43 % with pentane.
- **The -16 to +9 % of `"wallace_henry"` depends on which thesis is right about one bitumen.** Two theses print viscosities for WC-B-B2 that differ by a constant ratio of 2.38, and neither explains it. The table compares each blend with the crude of its own thesis, which favours this rule. With the higher viscosity the condensate row would be -15 to +28 %.
- A rule with no sound value is refused with `rule_not_applicable`, which names the fluid, its value and the limit. `"wallace_henry"` needs more than 0.01 cSt in both fluids. Both kinematic rules need the crude above the diluent in cSt. `"shu"` needs a crude viscous enough for its weight to stay at or below 1.
- The light crude row is one blend, and all three rules give about half the measured value. With a crude as diluent, measure the blend.
- The spread between rules is not the error. All three can be wrong on the same side.
- `outside_evaluated` names the inputs beyond these measurements. A naphtha heavier than 0.62 cSt is one of them.

One measured blend of your own fluids is better than any rule. The result goes into `dead_oil_viscosity_cp` of `fluids.oil` and `fluids.heavy_oil`, at the same temperature.

## Net crude

`net_crude` returns `NetCrude`: the crude produced, its share of the gross liquid, its error, and what each input adds to that error.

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

No published solved case of this balance was found. What supports it: two published shrinkage cases (Directive 017 and James) solved backwards return the printed crude, the sign of the shrinkage follows section 14.3.2 of Directive 017, other cases are worked by hand, and the error agrees with finite differences and random sampling. None of this is a measured well.

A negative net crude is refused with `negative_net_crude`. The message says by how much and whether the declared errors could explain it.

## What it does not tell you

- Whether the diluent has reached the surface. Diluent still in the well makes the net crude too low, and diluent from an earlier period makes it too high.
- The shrinkage that `"ideal"` ignores. It makes the net crude too low by up to about 1 % of the oil and diluent together in the blends above, and the declared error leaves it out. Crude below 13 °API has no other method here.
- Errors in the gravities, in the shrinkage equation, or shared by two meters. The declared errors are independent.
- Vapour lost from a volatile diluent, solution gas and gas gravity of the blend, water-in-oil emulsions, or asphaltenes that precipitate. An emulsion can be far more viscous than the oil.
- Properties above 22.3 °API from `fluids.heavy_oil`, where it stops. A diluted crude often passes that gravity.

## Rejections

Every rejection is a `wellkit.WellkitError` with `code`, `field` and `context`. The codes are listed in the [specification](../../specs/diluent.md#rejections).
