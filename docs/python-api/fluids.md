# fluids

`wellkit.fluids` computes oil, water and gas properties from published correlations or from a known gas composition. Oil, water and gas from correlations use field units, named in every argument and result: psia, °F, RB/scf, cP. Kestin viscosity (°C, MPa) and the composition functions (kPa, K, m³, Pa·s) keep their own units, also in the names. One other exception: `pseudocritical_temperature_r` is in °R, as every source prints it, because it only forms a ratio of absolute temperatures.

The exports of `fluids` are stable, with their records and `wellkit.call` operations, except [`heavy_oil`](#heavy_oil) and its `HeavyOilState`. These are experimental and `wellkit.call` refuses them.

Names used in 0.6.0 that changed, such as `temperature_rankine` or `bg_rb_scf`, still work for one version and emit a `DeprecationWarning` with the new name. The [changelog](../../CHANGELOG.md) lists them.

Every operation checks its whole applicability window and raises `WellkitError` outside it. No operation switches correlation or fills a missing input. `oil` returns Rs and Bo beyond Standing's data, up to the 325 °F McCain states, and names it in `outside_data_reasons`; no other value is extrapolated past what its section says. Each rejection sets `error.code` to a stable reason, and most also set `error.field`.

The specifications in [`specs/`](../../specs/index.md) hold the sources, derivations and validation cases.

## Choosing an operation

| Question | Operation | Window |
| --- | --- | --- |
| Oil Pb, Rs, Bo, density, co and viscosity at one pressure | [`oil`](#oil) | 100–325 °F, 130–7000 psia; viscosity within each correlation's data |
| Oil bubblepoint | [`oil_bubblepoint`](#oil_bubblepoint) | 100–258 °F |
| Oil below 16.5 °API: Pb, Rs, Bo, density, co and viscosity | [`heavy_oil`](#heavy_oil) (experimental) | 6–10 °API at 147.9–221.7 °F; above 10–22.3 °API at 131.4–250.7 °F |
| Dead-oil viscosity from a correlation you name | [`oil_dead_viscosity`](#oil_dead_viscosity) | 70–295 °F, 16–58 °API |
| Brine Bw, density, Rsw, Cw and viscosity | [`water`](#water) | 200–250 °F |
| One brine property outside 200–250 °F | [Water correlations](#water-correlations) | Per correlation |
| Dry sweet gas from specific gravity | [`gas_from_gravity`](#gas_from_gravity) | γ 0.57–1.68, Ppr 0.2–15, Tpr 1.15–3; viscosity only for M 16.6–22.31 g/mol |
| Gas with CO₂, H₂S or N₂ from specific gravity | [`sour_gas`](#sour_gas) | CO₂ to 0.545, H₂S to 0.514, N₂ to 0.252, 40–300 °F, 154–7026 psia; no viscosity |
| Z or Bg for any dry gas gravity 0.57–1.68 | [Gas correlations](#gas-correlations) | Per correlation |
| Gas with CO₂, H₂S or N₂, from composition | [`gas_from_composition`](#gas_from_composition) | A stable gas root; you state that it is gas |
| Binary gas viscosity from transport data | [`binary_gas_viscosity`](#binary_gas_viscosity) | ≤ 670 mol/m³; only CO₂/N₂ checked |

`oil`, `water`, `gas_from_gravity` and `gas_from_composition` are the checked state routes. They compose several correlations or equations. `water` accepts only the intersection of their windows, except for viscosity. `oil` returns Rs, Bo and compressibility beyond some of their data and names each case in `outside_data_reasons`. In `oil`, `water` and `gas_from_gravity` a property that cannot be given alone comes back as `None` with a reason; `gas_from_composition` does the same for the standard state. The other operations expose one correlation each, for cases a state route rejects.

## Free gas below the bubblepoint

Below Pb, the oil and water compressibilities include the gas that leaves solution. They need the volume factor of that free gas at the same pressure and temperature. `water` requires it below Pb; `oil` without it returns everything but compressibility. Pass the result of `gas_from_gravity` or `gas_volume_factor_from_z` as `gas_volume_factor`. For a Bg from a laboratory report or another source, pass a `FreeGasVolumeFactor`.

```python
@dataclass(frozen=True, kw_only=True)
class FreeGasVolumeFactor:
    formation_volume_factor_rb_scf: float   # reservoir bbl of dry gas per scf
    pressure_psia: float                    # must equal the row pressure
    temperature_f: float                    # must equal the row temperature
    standard_pressure_psia: float = 14.65   # must be 14.65
    standard_temperature_f: float = 60.0    # must be 60
```

Every record must be at 14.65 psia and 60 °F. The library checks only the row and standard state, not where the value came from. At or above Pb, pass `None`. A Bg there is rejected with `unused_gas_volume_factor`. Results report the Bg used as a `FreeGasVolumeFactor`. It holds Bg, the row and the standard pressure and temperature. The `standard_z_factor` of a gas record is already inside Bg and is not repeated; keep that record if you need it.

## Oil

```python
@dataclass(frozen=True, kw_only=True)
class BlackOil:
    temperature_f: float
    stock_tank_api: float                       # 16.5 <= API < 45
    gas_specific_gravity: float                 # air = 1, 0.59-0.95
    solution_gor_at_bubblepoint_scf_stb: float  # 20-1425
```

The standard state is fixed at 14.65 psia and 60 °F. Results report it. A `BlackOil` input is required. A dict is rejected with `invalid_fluid`.

### oil

```python
fluids.oil(fluid, *, pressure_psia, gas_volume_factor=None,
           above_bubblepoint_compressibility_per_psi=None,
           dead_oil_viscosity_cp=None) -> OilState
```

This is the black-oil state. It uses Standing for Pb, Rs and Bo, Ng–Egbogah for dead-oil, Beggs–Robinson for live-oil and Vazquez–Beggs for undersaturated viscosity and co. The phase follows from the pressure and the correlated Pb, and the result reports it. Below Pb, co is Martin's balance with the free-gas Bg you pass. At and above Pb, co = K/p and Bo = Bob·(Pb/p)^K. At Pb, co is the limit from above. With `above_bubblepoint_compressibility_per_psi` (0–0.001 1/psi, a measured value) co is that constant above Pb and Bo = Bob·exp(−co·(p − Pb)).

`density_lbm_ft3` is McCain's mass balance (1991, eqs. 7–8): (62.368·γo + 0.01357·Rs·γg)/Bo, with the Rs and Bo of the same state. The water of reference is 62.368 lbm/ft³, at 60 °F. It is the density of the oil with its dissolved gas. Below Pb it leaves out the free gas, so do not use it as the density of the mixture in a well. McCain puts it within 5 % of laboratory values in practice; Wellkit has not measured it. It uses the one gas gravity you give at every pressure.

Window: 100–325 °F, 130–7000 psia, Pb 130–7000 psia and the `BlackOil` limits. Outside it the call raises.

**What can be `None`.** Rs, Bo, density and Pb need neither a gas state nor viscosity data. The rest is `None`, with a reason, where it cannot be given:

- `viscosity_unavailable_reason`: each viscosity is `None` outside the data of its correlation: dead oil above 176 °F, unless you give it; live oil with Rs under 20 scf/STB; above Pb, under 140.65 psia or above 148 cP. The reason names the correlation, value, unit and limit.
- `compressibility_unavailable_reason`: no `gas_volume_factor` below Pb, or a compressibility that is not positive. At Pb and above, the derivative fields are `None` with it.

**Your own dead-oil viscosity.** `dead_oil_viscosity_cp` replaces Ng–Egbogah, also above its 176 °F. Pass a measured value, or one from [`oil_dead_viscosity`](#oil_dead_viscosity). It must be at the `temperature_f` of the fluid; the function cannot check that. Beggs–Robinson then gives the live oil and Vazquez–Beggs the undersaturated oil, each inside its own data: live oil needs at most 295 °F and Rs from 20 scf/STB, and above Pb both viscosities must be within 0.117–148 cP. The result keeps your number in `dead_oil_viscosity_cp`, `viscosity_model` starts with `caller_supplied_dead`, and Ng–Egbogah is absent from `data_ranges`. Zero, negative and non-finite values are refused. Without the option every number is the same as in 0.7.0.

With a measured dead oil of up to 20 cP, the viscosity at the bubblepoint was 6 % low on average on 104 laboratory samples, with a standard deviation of 41 %.

**Very viscous oil.** `diagnostics` holds `viscous_oil_may_read_low` when the dead oil, yours or correlated, is above 20 cP and a viscosity with gas is returned. With a measured dead oil, all 24 samples above that value read low at the bubblepoint: 32 % on average, up to 69 %. With the dead oil that `oil` computes, all 9 marked samples read low, by 64 % on average. With a value from `oil_dead_viscosity`, 3 of 4 read low and one read 408 % high, because its dead oil was already six times too high. No published limit exists, so 20 cP is Wellkit's choice on those samples. The code changes no number, and its absence is no promise: from 2 to 20 cP the mean is already about 20 % low.

**Outside the data, values returned.** Standing's data stop at 258 °F, McCain states 325 °F. Above 258 °F, Rs and Bo are still returned and `outside_data_reasons` says so; the same field names Rs under 20 scf/STB and a Vazquez–Beggs co under 140.65 psia. The density comes from Rs and Bo, so each of these reasons applies to it. Check it: it is a field, not a warning. `data_ranges` holds the data of each correlation by name. The data describe what each correlation was fitted on, not its accuracy.

`OilState` fields:

| Field | Unit | Meaning |
| --- | --- | --- |
| `phase` | | `saturated_oil_with_free_gas`, `bubblepoint` or `undersaturated_oil` |
| `pressure_psia`, `temperature_f` | psia, °F | Row state |
| `bubblepoint_pressure_psia` | psia | Standing Pb |
| `solution_gor_scf_stb` | scf/STB | Rs |
| `formation_volume_factor_rb_stb` | RB/STB | Bo |
| `density_lbm_ft3` | lbm/ft³ | Oil with its dissolved gas, without free gas |
| `compressibility_per_psi` | 1/psi | co, with the definition in `compressibility_definition`, or `None` |
| `dead_oil_viscosity_cp`, `bubblepoint_viscosity_cp`, `viscosity_cp` | cP | Viscosities, or `None`. `viscosity_cp` is the live oil at this pressure |
| `solution_gor_derivative_scf_stb_per_psi` | scf/STB/psi | dRs/dp on `derivative_side` |
| `formation_volume_factor_derivative_rb_stb_per_psi` | RB/STB/psi | dBo/dp |
| `negative_log_formation_volume_factor_derivative_per_psi` | 1/psi | −dln Bo/dp. Below Pb it is negative and differs from co |
| `compressibility_definition`, `compressibility_branch`, `derivative_side`, `formation_volume_factor_model`, `viscosity_model` | | Labels for the branch used |
| `gas_volume_factor` | | The `FreeGasVolumeFactor` used, or `None` |
| `above_bubblepoint_compressibility_per_psi` | 1/psi | The co you passed, or `None` |
| `outside_data_reasons`, `viscosity_unavailable_reason`, `compressibility_unavailable_reason` | | See above |
| `diagnostics` | | `("viscous_oil_may_read_low",)`, or empty. `None` in a file written before 0.8.0, which did not check |
| `data_ranges` | | Data of each correlation used |
| `standard_pressure_psia`, `standard_temperature_f` | psia, °F | 14.65 and 60 |
| `contract` | | `pvt-oil-checked-state/v2` |

Main rejections: `invalid_domain`, `missing_compressibility` above Pb when the Vazquez–Beggs co is not positive and you gave none, `unused_compressibility` at or below Pb, `unused_gas_volume_factor` at or above Pb, and `gas_state_mismatch` and `standard_condition_mismatch` on the Bg record.

`oil_equilibrium`, the 0.6.0 function for Rs, Bo and Pb, is now part of `oil`. The old name still works for one version, emits a `DeprecationWarning` and returns an `OilState`.

```python
from wellkit import fluids

oil = fluids.BlackOil(temperature_f=150, stock_tank_api=35, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
fluids.oil_bubblepoint(oil)                    # 2311.398 psia
above = fluids.oil(oil, pressure_psia=4000)
above.phase                                    # 'undersaturated_oil'
above.formation_volume_factor_rb_stb           # 1.28835
above.density_lbm_ft3                          # 45.8803
above.compressibility_per_psi                  # 9.258e-06
above.viscosity_cp                             # 0.79718

below = fluids.oil(oil, pressure_psia=1000)
below.solution_gor_scf_stb                     # 222.421
below.compressibility_per_psi                  # None: no gas state
gas = fluids.gas_from_gravity(gas_specific_gravity=0.75, pressure_psia=1000, temperature_f=150)
fluids.oil(oil, pressure_psia=1000, gas_volume_factor=gas).compressibility_per_psi   # 5.138e-04

hot = fluids.BlackOil(temperature_f=300, stock_tank_api=35, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=600)
state = fluids.oil(hot, pressure_psia=1000)
state.viscosity_cp                             # None
state.outside_data_reasons                     # ('standing_1947: temperature_f = 300 degF is above ...',)
```

Spec: [black-oil state](../../specs/pvt-oil-checked-state.md).

### oil_bubblepoint

```python
fluids.oil_bubblepoint(fluid) -> float   # psia
```

This is the Standing bubblepoint as printed in McCain (1991), eqs. 2–3. It answers only inside Standing's data: 100–258 °F and the `BlackOil` limits, with a result within 130–7000 psia, or the call raises `invalid_domain`. A plain number cannot carry a mark, so above 258 °F use `oil`, which gives `bubblepoint_pressure_psia` up to 325 °F and marks it in `outside_data_reasons`.

Spec: [black-oil state](../../specs/pvt-oil-checked-state.md).

### heavy_oil

Experimental.

```python
fluids.heavy_oil(fluid, *, pressure_psia, correlation_set, dead_oil_viscosity_cp=None,
                 above_bubblepoint_compressibility_per_psi=None) -> HeavyOilState
```

This is the state of an oil of 6 to 22.3 °API, from correlations fitted on heavy oils. It takes the same `BlackOil` as `oil`, which still refuses anything below 16.5 °API. From 16.5 to 22.3 °API you can run both and compare.

You name the set, and it never changes by itself:

| `correlation_set` | Gravity | Temperature | Gas gravity | Rsb, scf/STB | Pb, psia |
| --- | --- | --- | --- | --- | --- |
| `"de_ghetto_1995_extra_heavy"` | 6–10 °API | 147.9–221.7 °F | 0.675–1.491 | 18.82–486.9 | 249.47–4021.96 |
| `"de_ghetto_1995_heavy"` | above 10–22.3 °API | 131.4–250.7 °F | 0.714–1.517 | 17.31–640.25 | 208.86–3769.59 |

Outside these data the call raises. **It has no answer below 131 °F for heavy oil or below 148 °F for extra-heavy oil.** At 10 °API the two sets disagree: the heavy one gives about 60 % less dead viscosity, and a Pb from 13 % lower to 20 % higher. A sweep across 10 °API is refused at the change instead of jumping.

Pb and Rs, dead and undersaturated viscosity and co come from the set. Bo is Al-Shammasi (1999), live viscosity is Bergman–Sutton (2007) and density is the mass balance of `oil`. The last two correlations cover oils of every gravity, from 6 °API. `correlations` names the source of each value, `caller_supplied` when it is yours. A property without basis is `None`, and `unavailable_reasons` says why, by field name: co below Pb, Rs too low for the data, or a viscosity beyond them.

**How wrong it can be.** Errors are calculated minus measured, over measured. These samples are independent of the De Ghetto fit:

| Property | Samples inside the data | Error |
| --- | --- | --- |
| Pb, 6 to 10 °API | **None found** | Unknown |
| Pb, 10.9 to 16.0 °API | 21 Mexican oils | Mean +15 %, mean absolute 19 %, SD 17 %, from −37 % to +36 % |
| Rs at the measured Pb, same oils | 21 | Mean −12 %, mean absolute 20 %, SD 23 %, from −31 % to +74 % |
| Pb, 16.5 to 22.3 °API | 10 Mexican oils | Mean +18 %, mean absolute 21 %, SD 23 %, from −12 % to +63 % |
| Bo at Pb, 10.9 to 16.0 °API | 8 | Mean +1.2 %, SD 0.3 % |
| Density at Pb, 10.9 to 16.0 °API | 21 | Mean −0.5 %, mean absolute 1.5 %, SD 1.9 % |
| Viscosity at Pb, nothing measured | 6 Mexican oils, 10.9 to 15.4 °API | **Low on all six, from −78 % to −35 %** |
| Dead viscosity, extra-heavy set | 15 points of 5 bitumens from 3 sources, 7.2 to 8.3 °API | From −64 % to +134 % |
| Dead viscosity, heavy set | 2 points of 1 oil, 10.4 °API | −36 % and −8 % |
| Viscosity with gas, from a measured dead oil | 5 points of 1 Mexican oil, 11.1 °API | From +57 % to +86 % |
| The same | 9 points of 3 bitumens with methane | From −19 % to +13 % |

**Correlated viscosity can be wrong by a factor of about five.** The independent evidence is a handful of oils, too few for a general accuracy figure. Others measured the heavy dead-oil equation 65 % low on average on 7 Mexican oils. The oil with a full report, 11.1 °API at 253 °F, is 2 °F outside the data: there the dead viscosity would be 31 cP where 148 was measured (−79 %), and Rs falls from 22 % low at Pb to 61 % low at 195 psia. If you have a measured dead-oil viscosity at the reservoir temperature, pass it as `dead_oil_viscosity_cp`.

On De Ghetto's own samples, which the set was fitted on, the mean absolute error is 8 % (6 to 10 °API, 12 samples) and 15 % (above 10 to 16.5 °API, 12 samples) for Pb, and 34 % (16 samples) and 45 % (19 samples) for dead viscosity. That shows how well it follows its own data, not how it predicts another oil. The specification has the full tables.

The correlated co was 2 to 5 times the measured one on the only full report found, which makes Bo up to 1.6 % low there. `above_bubblepoint_compressibility_per_psi` takes a measured co. With little gas and a low Pb, the correlated co at Pb is outside its data, and Bo and density above Pb are `None` unless you give one.

The result does not tell you whether the oil foams, carries water or diluent, or stops behaving as a Newtonian liquid. It uses one gas gravity, without separator correction. With the heavy set, viscosity drops 1.1 % just above Pb: the published equation does not meet the value at Pb.

`HeavyOilState` has `phase`, `pressure_psia`, `temperature_f`, `stock_tank_api`, `bubblepoint_pressure_psia`, `solution_gor_scf_stb`, `formation_volume_factor_rb_stb`, `density_lbm_ft3`, `compressibility_per_psi`, `dead_oil_viscosity_cp`, `bubblepoint_viscosity_cp`, `viscosity_cp`, `correlation_set`, `correlations`, `unavailable_reasons`, `data_ranges`, `standard_pressure_psia`, `standard_temperature_f` and `contract`. `wellkit.dumps` does not write it.

```python
heavy = fluids.BlackOil(temperature_f=150, stock_tank_api=12, gas_specific_gravity=0.8,
                        solution_gor_at_bubblepoint_scf_stb=90)
state = fluids.heavy_oil(heavy, pressure_psia=400, correlation_set="de_ghetto_1995_heavy",
                         dead_oil_viscosity_cp=520)
state.bubblepoint_pressure_psia         # 945.266
state.formation_volume_factor_rb_stb    # 1.05376
state.viscosity_cp                      # 329.422
state.correlations["viscosity_cp"]      # 'bergman_sutton_2007'
```

Rejections: `invalid_domain`, `invalid_option` for an unknown set, `invalid_number`, `invalid_fluid` and `unused_compressibility`.

Spec: [heavy oil](../../specs/pvt-heavy-oil.md). [Runnable example](../../examples/heavy_oil.py).

#### A declared bubblepoint

`wellkit.well.calibrate_inflow` takes the bubblepoint you declare and compares it with no correlation. To check one, call `heavy_oil` for the same oil and compare `bubblepoint_pressure_psia` with your value. The solution GOR must be the one at the bubblepoint. When the two differ, calibrate with each and see whether your decision changes. The estimate is no judge of a measured value: read its errors above.

### oil_dead_viscosity

```python
fluids.oil_dead_viscosity(*, stock_tank_api, temperature_f, correlation) -> float   # cP
```

It returns the viscosity of oil without gas from the correlation you name, and raises outside its data. The only one is `"beggs_robinson_1975"`, for 70–295 °F and 16–58 °API. Use it to give `oil` a value above 176 °F when you have no measurement.

**It is a rough estimate.** Against 138 laboratory samples of 16.5 to 45 °API:

| Samples | Number | Mean error | Mean absolute |
| --- | --- | --- | --- |
| All | 138 | −7 % | 46 %, from −77 % to +522 % |
| 16.5 to 22.3 °API | 29 | −60 % | 60 %, always low |
| 22.3 to 31.1 °API | 33 | +28 % | 70 % |
| 31.1 to 45 °API | 76 | −2 % | 30 % |
| 70 to 131 °F | 13 | +68 % | 124 % |
| 176 to 295 °F | 78 | −22 % | 34 % |

The result is a number without its error. It does not tell you whether the crude is waxy or carries water or diluent.

For the Ng–Egbogah value, read `dead_oil_viscosity_cp` of `oil`. For De Ghetto's, read it in the result of `heavy_oil`.

```python
dead = fluids.oil_dead_viscosity(stock_tank_api=30, temperature_f=220,
                                 correlation="beggs_robinson_1975")     # 2.18160
hot = fluids.BlackOil(temperature_f=220, stock_tank_api=30, gas_specific_gravity=0.75,
                      solution_gor_at_bubblepoint_scf_stb=350)
fluids.oil(hot, pressure_psia=1000, dead_oil_viscosity_cp=dead).viscosity_cp   # 1.13550
```

Spec: [dead-oil viscosity](../../specs/pvt-dead-oil-viscosity.md).

## Water

### water

```python
fluids.water(*, temperature_f, pressure_psia, salinity_weight_percent,
             bubblepoint_pressure_psia, gas_volume_factor=None) -> WaterState
```

This is the checked brine state. It uses McCain saturated Bw and Rsw, Osif liquid compressibility integrated above Pb, and McCain's effective Cw below Pb. You supply Pb. The operation does not predict it. Salinity is NaCl weight percent. It is converted to mg/L with McCain's stock-tank brine density for Osif, and to molality for viscosity. Viscosity is Kestin's methane-free NaCl brine, a stated surrogate that ignores dissolved gas. The result labels it in `viscosity_basis`.

Window: 200–250 °F, pressure 1000–10,000 psia, Pb 1000–5000 psia, 0–26 wt% with converted salinity ≤ 200 000 mg/L.

The Kestin viscosity data end at 30 MPa (about 4351.13 psia). Above that pressure the rest of the state is still returned, `viscosity_cp` is `None` and `viscosity_unavailable_reason` says why. The other ranges of Kestin are wider than the window. Salinity and temperature limits still refuse the whole state: above bubblepoint Bw and density are integrated from the Osif compressibility, and the window does not change across Pb. Use the separate McCain and Kestin functions for the parts.

```python
deep = fluids.water(temperature_f=220, pressure_psia=6000, salinity_weight_percent=10,
                    bubblepoint_pressure_psia=3000)
deep.viscosity_cp                  # None
deep.viscosity_unavailable_reason  # 'kestin_khalifa_correia_1981: pressure_psia = 6000 psia is above its upper limit of 30 MPa (about 4351.13 psia)'
```

`WaterState` fields:

| Field | Unit | Meaning |
| --- | --- | --- |
| `equilibrium.formation_volume_factor_rb_stb` | RB/STB | Bw |
| `equilibrium.density_lbm_ft3`, `equilibrium.stock_tank_density_lbm_ft3` | lbm/ft³ | Densities |
| `equilibrium.solution_gwr_scf_stb` | scf/STB | Rsw, held at Rsw(Pb) above Pb |
| `equilibrium.salinity_mg_l` | mg/L | Converted salinity |
| `equilibrium.regime`, `equilibrium.formation_volume_factor_model` | | `gas_saturated` or `undersaturated`, and the Bw source |
| `liquid_compressibility_per_psi` | 1/psi | Osif liquid Cw |
| `compressibility_per_psi` | 1/psi | Cw: effective below Pb, liquid at and above |
| `compressibility_kind` | | `effective_below_pb`, `liquid_right_at_pb` or `liquid_above_pb` |
| `viscosity_cp` | cP | Kestin viscosity, or `None` above 30 MPa |
| `viscosity_unavailable_reason` | | Why `viscosity_cp` is `None`; otherwise `None` |
| `nacl_molality` | mol/kg | Molality used for viscosity |
| `bubblepoint_pressure_psia` | psia | Supplied Pb |
| `gas_volume_factor` | | The `FreeGasVolumeFactor` used, or `None` |
| `viscosity_basis` | | `methane_free_nacl_surrogate` |

Main rejections: `missing_gas_volume_factor` below Pb, `unused_gas_volume_factor` at or above Pb, `gas_state_mismatch`, `standard_condition_mismatch` and `invalid_domain`. `error.field` names what is out. A salinity above Osif's 200 000 mg/L (about 17.7 wt%) is rejected on `converted_salinity_mg_l`, and the message repeats the `salinity_weight_percent` sent.

```python
bg = fluids.FreeGasVolumeFactor(formation_volume_factor_rb_scf=0.0012,
                                pressure_psia=2000, temperature_f=220)
w = fluids.water(temperature_f=220, pressure_psia=2000, salinity_weight_percent=10,
                 bubblepoint_pressure_psia=3000, gas_volume_factor=bg)
w.equilibrium.formation_volume_factor_rb_stb  # 1.043245
w.equilibrium.solution_gwr_scf_stb            # 7.59558
w.compressibility_per_psi    # 6.187e-06
w.compressibility_kind       # 'effective_below_pb'
w.viscosity_cp               # 0.342963
w.viscosity_model            # 'kestin_khalifa_correia_1981'
```

`water` chooses the viscosity correlation itself: `water_viscosity_kestin`. The result names it in `viscosity_model` and gives the range in which `water` applies it in `viscosity_temperature_range_c` (20–150), `viscosity_pressure_range_mpa` (1–30) and `viscosity_molality_range_mol_kg` (0–5.4). `water` does not extrapolate, and its own window is narrower than these except in pressure.

No published worked example covers the whole state. Each part has its own case, listed in the specification. Pure-water density differs from NIST by −0.67 % to +0.03 % over 200–250 °F and 1000–10,000 psia.

Spec: [effective water state](../../specs/pvt-water-effective-state.md), [liquid state](../../specs/pvt-water-state.md), [equilibrium](../../specs/pvt-water-equilibrium.md).

### Brine between 100 and 200 °F

`water` starts at 200 °F because the Osif compressibility does. Below that, three functions give the parts:

| Property | 100–200 °F |
| --- | --- |
| Bw and density at or below Pb | `water_saturated_volumetrics_mccain`, 1000–5000 psia |
| Rsw | `water_solution_gas_mccain`, 1000–10 000 psia |
| Viscosity | `water_viscosity_kestin`, to 30 MPa, or 35 MPa with its option; convert °F to °C and psia to MPa |
| Compressibility, above or below Pb | Missing: no correlation here has data below 200 °F |
| Bw and density above Pb | Missing: they need that compressibility |

`water` does not return a partial state there because `WaterState` declares both compressibilities as numbers, and a `None` would change a stable record.

### Water correlations

Each of these correlations covers a window that `water` rejects. They share no state and do not check one another.

| Operation | Returns | Window |
| --- | --- | --- |
| `water_viscosity_kestin(*, temperature_c, pressure_mpa, nacl_molality, extrapolate_beyond_measurements=False)` (stable) | cP | 20–150 °C, p* to 35 MPa absolute, 0–6 mol/kg. Methane-free NaCl brine |
| `water_saturated_volumetrics_mccain(*, temperature_f, pressure_psia, salinity_weight_percent)` (stable) | `WaterVolumetrics` | 100–260 °F, 1000–5000 psia, 0–26 wt%. Gas-saturated brine only, so p ≤ Pb |
| `water_solution_gas_mccain(*, temperature_f, pressure_psia, salinity_weight_percent, bubblepoint_pressure_psia)` (stable) | scf/STB | 100–250 °F, 1000–10 000 psia for p and Pb, 0–30 wt%. Above Pb it returns Rsw(Pb) |

`WaterVolumetrics` has `formation_volume_factor_rb_stb`, `density_lbm_ft3`, `stock_tank_density_lbm_ft3`, `standard_temperature_f` (60) and `standard_pressure_psia` (14.65). Rejections use `invalid_domain`, `invalid_number`. `water_saturated_volumetrics_mccain` cannot detect an undersaturated state, so you must establish saturation yourself.

Known differences of its density: against NIST pure water, −0.86 % to +0.09 % over 100–260 °F and 1000–5000 psia; against the gas-free brine of USGS Bulletin 1421-C (1–9 wt%, 50–125 °C, 100 and 200 bar), 0.5–1.2 % lower. There is no published worked example of brine density.

```python
fluids.water_viscosity_kestin(temperature_c=60, pressure_mpa=20, nacl_molality=1.0)  # 0.525668
fluids.water_saturated_volumetrics_mccain(temperature_f=150, pressure_psia=2000,
                                          salinity_weight_percent=5).formation_volume_factor_rb_stb  # 1.020037
fluids.water_solution_gas_mccain(temperature_f=150, pressure_psia=2000,
                                 salinity_weight_percent=5, bubblepoint_pressure_psia=2500)  # 9.04507
```

Use `wellkit.call("fluids.water_viscosity_kestin", request)` for the versioned
JSON operation. It takes the same named inputs and returns a float in cP.
See the [runnable brine example](../../examples/brine_viscosity.py).

#### Range of `water_viscosity_kestin`

The range is that of the authors' tables (Kestin, Khalifa & Correia 1981). The
lowest pressure, p*, is 0.1 MPa or the vapour pressure of the solution, whichever
is higher. The vapour pressure follows Haas (1976, USGS Bulletin 1421-A), which
the authors name for it; Haas states a standard error of 0.32 %. A lower
pressure is refused with `invalid_domain`.

The measurements behind the correlation end at 30 MPa and 5.4 mol/kg. From there
to 35 MPa and 6 mol/kg the tables go past them. The authors estimate ±0.5 % for
the tabulated values, and for the correlation on the basis of their data. **They
give no separate uncertainty for the part beyond the measurements.** To compute
there, pass `extrapolate_beyond_measurements=True`.
Without it the call is refused with `extrapolation_required`. The keyword
must be `True` or `False`, and it changes no result inside the measured range.

```python
fluids.water_viscosity_kestin(temperature_c=60, pressure_mpa=35, nacl_molality=6,
                              extrapolate_beyond_measurements=True)  # 0.947555
```

The experimental `water_viscosity_mccain` was removed. At 10,000 psia its published
pressure factor (McCain 1991, eq. 65) exceeds the NIST pure-water factor by 63–69%.
Use `water_viscosity_kestin` with `temperature_c = (temperature_f - 32) * 5 / 9`,
`pressure_mpa = pressure_psia * 0.006894757293168` and
`nacl_molality = 1000 * w / (58.44277 * (1 - w))`, where `w` is NaCl weight percent
divided by 100. Use it for methane-free NaCl solutions. The replacement leaves
pressures below about 14.5 psia or above 5076 psia and salinity above about 26 wt%
uncovered, and needs `extrapolate_beyond_measurements=True` above about 4351 psia
or 24 wt%.

Spec: [McCain water](../../specs/pvt-water.md), [Kestin](../../specs/pvt-water-state.md).

## Gas from specific gravity

### gas_from_gravity

```python
fluids.gas_from_gravity(*, gas_specific_gravity, pressure_psia, temperature_f, standard_z_factor=1.0,
                        air_molar_mass_g_mol=28.9647, standard_pressure_psia=14.65,
                        standard_temperature_f=60.0) -> GravityGasState
```

This is the checked dry sweet gas state. It uses McCain/Sutton pseudocriticals, explicit Kareem Z and its analytic pressure derivative, gas-law Bg and density, Lee (1966) viscosity, and Cg = 1/p − (dZ/dp)/Z. Use it only for a dry hydrocarbon gas without CO₂, H₂S or N₂ corrections. The standard-state Z defaults to 1.0. That is the usual convention, not a measured value. The result repeats the one used.

Z, volume factor, density and compressibility need air molar mass 28.964–29 g/mol, Sutton gravity 0.57–1.68, Ppr 0.2–15 and Tpr 1.15–3. Outside these the function refuses; a reduced-value rejection also prints the pressure or temperature and the pseudocritical value behind it.

`viscosity_cp` needs, in addition, the data of the Lee (1966) fit: molar mass M = γ·M_air of 16.6–22.31 g/mol (γ ≈ 0.573–0.770), 100–340 °F and 100–8000 psia. Outside them it is `None`, the rest of the state is returned and `viscosity_unavailable_reason` names every limit that is out. The result gives `viscosity_model` and `viscosity_temperature_range_f`, `viscosity_pressure_range_psia` and `viscosity_molar_mass_range_g_mol`. With Ppr ≥ 0.2 no accepted pressure is below about 105 psia, so the lower pressure limit of the viscosity never applies here. There is no density limit.

```python
heavy = fluids.gas_from_gravity(gas_specific_gravity=0.9, pressure_psia=2000, temperature_f=200)
heavy.z_factor                      # 0.796674
heavy.viscosity_cp                  # None
heavy.viscosity_unavailable_reason  # 'lee_gonzalez_eakin_1966: molar_mass_g_mol = 26.06823 g/mol is outside 16.6 to 22.31 g/mol'
```

The Lee fit states 2.69 % standard deviation and 8.99 % maximum on its own gases. On 52 other measurements, methane with 5 % propane or butane at 395–4517 psia and 100–303 °F, it was 0.9 % high on average and 5.2 % low at worst. Above about 4500 psia, or for gas heavier than 18.2 g/mol, its accuracy is not settled: on one gas of 22.31 g/mol at 100 °F it was 7 % low. A textbook example with Standing pseudocriticals and a chart Z gives 0.0173 cP at gravity 0.72, 2000 psia and 140 °F; this function gives 0.01702 cP, −1.6 %.

`GravityGasState` fields: `pressure_psia`, `temperature_f`, `gas_specific_gravity`, `air_molar_mass_g_mol`, `molar_mass_g_mol`, `pseudocritical_pressure_psia`, `pseudocritical_temperature_r`, `pressure_reduced`, `temperature_reduced`, `z_factor`, `dz_dp_per_psi`, `formation_volume_factor_rcf_scf`, `formation_volume_factor_rb_scf`, `density_lbm_ft3`, `viscosity_cp`, `compressibility_per_psi`, `standard_pressure_psia`, `standard_temperature_f`, `standard_z_factor`, `viscosity_model`, the three `viscosity_*_range_*` fields and `viscosity_unavailable_reason`.

Main rejection: `invalid_domain`, with `error.field` naming the first violated input or derived quantity.

```python
gas = fluids.gas_from_gravity(gas_specific_gravity=0.75, pressure_psia=1000,
                              temperature_f=150, standard_z_factor=1.0)
gas.z_factor                         # 0.874151
gas.formation_volume_factor_rb_scf   # 0.00267592
gas.viscosity_cp                     # 0.0136603
gas.compressibility_per_psi          # 0.00113858
```

Use `wellkit.call("fluids.gas_from_gravity", request)` for the versioned JSON operation. See the [runnable example](../../examples/water_and_gas.py).

Spec: [gas state](../../specs/pvt-gas-state.md).

### sour_gas

```python
fluids.sour_gas(*, gas_specific_gravity, co2_mole_fraction, h2s_mole_fraction, n2_mole_fraction,
                pressure_psia, temperature_f, standard_pressure_psia=14.65,
                standard_temperature_f=60.0) -> SourGasState
```

Z, volume factor, density and compressibility of a gas with CO₂, H₂S or N₂. It applies the Wichert and Aziz (1972) adjustment to Sutton's pseudocriticals of the hydrocarbon part, and takes Z from Kareem. With the three fractions at 0 it gives the numbers of `gas_from_gravity`.

`gas_specific_gravity` is that of the whole gas, as a laboratory reports it, with its CO₂, H₂S and N₂. `hydrocarbon_specific_gravity` in the result is what they leave for the rest. If it is outside 0.55 to 1.6 the call is refused, which often means that the gravity and the fractions do not belong together.

It answers only inside the measurements: CO₂ to 0.545, H₂S to 0.514, both together to 0.557, N₂ to 0.252, the three to 0.583, 40–300 °F, 154–7026 psia, Tpr 1.15–3 and Ppr 0.2–15. Gas with much H₂S below about 80 °F is refused by its Tpr.

**With H₂S, `compressibility_per_psi` rests on only six points, from a doubtful set of measurements.** Z has far more evidence, in the table below.

Error of Z against published measurements:

| Gases | Points | Mean absolute | Extremes |
| --- | --- | --- | --- |
| All | 805 | 1.3 % | −22.6 to +6.4 % |
| No H₂S, CO₂ to 54.5 % | 166 | 1.4 % | −22.6 to +4.9 % |
| H₂S to 15 % | 348 | 1.1 % | −5.2 to +6.4 % |
| H₂S 15 to 30 % | 207 | 1.4 % | −14.8 to +4.8 % |
| H₂S 30 to 51.4 % | 84 | 1.7 % | −5.0 to +5.7 % |
| Independent: gas with 27 to 32 % H₂S | 7 | 2.2 % | −4.6 to −1.4 % |
| Independent: methane with CO₂, and with N₂ | 206 | 1.3 % | −2.6 to +0.8 % |

The first five rows are probably the data of the method itself. They leave out only 110 of 952 points, which are typing errors in the table, 0.1 too high. Nine in ten of the 805 are within 2.9 %. The extremes come from 21 points that GERG-2008 contradicts too. Without those the figures are 784 points, 1.2 % and −5.0 to +6.4 %, but that disagreement does not prove the measurements wrong. The spec has every range.

**One set of measurements disagrees.** On methane with 13, 18 and 29 % H₂S at 68 °F ([NIST ThermoML](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.html), 179 points) Z is 5.9 % off on average and up to 13 % high. That set contradicts itself at one pair of points, but nothing independent settles it, so an error of that size cannot be excluded for such a gas.

**The published adjustment has a disputed sign.** In the corrected pressure, [PetroWiki](https://petrowiki.spe.org/Real_gases) prints a minus before B(1 − B)ε. A [lecture of King Saud University](https://faculty.ksu.edu.sa/sites/default/files/pge_362_lecture6_0.pdf), with a solved example, and a [thesis of Texas Tech](https://web.archive.org/web/2018/https://ttu-ir.tdl.org/bitstream/handle/2346/15386/NeerajKumarMastersThesis.pdf) print a plus. The original paper was not read. Wellkit uses the plus: above 30 % H₂S its mean absolute error of Z is 1.70 %, against 1.93 % with the minus.

Density and volume factor follow from Z by the gas law and carry its error. Compressibility was within 3.3 % of 80 slopes measured on methane with CO₂ or N₂. With H₂S it was 0.4 to 5.6 % high on the only six slopes, from the doubtful set, read from pressures at least 100 psi apart.

**It gives no viscosity.** The equation of `gas_from_gravity` was 7 % low on average with N₂ and 11 % low with 10 % CO₂, at worst 16 %, and no open measurement with H₂S was found. Use a measured viscosity. The value of `gas_from_gravity` is for sweet gas.

The result does not tell you whether liquid drops out, how much water the gas carries, or anything about sulfur, corrosion, hydrates or safety.

`SourGasState` has the inputs and `hydrocarbon_specific_gravity`, `molar_mass_g_mol`, `wichert_aziz_adjustment_r`, `pseudocritical_pressure_psia` and `pseudocritical_temperature_r` after the adjustment, `pressure_reduced`, `temperature_reduced`, `z_factor`, `dz_dp_per_psi`, `formation_volume_factor_rcf_scf`, `formation_volume_factor_rb_scf`, `density_lbm_ft3` and `compressibility_per_psi`.

Rejections: `invalid_domain` and `invalid_number`, with the field. A sum of fractions is named as the sum.

```python
gas = fluids.sour_gas(gas_specific_gravity=0.75, co2_mole_fraction=0.04, h2s_mole_fraction=0.06,
                      n2_mole_fraction=0.01, pressure_psia=4000, temperature_f=200)
gas.z_factor                         # 0.922233
gas.formation_volume_factor_rcf_scf  # 0.00428763
```

Spec: [sour gas](../../specs/pvt-sour-gas.md). [Runnable example](../../examples/gas_in_place.py).

### gas_volume_factor_from_z

Stable. It is the gas law between the state and standard conditions, for a Z you measured, charted or computed.

```python
fluids.gas_volume_factor_from_z(*, pressure_psia, temperature_f, z_factor, standard_z_factor=1.0,
                                standard_pressure_psia=14.65,
                                standard_temperature_f=60.0) -> GasFormationVolumeFactor
```

Bg = z·T·Psc / (zsc·Tsc·p) in rcf/scf, with T = °F + 459.67. One barrel is 539/96 ft³. `standard_z_factor` defaults to 1.0, the usual convention and not a measured value. Pressures are absolute. It assumes the same dry hydrocarbon gas in one gas phase at both states. The identity is exact, so the error of Bg is that of your Z values and base. Pressures and Z values must be positive and temperatures above −459.67 °F.

`GasFormationVolumeFactor` repeats the six inputs and adds `formation_volume_factor_rcf_scf` and `formation_volume_factor_rb_scf`.

```python
gas = fluids.gas_volume_factor_from_z(pressure_psia=2000, temperature_f=140, z_factor=0.8,
                                      standard_z_factor=1.0)
gas.formation_volume_factor_rcf_scf  # 0.00676211
gas.formation_volume_factor_rb_scf   # 0.00120438
```

Use `wellkit.call("fluids.gas_volume_factor_from_z", request)` for the versioned JSON operation. See the [runnable example](../../examples/gas_volume_factor.py).

Spec: [gravity and Bg](../../specs/pvt-gas-gravity.md#stable-public-function).

### Gas correlations

Both are stable. They reach gases that `gas_from_gravity` rejects for Lee's molar-mass window.

| Operation | Returns | Window |
| --- | --- | --- |
| `gas_pseudocritical_mccain(*, gas_specific_gravity)` | `PseudocriticalProperties(pseudocritical_pressure_psia, pseudocritical_temperature_r)` | γ 0.57–1.68, dry hydrocarbon gas |
| `gas_z_kareem(*, pressure_reduced, temperature_reduced)` | Z | Ppr 0.2–15, Tpr 1.15–3 |

Form Ppr and Tpr from absolute values. The pseudocritical temperature is already in °R, so add 459.67 only to your temperature: `temperature_reduced = (temperature_f + 459.67) / pseudocritical_temperature_r`. Rejections use `invalid_domain`, `invalid_number` and, for Kareem, `correlation_undefined`.

```python
pc = fluids.gas_pseudocritical_mccain(gas_specific_gravity=0.65)
# PseudocriticalProperties(pseudocritical_pressure_psia=670.129, pseudocritical_temperature_r=365.11)
z = fluids.gas_z_kareem(pressure_reduced=2000 / pc.pseudocritical_pressure_psia,
                        temperature_reduced=(180.33 + 459.67) / pc.pseudocritical_temperature_r)  # 0.876462
fluids.gas_volume_factor_from_z(pressure_psia=2000, temperature_f=180.33, z_factor=z,
                                standard_z_factor=1.0).formation_volume_factor_rb_scf  # 0.00140824
```

Spec: [gravity](../../specs/pvt-gas-gravity.md), [Kareem Z](../../specs/pvt-gas-explicit-z.md).

## Gas by composition

### gas_from_composition

```python
fluids.gas_from_composition(components, *, interactions, molar_masses, pressure_kpa,
                            temperature_k, standard_pressure_kpa,
                            standard_temperature_k) -> CompositionGasState
```

Stable, also through `wellkit.call`. This solves the original Peng–Robinson (1976) EOS at the state and at standard conditions for a homogeneous gas whose composition you supply. It returns Z, density, Bg and Cg at fixed temperature and composition. CO₂, H₂S and N₂ enter as ordinary components with their own constants. There is no empirical sour-gas correction.

> **Measured error of the density.** Against 8 published methane binary points (with N₂, CO₂ or H₂S) with kij = 0, 293–313 K and 3.0–8.0 MPa, it is **−6.3 % to +4.3 %** (mean 3.1 %), and 7 of the 8 exceed the measurement uncertainty. Elsewhere it is unmeasured. Bg and Cg are not compared with measurements. See the [comparisons](../../specs/pvt-gas-composition-evidence.md).

**Which root.** You state that the fluid is gas. When the cubic has three roots above B, the largest (gas) root is used only if it has a lower Gibbs energy than the smallest at the same composition; otherwise the call raises `gas_root_not_stable`. This compares two roots of one composition. It is **not** a phase split (flash) or a stability test: a mixture that separates can still pass. A single root is returned even when it is liquid-like (Z far below 1). `reservoir.root_policy` says which case applied.

**Standard state.** If only the standard conditions lack a gas root, the reservoir results are returned with `standard`, `standard_z_factor` and `formation_volume_factor_m3_m3` as `None` and the reason in `standard_unavailable_reason`. This is common for gases rich in butane or heavier.

The 1976 paper was not read; the constants are those of its reprints, rounded to 0.45724 and 0.07780 (0.001 % and 0.005 % above the exact values, under 0.001 % in the measured densities).

Inputs:

- `components`: 1–32 `PRComponent(name, species_class, mole_fraction, critical_temperature_k, critical_pressure_kpa, acentric_factor, source)`. `species_class` is `hydrocarbon`, `CO2`, `H2S` or `N2`. The fractions must sum to exactly 1 under `math.fsum`. Nothing is normalized. The acentric factor must lie in −0.5–0.5.
- `interactions`: one `PRInteraction(component_1, component_2, kij, source)` for every unordered pair, zeros included, with kij in −1–1.
- `molar_masses`: one `ComponentMolarMass(name, molar_mass_g_mol, source)` per component.

Window: component reduced temperature 0.2–5, mixture A 1e-5–5, B 1e-5–0.5, and a well-conditioned gas root.

`CompositionGasState` fields: `reservoir` and `standard` (each a `PRGasVolume` with `z_factor`, `molar_volume_m3_mol`, `a_reduced`, `b_reduced`, `root_policy` and the sorted inputs), `molar_masses`, `molar_mass_g_mol`, `density_kg_m3`, `formation_volume_factor_m3_m3`, `dz_dp_per_kpa`, `compressibility_per_kpa` and `standard_unavailable_reason`. The properties `z_factor` and `standard_z_factor` read the two roots.

Main rejections: `sum_not_one`, `missing_pair`, `molar_mass_names_mismatch`, `gas_root_not_stable`, `ambiguous_root`, `ill_conditioned_root` and `invalid_domain`. `error.field` starts with `reservoir.` or `standard.` when one state fails.

```python
components = [
    fluids.PRComponent(name="C1", species_class="hydrocarbon", mole_fraction=0.9,
        critical_temperature_k=190.56, critical_pressure_kpa=4599.0, acentric_factor=0.011,
        source="example"),
    fluids.PRComponent(name="CO2", species_class="CO2", mole_fraction=0.1,
        critical_temperature_k=304.13, critical_pressure_kpa=7377.0, acentric_factor=0.224,
        source="example"),
]
pairs = [fluids.PRInteraction(component_1="C1", component_2="CO2", kij=0.1, source="example")]
masses = [fluids.ComponentMolarMass(name="C1", molar_mass_g_mol=16.043, source="example"),
          fluids.ComponentMolarMass(name="CO2", molar_mass_g_mol=44.010, source="example")]
state = fluids.gas_from_composition(components, interactions=pairs, molar_masses=masses,
    pressure_kpa=10000, temperature_k=350, standard_pressure_kpa=101.325,
    standard_temperature_k=288.15)
state.z_factor        # 0.899655
state.density_kg_m3   # 71.9607
state.formation_volume_factor_m3_m3  # 0.0111027
state.compressibility_per_kpa        # 1.0643e-04
```

The component constants above are illustrative. Use your own sourced data.

Spec: [composition state](../../specs/pvt-gas-composition-state.md), [EOS root](../../specs/pvt-gas-composition-eos.md).

### binary_gas_viscosity

```python
fluids.binary_gas_viscosity(components, *, interaction_viscosity_pa_s, cross_section_ratio,
                            temperature_k, model) -> DiluteViscosity | FirstDensityViscosity
```

Stable, also through `wellkit.call`. This gives the kinetic-theory viscosity of a binary gas from transport data you supply (Vogel, Bich and Hellmann 2023). The equations hold for any pair and no species data is built in. **Only CO₂/N₂ was checked against measurements**; for another pair the result is only as good as your data and is unchecked.

| Model | Controls | Result |
| --- | --- | --- |
| `DiluteLimit()` | none | `DiluteViscosity`: zero-density viscosity |
| `FirstDensity(contact_diameters_m, pure_co_volumes_m3_per_mol, cross_co_volume_m3_per_mol, molar_density_mol_m3)` | two contact diameters in m and two thermal co-volumes in m³/mol, both in the order of `components`; the co-volume of the unlike pair; molar density 0–670 mol/m³ | `FirstDensityViscosity`: μ0 + μ1·ρ, with `zero_density_viscosity_pa_s`, `first_density_coefficient_pa_s_m3_per_mol`, `density_correction_pa_s` and `co_volumes_m3_per_mol` as (b11, b22, b12) |

The viscosity functions are SI throughout, so molar mass here is `molar_mass_kg_per_mol`, not the g/mol of `ComponentMolarMass`. `components` holds exactly two `DiluteComponent(name, mole_fraction, molar_mass_kg_per_mol, viscosity_pa_s)` records. Each viscosity is the pure gas at the zero-density limit and at `temperature_k`. The fractions must sum to exactly 1. `interaction_viscosity_pa_s` is η12 and `cross_section_ratio` is A*12, both at the same temperature. `gas_from_composition` can supply a molar density as `1 / state.reservoir.molar_volume_m3_mol`.

**Measured agreement, CO₂/N₂.** With the transport inputs of Humberg (2020), 253–473 K and up to 2 MPa: the 156 low-pressure viscometer points up to 670 mol/m³ agree within −0.30 to +0.19 %, and 56 viscometer-densimeter points within −0.18 to +0.43 %. Those inputs were fitted to the zero-density values and to the pure and equimolar mixtures of the same campaign, so this is not an independent validation. Above about 1100 mol/m³ the linear term drifts past 1 %, which is why denser states are refused.

Rejections set lowercase codes: `binary_required`, `sum_not_one`, `invalid_domain`, `invalid_model` and others listed in the spec.

```python
rows = [fluids.DiluteComponent(name="A", mole_fraction=0.25, molar_mass_kg_per_mol=0.02, viscosity_pa_s=1e-5),
        fluids.DiluteComponent(name="B", mole_fraction=0.75, molar_mass_kg_per_mol=0.04, viscosity_pa_s=2e-5)]
common = dict(interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1.0, temperature_k=350)
fluids.binary_gas_viscosity(rows, **common, model=fluids.DiluteLimit()).viscosity_pa_s   # 1.78821e-05
fluids.binary_gas_viscosity(rows, **common, model=fluids.FirstDensity(
    contact_diameters_m=(2e-10, 3e-10), pure_co_volumes_m3_per_mol=(4e-5, 6e-5),
    cross_co_volume_m3_per_mol=5e-5, molar_density_mol_m3=100)).viscosity_pa_s                                                  # 1.79295e-05
```

Spec: [zero density](../../specs/pvt-dilute-gas-mixture-viscosity.md), [first density and measurements](../../specs/pvt-first-density-gas-viscosity.md).
