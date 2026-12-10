# Choose a method by task

**English** · [Español](methods.es.md) · [Back to the README](../README.md)

| What do you want to do? | What goes in and what comes out | Where to start |
| --- | --- | --- |
| How much oil might one well produce next month? | Fit an exponential Arps decline curve to monthly oil volumes. The forecast gives barrels per month and the rate at each month’s close. | [Forecast with your own data](arps-monthly.md) |
| How does production vary across wells? | Supply production values in the same units, grouped by completion (the producing part of a well) and month since a chosen starting point. Set the minimum number of completions per month. The method returns monthly production percentiles for months with sufficient coverage. | [Monthly percentiles (Spanish)](../specs/typewell-statistics.md) |
| Where do two maps differ? | Supply two regular grids with matching coordinates, coordinate reference system and units to get the difference at each comparable cell. | [Subtract aligned grids (Spanish)](../specs/grid-subtract-aligned.md) |
| What area does a group of wells cover? | Supply well locations as projected x/y coordinates in a common coordinate system and compatible units. The method calculates the group’s outline, area and distances. Project latitude/longitude before using this planar method. | [Planar well geometry (Spanish)](../specs/pattern-geometry.md) |
| How do I compare daily rates across months of different lengths? | Supply a monthly volume and its calendar period. Dividing by the actual number of days gives the average daily rate. | [Calendar calculations (Spanish)](../specs/series-calendar.md) |
| How do pressure and production change in a closed reservoir? | For a single fluid phase, supply initial reservoir pressure, fixed flowing pressure, constant productivity and storage, and elapsed time. The model gives average reservoir pressure, rate and cumulative production. | [Closed-reservoir material balance (Spanish)](../specs/pvt-pss-material-balance.md) |

Each task above has a public Python route. The [Python API reference](python-api/README.md) lists all eight modules.
