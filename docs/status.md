# What is released, experimental or measured

[Back to the README](../README.md)

This is the only page that says how far you can rely on each part of Wellkit. It describes version 0.10.0. The rules for changing or removing a name are in [API stability](stability.md).

## Three levels

| Level | The name and its results | The numbers |
| --- | --- | --- |
| **Stable** | Change only after at least one release of warning | Follow a cited method. See [how accurate](#how-accurate-each-calculation-is) |
| **Experimental** | Can change or go in any release | The rules have no measured evidence yet |
| **Preview** | In [`wellkit-preview`](../preview/README.md), a separate package that is not published | Not enough evidence to be in Wellkit |

**Stable does not mean accurate.** It means that your code will keep working. Everything that Wellkit exports is stable, except the list below.

## Experimental

All of these are new in 0.10.0. They stay experimental until field data support their rules.

| Experimental | What it was checked against |
| --- | --- |
| `last_test` | Simulation; coverage holds only for exchangeable errors |
| `production.forecast_monthly_with_activity`, `back_forecast_activity`, `back_forecast_horizons`, `score_back_forecast`, `tune_activity_weight` and their records | A tie with the default on public Texas and Brazil data; its constants are choices of Wellkit |
| `diluent_plan` | Arithmetic; the sharing rule is not validated |
| `quality` | Published and synthetic cases, simulation; the thresholds are not validated |
| `rods`, `survey.rod_contact` with its records | Closed forms and published examples; no measured torque or side load |
| `pump_choice` | Closed forms and one handbook design example |
| `outcome` | Public data, where a gain could often not be told from noise |
| `tables`, `field` | Invented data; header synonyms, units and defaults are not validated on real files |
| [`wellkit-mcp`](ask-from-claude.md), a separate package | Its [own exam](../mcp/exam/README.md) of 43 invented or published cases, and one run with one model |

In Python, `__stability__` reads `"stable"` on these names too. Use this list instead.

## How accurate each calculation is

What each newer calculation was checked against. "None" means that no error against measurements is known.

| Calculation | Checked against | Measured error and window |
| --- | --- | --- |
| `tubing.gas_liquid_pressure` | Published wells | Pressure drop 10.4 % mean (95 % interval 7.0 to 14.1) on 37 held-out wells, within the [window](../specs/gas-liquid-tubing.md) |
| `tubing.gas_liquid_fluid` | The printed Standing equations and a reference equation of state for Z | None against measured fluids; the table carries the spread between correlations |
| `tubing.critical_flow_choke` | 485 published tests compiled by others | Mean 20 to 23 % read as psia, within the [window](../specs/choke-and-unloading.md); much higher under 1000 STB/d |
| `tubing.minimum_unloading_rate` | The force balance | None |
| `well.static_gas_column` | A reference equation of state | Largest found 0.5 to 7.5 % by gravity and condensation flag ([table](../specs/static-gas-column.md)) |
| `fluids.gas_from_gravity` below reduced pressure 0.2 and to methane | A reference equation of state | Z within 1.4 % to gravity 0.81, 60 to 340 degF ([table](../specs/pvt-gas-state.md)) |
| `reservoir` volumetrics, `oil_material_balance_by_point` | Closed forms | Arithmetic; the result is as good as the inputs |
| `viscosity` | Published dead oils, 7 of 7.2 to 10.4 degAPI, 68 to 347 degF | Median 2.3 % between the measured temperatures, median 37 % at 90 to 225 degF colder than them ([table](../specs/viscosity.md)) |
| `heavy_oil.state` | Published live oils, 6 to 22.3 degAPI | By gravity, temperature and gas, returned with the result ([table](../specs/heavy-oil.md)) |
| `heavy_oil.solubility` | Published measurements | By correlation and window ([table](../specs/heavy-oil.md)) |
| `fluids.oil` new options, `fluids.sour_gas` viscosity | Published measurements | Stated with their windows ([oil](../specs/pvt-oil-density.md), [gas](../specs/pvt-sour-gas.md)) |
| `forecast_range` | Public Texas and Brazil production | Coverage of the 80 % range, about 80 % over all cases and as low as 67 % in one group ([evidence](../specs/forecast-range.md)) |
| `finite_aquifer` | Published examples and the exact solution | Against the exact solution, not field data ([tables](../specs/finite-aquifer.md)) |
| `gas_deliverability` | Three published worked examples | None |
| `survey.positions`, `doglegs`, `pump_seat` | A published survey | None for torque, side load or wear |
| `relative_permeability` | A published flood example, simulation of the fit | None on laboratory curves |
| `changes`, `well_allocation`, `pumped_test`, `pcp.surface_efficiency`, `diluent.implied_crude_api` | Arithmetic: synthetic and worked cases | None; the result is as good as the readings |
