# `wellkit.heavy_oil`

Viscosity, volume factor and density of a heavy oil (6 to 22.3 degAPI) with gas, from values measured on your oil.

```python
state(*, stock_tank_api, temperature_f, dead_oil_viscosity_cp, gas_specific_gravity,
      solution_gor_scf_stb=None, pressure_psia=None, bubblepoint_pressure_psia=None,
      compressibility_per_psi=None, solubility_correlation=None) -> HeavyOilState
solubility(*, stock_tank_api, temperature_f, gas_specific_gravity, correlation,
           solution_gor_scf_stb=None, pressure_psia=None) -> HeavyOilSolubility
```

`dead_oil_viscosity_cp` is the laboratory dead oil viscosity at `temperature_f`; [`wellkit.viscosity`](viscosity.md) moves it from other temperatures. `solution_gor_scf_stb` is the gas dissolved at the bubblepoint. Without the two pressures the answer is the saturated oil with that gas. With pressures the volume factor and density are McCain-Hill, without them Al-Shammasi, and `volume_factor_error` is the matching one.

Every result carries `viscosity_error` and `volume_factor_error`: the errors the method showed on published oils of the same gravity, temperature and gas class, with their counts. Read them. They are not bounds. The call refuses, with `outside_measured_error`, where no open measurement exists; `volume_factor_error`, volume factor and density are `None` where only viscosity has one.

```python
from wellkit import heavy_oil

state = heavy_oil.state(
    stock_tank_api=8.5, temperature_f=120, dead_oil_viscosity_cp=20000,
    solution_gor_scf_stb=80, gas_specific_gravity=0.6,
    pressure_psia=900, bubblepoint_pressure_psia=600)
state.viscosity_cp, state.formation_volume_factor_rb_stb, state.density_lbm_ft3
state.viscosity_error.median_percent, state.viscosity_error.oils
```

## Without a measured gas or bubblepoint

Up to 16.5 degAPI, `solubility` estimates the one from the other with Valko and McCain (2003), and `state(..., solubility_correlation="valko_mccain_2003")` uses it for whatever you did not measure. Nothing is estimated unless you name the correlation, and it is refused when both values are yours. The result says what was estimated, the correlation's error (median about 12 % on the bubblepoint and 16 % on the gas, much worse on some oils), the range that held 8 of 10 published oils (Valko-McCain only), and the viscosity at its two ends. At 10 degAPI or less most oils held less gas than computed, so that range lies below the estimate. A computed gas or bubblepoint that no checked oil reached is named in `outside_checked_data` (`solubility_outside_checked_data` in `state`) and has no range.

It refuses outside the oils it was checked on: 148 to 270 degF, gas gravity 0.675 to 1.49, 17 to 587 scf/STB, 209 to 4022 psia. A cool reservoir with gas that is mostly methane is outside. On bitumen holding methane alone, every correlation tried found far less gas than was measured: measure it.

For extra-heavy oil whose gas is mostly methane, name `"coates_2005_methane_bitumen"` instead: 7 to 10 degAPI, 80 to 500 degF, gas gravity 0.55 to 0.60, 60 to 1500 psia. It is an empirical fit, not the Mehrotra-Svrcek law of 1982 whose form it has ([why](../../specs/heavy-oil.md#methane-in-bitumen)). Over six bitumens with pure methane, its error on each was 5 to 34 % in gas (median 12 %, bias -14 to +34 %) and up to 25 % in bubblepoint. Its range is the span of those oils, not a coverage: a new oil can be off by more, so prefer a measurement. Nothing above 8.4 degAPI, 1418 psia or with other gas was measured; CO2 or ethane make the oil hold more gas than computed.

```python
heavy_oil.solubility(
    stock_tank_api=8, temperature_f=130, gas_specific_gravity=0.56,
    pressure_psia=900, correlation="coates_2005_methane_bitumen")
```

To see how far the correlation is from your own oil, give both measured values; this also answers outside those ranges and names what is outside:

```python
check = heavy_oil.solubility(
    stock_tank_api=9, temperature_f=130, gas_specific_gravity=0.65,
    solution_gor_scf_stb=80, pressure_psia=900, correlation="valko_mccain_2003")
check.correlation_difference_percent, check.outside_checked_data
```

`phase` is `saturated`, `below_bubblepoint` (gas taken proportional to pressure, up to 11.1 degAPI only) or `above_bubblepoint`. [Specification with ranges, errors and sources](../../specs/heavy-oil.md). [Runnable example](../../examples/heavy_oil_measured.py), which also shows the diluted case; the stated errors were not measured on the blend-then-gas chain.

## Other records

Results and parts of results that the text above does not name.

| Record | What it holds | Fields |
| --- | --- | --- |
| `HeavyOilAccuracy` | Errors a method showed on published oils like this one; not a bound. | `oils`, `points`, `median_percent`, `worst_percent`, `held_out_oils`, `held_out_median_percent` |
