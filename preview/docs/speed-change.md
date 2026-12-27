# Speed change of a progressing cavity pump

**Not in wellkit because** its accuracy is not validated: no measurement shows that it does better than the proportional rule. **It would come back with** past speed changes with rate and intake pressure measured before and after, showing it beats the proportional rule, decreases of speed included.

`wellkit_preview.pcp` has `speed_change`, `calibrate_speed_change`, `pair_speed_changes` and `speed_test` with their records. From the last test of a well and a new speed they estimate intake pressure and rate; they never choose a speed, size a pump or name a cause. No public evidence of accuracy is given: the rate gain over the proportional rule, and any prediction for a decrease of speed, are not validated. No published worked case was found, so the numbers are checked against closed forms and an independent bisection only. There is no field question over a table of wells.

## Inputs

Speed in rpm, above 0. Rate is oil plus water in STB/d with any diluent taken off, above 0. The diluent rate is in STB/d, 0 without any, and `diluent_injection` is `below_pump` (it goes through the pump) or `above_pump` (it joins the stream after it), as in [pcp performance](../../specs/pcp-performance.md); neither has a default. Intake pressure in psia, above 0. Volumetric efficiency is a fraction above 0: the liquid through the pump, diluent below it included, over pump constant times speed (see [pcp performance](../../specs/pcp-performance.md)). Values above 1 are computed as 1; above 1.5 they are refused as a percent. Reservoir pressure is in psia, above the intake pressure of the test, at the same datum as that pressure. A past change holds a well name, the test before, the new speed, the measured rate and intake pressure and whether the diluent rate changed. `level` is strictly between 0 and 1 and is 0.8 unless given. A limit is a lowest intake pressure in psia.

## Rules

With rate q0, intake pressure p0, speed N0, efficiency E and new speed N1:

```text
q  = J (Pr - p)                      straight-line inflow
q  = C N p / (p + G)                 pump
G  = p0 (1 - E) / E                  from the test
A  = (N1/N0) (Pr - p0) (p0 + G) / p0
B  = A + G - Pr
p1 = [-B + sqrt(B^2 + 4 Pr G)] / 2   written 2 Pr G / [B + sqrt(B^2 + 4 Pr G)] when B > 0
q1 = q0 (Pr - p1) / (Pr - p0)
proportional rate = q0 N1 / N0
```

With a diluent rate D that enters below the pump, held constant, the pump lifts q + D. Then A is multiplied by (q0 + D) / q0 and Pr, in B and in the root, is replaced by Pr + D (Pr - p0) / q0; q1 stays as above. A speed at which the pump does not lift more than D (p1 at or above Pr) is refused. Diluent above the pump does not enter the equations. In a mass balance this is `C N p / (p + G) = J (Pr - p) + D`.

`J` and the pump constant `C` cancel. The inflow and displacement relations are the standard definitions. The pump term is derived by Wellkit from Boyle's law (a cavity takes liquid plus a fixed amount of free gas per barrel of liquid) and is not taken from a paper.

**Assumptions.** Same pump, completion, water cut, diluent rate and reservoir pressure, and a new stabilised state. Gas takes all of the shortfall against displacement: in a worn pump with little gas the slip is read as gas and the rate gain comes out too small. Gas leaving solution and changes of gas separation at the intake are ignored. Inflow is a straight line.

**Shortfall read as slip.** The test cannot tell gas from slip, so the same change is also computed with all of the shortfall as a slip that does not change with speed or pressure:

```text
q1 + D = (q0 + D) (N1/N0 - (1 - E)) / E         with E above 1 computed as 1
p1     = Pr - (Pr - p0) q1 / q0
```

When q1 is 0 or less, the slip rate is 0 and its pressure Pr. When p1 would be negative, it is 0 and the rate is q0 Pr / (Pr - p0). `low_efficiency` marks E below 0.7 (a convention of Wellkit).

**Curved inflow.** Both readings are also solved with the inflow of [well inflow](../../specs/well-inflow.md): a straight line above a bubblepoint pressure and the curve of Vogel below it, scaled through the test. The gas reading balances the pump of the model against that curve; the slip reading inverts it at the slip rate. Both by bisection. The caller declares `inflow`: `straight_line`, or `vogel` with `bubblepoint_pressure_psia`. Not declared, the two shapes are read, the curve being Vogel alone (bubblepoint at the reservoir pressure), which gives the lowest pressure for an increase of speed. A bubblepoint given without `inflow` replaces Vogel alone by the composite curve. Above the bubblepoint that curve is the straight line, so with a bubblepoint at or below the test pressure and both straight-line readings no curve is read. The unfavourable intake pressure is the lowest reading considered and `unfavourable_reading` names it; `near_pumped_off` uses it. The intake pressure, the coupled rate, their ranges and the calibrated reservoir pressure stay those of the straight line. The readings are not proven bounds: slip that grows with the pump differential pressure can end above both, and other changes in the well can end below them. Vogel's curve was fitted to light oil under solution-gas drive and is not shown for heavy oil.

