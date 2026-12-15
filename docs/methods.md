# From a question to a result

**English** · [Español](methods.es.md) · [Back to the README](../README.md)

[Monthly forecast](../examples/production_forecast.py) · [Cohort calendar](../examples/typewell_calendar.py) · [Closed tank](../examples/closed_tank.py) · [Gas state](../examples/gas_state.py) · [Covered volume](../examples/mapped_volume.py) · [Pattern reconciliation](../examples/pattern_balance.py) · [Radial travel](../examples/radial_transit.py)

## What might this well produce, and how does it compare with similar wells?

Start with one well’s measured oil volumes. The [monthly Arps walkthrough](arps-monthly.md) fits the example history and forecasts barrels for each future month and the rate at its close. The fit needs at least three complete months with positive volumes. An unreported month stays a gap. A measured zero inside the fit window rules out this fit.

See [methods for monthly production forecasts](production-methods.md) for persistence, recency weighting, operating-hours scenarios and calibration from past forecast errors.

Take the well’s history, forecast its production, then compare its monthly barrels with those of a group you choose. In your script, choose a starting month for each completion (the producing part of a well). Align the records by months since that start and apply the same units and normalization to both sides. For each month with enough contributing records, compare the well’s monthly volume with the group median or percentiles. The group describes observed variation. Its percentiles do not give a confidence interval for the forecast. Group selection and the end-to-end comparison belong in your script. [Aligning monthly records (Spanish)](../specs/typewell-alignment.md) · [Group percentiles (Spanish)](../specs/typewell-statistics.md)

## Where do maps differ, and how far might injected fluid travel?

Subtract two grids of the same quantity to locate changes cell by cell. Their coordinates, coordinate reference system and units must match. For distances between wells, use projected x/y coordinates in a common system with compatible units. Project latitude and longitude before calculating planar distances. [Grid differences (Spanish)](../specs/grid-subtract-aligned.md) · [Planar distances (Spanish)](../specs/pattern-geometry.md)

For an isolated injector, take two positive radii from the well and supply layer thickness, porosity and a constant injection rate at reservoir conditions. The radial model estimates how long a fluid particle takes to travel outward between those radii. You can vary the rate to compare travel times for the same rock. This scenario assumes uniform rock and one incompressible fluid. Predicting water arrival at a producing well requires more information than this calculation provides. [Radial travel time (Spanish)](../specs/pattern-travel-time.md)

## How dense is the gas, and how might reservoir pressure change?

For gas density, supply absolute pressure, absolute temperature, molar mass and the gas compressibility factor Z at that state. To compare densities at two pressures, supply the appropriate Z for each. [Gas properties and units (Spanish)](../specs/pvt-gas-transport.md)

For a pressure forecast, start separately with a closed reservoir containing a single fluid phase. Supply initial reservoir pressure, fixed flowing pressure at the well, storage, productivity and elapsed time. The model returns average reservoir pressure, production rate and cumulative volume. Storage and productivity remain constant in this model. A density calculation alone does not supply those inputs. [Closed-reservoir material balance (Spanish)](../specs/pvt-pss-material-balance.md)

## Keep dates and units comparable

Use actual calendar days to turn monthly barrels into an average daily rate. When normalizing records, choose and record a common basis. For a change of units by multiplication, supply the conversion factor explicitly. A change between surface and reservoir volumes also requires the fluid properties at the relevant conditions. [Calendar periods (Spanish)](../specs/series-calendar.md) · [Scaling and units (Spanish)](../specs/series-scaling.md)

The [Python API reference](python-api/README.md) lists the public modules.
