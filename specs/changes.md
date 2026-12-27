# changes

## Status and scope

`wellkit.changes`, stable in Python and `wellkit.call`. It splits the change in net crude rate between two tests of one well into factors that add up to the change, and ranks wells by the total or by one factor.

It is arithmetic, not cause. An effect says how much of the difference the formula assigns to a factor. It does not say why the factor changed (wear, gas, slip, a wrong reading), that the factors are independent in the well, or that any rate can be recovered. A difference between two tests is not deferred production.

Not covered: more than two tests, volumes summed over a period, shrinkage of crude with diluent, events and downtime taken from records, cleaning of tests.

## Inputs

`RateState`, one per test. Every field is required.

| Field | Meaning and domain |
| --- | --- |
| `date` | Test date. The later state must have a later date |
| `displacement_bbl_day_per_rpm` | Pump constant V of the pump in the well on that date, from 1e-9. None says it is unknown; it is never copied from the other test |
| `speed_rpm` | N, from 1e-9 |
| `liquid_with_diluent_stb_day` | g, surface liquid with injected diluent and water, from 1e-9 |
| `water_fraction` | w, water (and sediment) volume fraction of g, 0 to below 1 |
| `diluent_rate_stb_day` | d, injected diluent, 0 or more and below g(1 − w) |
| `diluent_injection` | `below_pump`: the diluent enters under the intake and is pumped. `above_pump`: it joins the stream after the pump, at any depth up to surface, and is not pumped. None when not recorded. No default |
| `uptime_fraction` | u, share of calendar time producing in the period the test stands for, 1e-9 to 1, or None in both states |

Rates and V are at most 1e9. Volumes share one basis, stock tank barrels, and add ideally.

`relative_errors` maps every field above except `date` and `diluent_injection` (`uptime_fraction` only when given) to one standard deviation as a fraction of the value, 0 to 1. A field with value 0 has no error this way.

## Rules

Net crude rate while producing is q = g(1 − w) − d. The liquid the pump lifts is p = g below the pump and p = g − d above it. With E = p/(V N), water share of the pumped liquid s = w g/p and diluent share f of its water-free part (f = d/(g(1 − w)) below the pump, f = 0 above it), it is exactly

n = V N E (1 − s) (1 − f) u

with u = 1 when uptime is None. Below the pump s = w. The effect of factor x is the additive logarithmic mean Divisia index (LMDI):

Δx = L(n1, n0) ln(x1/x0), L(a, b) = (a − b)/ln(a/b), L(a, a) = a

Proof that the effects add to the change: n is the product of the factors, so ln(n1/n0) is the sum of ln(x1/x0). Multiplying by L(n1, n0) gives the sum of effects equal to L(n1, n0) ln(n1/n0) = n1 − n0. Nothing is left over; in floating point the sum equals the change to rounding.

The factors are pump displacement V, speed N, efficiency E, water 1 − s, diluent 1 − f and, when given, downtime u. `pumped_liquid` is the sum of the first three and equals L ln(p1/p0): the liquid the pump lifts, not the surface liquid when diluent joins above the pump. So `pumped_liquid` + water + diluent + downtime is the change. A factor that does not change has effect 0. Swapping the values of the two states changes the sign of every effect.

Diluent above the pump enters no factor: a change of dose alone, with the same pumped water and oil, has every effect 0. If the two states declare different places, both are computed as declared and `diluent_injection_changed` is reported, since water and diluent effects then partly reflect the move.

Water is the share of liquid that is not water and diluent the share of water-free liquid that is crude. With diluent this nesting is a choice of this contract: another order of the same numbers gives other effects.

`rate_basis` is `producing_day` without uptime and `calendar_day` with it. Uptime is applied to the test rate, which assumes that the test stands for the producing time of its period.

### Errors

First-order propagation through n0, n1 and every logarithm, with inputs independent of one another and between tests. One exception: equal V in both states is read as the same pump with one shared error, so its effect has none. Errors shared between tests (the same meter bias) partly cancel in the real change and are not modelled. Effect errors are correlated and do not add to the total error.

