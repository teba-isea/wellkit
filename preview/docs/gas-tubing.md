# Tubing pressure with free gas

Wellkit has its own stable function for flow with free gas, `tubing.gas_liquid_pressure`, with a different range and check: see the [gas-liquid tubing specification](../../specs/gas-liquid-tubing.md). This page is about the older preview function.

**Not in wellkit because** the ranges where the Beggs and Brill correlation was compared with measurements come from separate sets of data, one measured well supports it in tubing of common size, and its comparison holds no measurement of heavy oil with free gas in a vertical pipe. **It would come back with** measured pressures in tubing of 2 to 4 in with oil and gas, their fluid properties and temperatures.

`wellkit_preview.tubing.gas_tubing_pressure` takes the arguments of `wellkit.tubing.tubing_pressure`,
with a `GasFluidPoint` for each `FluidPoint`, and returns `GasTubingPressure`, with a profile of
`GasProfilePoint`. `Station` and `TubingSection` are those of Wellkit. It refuses with
`outside_gas_evidence` whatever leaves these ranges:

- liquid viscosity up to 6.557 cP
- tubing of 1 to 11.7 in
- liquid up to 14.3 ft/s and gas up to 98 ft/s, each as if it flowed alone

**A heavy oil with free gas has no answer here.** This comparison holds no measurement that says how wrong it would be. If you have a pressure curve from another source, pass it to `operating_points` as `outflow`.

The ranges join separate sets of measurements, so a well inside them can still be far from any. Read `diagnostics`:

- `tubing_size_rests_on_one_well`: gas flows in tubing between 1.5 and 3.82 in, which holds the common sizes. One measured well supports the answer there.
- `slow_liquid_under_fast_gas` and `large_acceleration`: the measured error was largest here.

The equations and the measured errors are in the [tubing specification](../../specs/tubing-flow.md),
and [evaluate_gas_tubing.py](../evaluation/evaluate_gas_tubing.py) repeats them.