**Reservoir pressure** is declared, or calibrated from past changes: the value from 100 to 5000 psia in steps of 10 with the least mean absolute error of intake pressure. It is an effective value of this model, not a measurement. The pressure answer depends on it: as it rises the same change of rate asks for less drawdown relative to the reservoir. Run two values to see the effect on your well. Calibration needs at least 10 changes of 5 wells, a convention of Wellkit. It is refused when the best value is the floor of the search: the past changes then show no pressure response.

**Ranges** follow split conformal prediction. Each past change is predicted with a reservoir pressure calibrated without its well; a declared pressure is used as it is. With `n` sorted errors, the limits are positions `k` and `n + 1 - k`, `k = floor((n + 1)(1 - level) / 2)`. Rate errors are `ln(measured / predicted)`, pressure errors `measured - predicted`. When `k < 1` (fewer than 9 errors at 0.8) there is no range and `no_range_reason` says so. The range is taken from errors and is not centred: when past changes tended to fall short, the central value can lie outside it. Coverage holds only if the new change is like the past ones. The pressure range is cut to 0 and the reservoir pressure; when it lies wholly outside, none is given (`pressure_range_outside_bounds`). With fewer than 5 wells behind a range the result says `range_from_few_wells`. The range does not widen with the size of the speed change. A past change that starts at or above the reservoir pressure is predicted as proportional rate and unchanged pressure.

**Limit.** The statement has three values: `above` when every reading considered is at or above the limit, `below` when every one is under it, `depends` otherwise. `above` is not a guarantee. A depending answer names what decides, `shortfall` (gas or slip within one shape) and `inflow` (the two shapes differ), and the measurement that settles each: `test_at_a_second_speed` (rate and intake pressure) for the shortfall, `bubblepoint_pressure` for the shape, or the second speed again when the bubblepoint is already given. `range_below_limit` says whether the low end of the range of the intake pressure is under the limit. The frequency counts past changes in the same direction: the share whose ratio of measured to starting intake pressure, applied to p0, is below the limit. It comes with its two counts and is None without such a change.

**Pairs.** `pair_speed_changes` pairs consecutive tests of a well. The first failing condition names the exclusion: `same_date` (a date of the pair holds two tests), `too_far_apart`, `pump_changed`, `speed_change_too_small`, `missing_intake_pressure`, `missing_efficiency`, `missing_diluent_rate`, `missing_diluent_injection` (a diluent above 0 without its place), `diluent_injection_changed`. It does not check stabilisation, water cut or reservoir pressure.

### From test records

`speed_test` takes a `pumped_test.PumpedWellTest`. `efficiency_from` is `reported`, or `pump_constant`: (liquid without diluent, plus diluent when it enters below the pump) over constant times speed. Gauge intake pressure needs `atmospheric_pressure_psi` (`unknown_atmospheric_pressure`). Without diluent the injection place is taken as above, which changes nothing. A different pump constant counts as a different pump when pairing. A missing reading is refused (`missing_value`).

## Outputs

`SpeedChange` holds the proportional rate (headline), the coupled rate with a note, the intake pressure, their ranges or the reason there is none, the reservoir pressure used and its source, the slip reading (rate and intake pressure), the two readings on curved inflow, the unfavourable intake pressure and its name, the limit check and the diagnostics: `low_efficiency`, `limit_depends_on_shortfall_reading`, `limit_depends_on_inflow`, `efficiency_above_one`, `near_pumped_off` (below 14.7 psia), `pressure_gain_not_shown_for_decrease`, `speed_ratio_outside_history`, `diluent_changed_in_history`, `past_change_above_reservoir_pressure`, `calibration_at_search_limit`, `pressure_range_outside_bounds`, `range_from_few_wells`.

## Rejections

`invalid_speed`, `invalid_rate`, `invalid_pressure`, `invalid_fraction`, `invalid_level`, `invalid_limit`, `invalid_option`, `invalid_state`, `invalid_date`, `invalid_past_changes`, `too_few_past_changes`, `unknown_reservoir_pressure`, `reservoir_pressure_not_above_intake`, `no_pressure_response`, `no_inflow_at_speed`, `numeric_range`.

## Cases

[Cases](../specs/cases/speed-change.json) are synthetic closed forms, to 1e-6 relative (the rate limit to 1e-3). [The tests](../tests/test_speed_change.py) run them. [The evaluation](../evaluation/evaluate_speed_change.py) solves the balance by bisection in Decimal and compares the installed package over a grid. Example: [speed_change.py](../examples/speed_change.py).

## Sources and decisions

- J. Lei, M. G'Sell, A. Rinaldo, R. J. Tibshirani and L. Wasserman, "Distribution-Free Predictive Inference for Regression", JASA 113, 2018, [doi](https://doi.org/10.1080/01621459.2017.1307116): split conformal prediction. Not opened.
- J. V. Vogel, "Inflow Performance Relationships for Solution-Gas Drive Wells", JPT, January 1968: its curve is not used here. Not opened.

Decisions of Wellkit: the pump term, the search grid, the minimum history, the proportional rate as headline, no modelled probability.