`within_reading_error`: |change| is at most twice its error. `efficiency_above_one`: p exceeds 1.05 V N in a test, the limit of [quality](quality.md#verdict-on-one-test) for an efficiency computed from the pump constant; diluent of an unrecorded place counts there as joining above the pump, although both splits are returned. `diluent_injection_changed`: the states declare different places. These diagnostics are choices of Wellkit; none removes a result.

### Ranking

### A missing pump constant or injection entry

Without V in either test, pump displacement and efficiency are one factor, `rate_per_revolution` r = p/N, so n = r N (1 − s)(1 − f) u. A V known in one test only is not copied to the other. `relative_errors` then needs no entry for V. `no_pump_constant` is reported and both efficiencies are None.

`diluent_injection` None says the place is not recorded. With diluent in such a test the split is computed with it below the pump and above it (a recorded test keeps its place), returned in `readings`, with `reading_differences` as below minus above. `effects` is then empty, `pumped_liquid` and the efficiencies are None, and `diluent_injection_not_recorded` is reported. The net rates, their change and its error do not depend on the place. Without diluent the place does not matter.

### Batch and conversion

`rate_state` makes a `RateState` from a `pumped_test.PumpedWellTest`, with w the water rate over the liquid with diluent. It refuses a test that lacks a value (`missing_value`) or whose liquid balances differ by more than `balance_tolerance` (`unbalanced_test`): the split would not add to the reported oil.

For a table of tests, [`field.rate_changes`](field.md) picks, per well, the latest valid test with an oil rate up to `as_of`, at most `maximum_test_age_days` old, and before it the latest one from `min_days` to `max_days` earlier. Its status is `ok` or the refusal code (`no_recent_test`, `no_earlier_test` and those of the pair). A test with a blank oil rate that could be computed refuses the row only when it lies in the days searched and no test there has one. It never moves to another test to avoid a refusal.

`relative_errors` builds the errors from `quality.repeatability` for the liquid with diluent, the water fraction and the diluent, and takes the declared errors of speed and pump constant; `too_few_pairs` when an estimate is missing.

## Outputs

`RateChange`: both dates, `rate_basis`, both net rates, the change and its error, both efficiencies, `pumped_liquid`, `effects` as `Effect(cause, change_stb_day, error_stb_day)` in the order above (diluent is listed also when it is 0; downtime only with uptime) and `diagnostics`.

`field.rate_changes` takes `uptime_fraction` from the two tests when both have it. Otherwise it compares producing-day rates and `notes` holds `downtime_not_seen` (neither has it) or `uptime_in_one_test_only`. `rate_state` takes the record's value unless one is passed. A pair with recorded uptime needs its relative error; a pair without ignores it.

## Rejections

| Code | Condition |
| --- | --- |
| `invalid_state` | An argument is not a `RateState` |
| `invalid_date`, `dates_out_of_order` | Not a date; the later state is not later |
| `invalid_displacement` | V outside its domain |
| `invalid_speed`, `invalid_rate`, `invalid_fraction` | N; g or d; w or u outside its domain |
| `invalid_option` | `diluent_injection` is not `below_pump`, `above_pump` or None |
| `no_net_crude` | q is not positive: a logarithm has no value. A shut well (u or N of 0) is refused by the domain of that field |
| `unknown_uptime` | Uptime in one state only |
| `invalid_error` | `relative_errors` lacks a field, has another one, or a value outside 0 to 1 |
| `unknown_cause`, `invalid_changes`, `mixed_rate_basis`, `cause_not_assessed` | Ranking: unknown `by`; empty or wrong mapping, or a non-finite value in it; both bases; an effect that was not computed |

## Cases and acceptance

[Cases](cases/changes.json) are synthetic. Expected rates and effects come from 50-digit `Decimal` products and logarithms in [`evaluate_changes.py`](../evaluation/evaluate_changes.py), which does not import Wellkit to write them; tolerance 1e-12 of the larger net rate. The tests also check the hand case in closed form, additivity and sign reversal on 1000 seeded pairs, and the errors against finite differences. The evaluation compares the errors with 20000 random draws at 2 % input error (within 5 %). No published solved case of this use and no measured well has checked it.

**Rival: one factor at a time.** In the hand case (V 2, N 100 to 150, E 0.8 to 0.6, w 0.2 to 0.4, no diluent; net 128 to 108) changing one factor at a time gives speed +36 to +64, efficiency −48 to −24 and water −48 to −24 bbl/d depending on the order. LMDI needs no order: +47.73, −33.87, −33.87. It is one convention among several; it is not the true causal share.

## Sources and decisions

- M. Al-lami and A. Török (2025), Decomposing Factors Influencing CO2 Emissions: A LMDI Approach Using Kaya Identity, Periodica Polytechnica Transportation Engineering 53(1), 7–15, [doi:10.3311/PPtr.37552](https://doi.org/10.3311/PPtr.37552). Opened: equations 4 to 7 print the additive formula. It applies it to emissions, not to wells.
- B. W. Ang (2005), The LMDI approach to decomposition analysis: a practical guide, Energy Policy 33, 867–871, [doi:10.1016/j.enpol.2003.10.010](https://doi.org/10.1016/j.enpol.2003.10.010). The original method paper; not opened.

Decisions of Wellkit: the product above and its nesting of water and diluent; refusal of zero net crude instead of the zero-value conventions of the LMDI literature; uptime as an optional declared factor; the diagnostics; diluent above the pump taken off the pumped liquid.
