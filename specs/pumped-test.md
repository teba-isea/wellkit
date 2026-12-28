# pumped-test

## Status and scope

`wellkit.pumped_test`, stable in Python and `wellkit.call`. One record for a test of a pumped well, the pump constant in force on a date, and grouping of a table by well. It holds what was reported. It does not clean, repair or judge a test beyond its balances; `quality.check_tests` does the latter.

## Inputs

`PumpedWellTest`. Every value is optional and None when missing.

| Field | Meaning |
| --- | --- |
| `well`, `date` | Needed by every calculation that follows a well in time |
| `oil_rate_stb_day`, `water_rate_stb_day` | Stock-tank rates, without diluent |
| `diluent_rate_stb_day`, `diluent_injection` | Injected diluent; `below_pump` it goes through the pump, `above_pump` it joins after it, None it is not recorded |
| `liquid_without_diluent_stb_day` | Oil plus water |
| `liquid_with_diluent_stb_day` | Oil plus water plus diluent, what a surface meter reads |
| `water_cut` | Water cut, fraction |
| `water_cut_basis` | `without_diluent` water over oil plus water; `with_diluent` water over all liquid at surface; None not recorded |
| `uptime_fraction` | Share of calendar time the well produced in the period the test stands for |
| `gas_rate_mscf_day`, `gor_scf_stb` | Gas |
| `speed_rpm`, `displacement_bbl_day_per_rpm`, `volumetric_efficiency` | Pump speed, pump constant and reported efficiency |
| `intake_pressure_psi`, `pump_discharge_pressure_psi`, `reservoir_pressure_psi`, `casing_pressure_psi`, `wellhead_pressure_psi` | Pressures, all of one `pressure_basis` |
| `pressure_basis` | `gauge` or `absolute`; required with any pressure |
| `valid` | The user's acceptance of the test, true by default. An operation that chooses among tests never takes a rejected one; `last_test.compare_new_test` and `field.suspect_tests` can judge one |

`PumpInstallation(well, installed_on, displacement_bbl_day_per_rpm)`; a constant of None says the pump run that day has no known constant.

## Rules

1. A number is finite or None. Contradictions and impossible values are kept.
2. `rates()` returns the five rates. A missing one is filled when two reported ones suffice: liquid without diluent = oil + water, or liquid with diluent minus diluent; liquid with diluent = liquid without diluent + diluent. A reported value is never replaced, also when the others disagree with it. `filled` names the rates that were computed, so a value can be told from a reading. Operations on test records use reported rates only; the option `compute_missing_rates` allows computed ones, and result rows name them in `computed_rates`. A blank that could be computed is reported as `rate_computable_not_reported`.
   Without both oil and water, a water cut from 0 to 1 gives them: water = water cut times the liquid its basis names, oil = liquid without diluent minus water. An unrecorded basis gives nothing unless the diluent is 0; an operation that needs the rate then answers `unknown_water_cut_basis`.
3. `balance_failures(tolerance)` names each identity whose two sides differ by more than `tolerance` times the larger: `liquid_balance`, `diluent_balance`, `water_cut_mismatch` (read on the declared basis, without diluent when none is declared), `gas_ratio_mismatch` (GOR = 1000 gas / oil).
   Records of one well and date: a valid one stands over a rejected one. If those left differ in what an operation reads, the operation refuses with `conflicting_tests` or leaves the date out; it never chooses by the order given. What it reads: the value, the speed and, for a pressure, its basis (`last_test`); the oil rate and the whole `RateState`, or why there is none (`field.rate_changes`); the oil and diluent rates (`field.diluent_need`); the oil rate, liquid rate and uptime, each from the records that state it (`field.job_outcomes`); the speed and the quantities compared (`quality.repeatability`).
4. `displacement_in_force` takes the latest installation of the well on or before the date. Before the first one, or when that one has no constant, the answer is None: a constant is not carried over from an earlier pump. A pump is taken to stay until the next installation listed.
5. `with_pump_displacement` fills only tests that report no constant.

## Outputs

Frozen records. `by_well` returns wells by name, each in date order.

## Rejections

| Code | Condition |
| --- | --- |
| `invalid_well`, `invalid_tests` | A wrong name, date, number or record |
| `invalid_option`, `invalid_tolerance` | A wrong choice or tolerance |
| `unknown_pressure_basis` | A pressure without its basis |
| `invalid_installations`, `invalid_displacement`, `conflicting_installations` | A wrong installation list, or two constants for one well on one date |

## Cases and acceptance

`tests/test_pumped_test.py` states the expected values by hand: the filled rates, the balances and a three-installation history.

## Sources and decisions

No published method: the identities are volume balances at stock-tank conditions, ideal (additive) volumes. The precedence of reported values and the pump-in-force rule are Wellkit decisions.
