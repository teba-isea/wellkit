# What does the production forecast need to predict?

[Español](production-forecasting.es.md) · [Lab](README.md)

A well produced 300 bbl in 30 days. Both 10 bbl/d for 30 days and 20 bbl/d for 15 days give that total. Even with exact hours, dividing by producing time gives the average under the conditions that occurred. The rate under a different lift setting remains unknown.

| Engineering decision | Quantity | Independent check |
|---|---|---|
| Plan actual production | Surface oil delivered at the declared measurement point, bbl per calendar month, including downtime | Reconciled monthly total on the same allocation and revision basis |
| Compare operating plans | Monthly bbl conditional on a dated plan for lift, injection, outages and shared capacity | Verify which conditions occurred. Keep alternative plans as scenarios when they were never realized. |
| Assess well potential | Oil rate in bbl/d for a specified completion, pressure, lift, choke and test duration | Independent well test with comparable controls, stabilization, units and measurement uncertainty |

Use the [dated comparison](dca-comparison.md) for the first row. It scores exponential, rescaled and persistence forecasts separately. A [persistence-only result](../specs/monthly-comparison.md) keeps a reference for review after fit rejection. Count it separately from a successful fit. The other rows are research questions. The [NSTA guide on well potential](https://www.nstauthority.co.uk/media/jpxbl0r5/ukss-production-efficiency-section-guide-2026.pdf#page=28) illustrates the role of tested conditions and lift. Its field reporting convention is specific to that survey.

## Choose a test that can change a decision

Write a short [local study record](study-record.md) before changing a model.

1. **Failure and value.** Identify where the current forecast fails, who acts on it and the smallest useful reduction in error. Specify the population, phase, allocation, units, issue dates, horizon, tolerable harm, attempts and compute budget. Preserve zeros, missing values, outages and revisions as separate facts.
2. **Fair comparison.** Give each method the same information and intervention budget. Include calendar persistence, the current workflow with its stated fallback and a challenger suited to the failure. A [model shared across wells](https://doi.org/10.1016/j.ijforecast.2021.03.004) can compete with a curve fitted per well. Test the extra value of operational inputs by removing them from the same method. For external tools, require authorized forecasts with traceable inputs, versions and settings. Score manual edits separately.
3. **Time and independence.** At each [forecast origin](https://otexts.com/fpp3/toolbox.html#sec-tscv), enforce the [information available at issuance](https://otexts.com/fpp3/regression.html#ex-ante-versus-ex-post-forecasts) across **all** wells, including training targets, preprocessing and calibration. Use realized future operating days only for diagnosis. Disclose simulated lags. Freeze predictions before revealing outcomes. Reserve later periods and independent operating groups for confirmation. The evaluator owns the acceptance rules.
4. **Decision.** Report paired monthly absolute error by horizon, signed cumulative error (forecast minus actual), large losses, missing outcomes, abstentions and fallback coverage. Account for shared sites and repeated wells when quantifying uncertainty. Check interval coverage, both tails, width and [interval score](https://otexts.com/fpp3/toolbox.html#winkler-score) for each claimed target. Record runtime and review effort. Stop on failed criteria or exhausted budget. Confirm a frozen improvement independently within its demonstrated domain before proposing a [public change](../CONTRIBUTING.md).

## Test transfer by operating conditions

Three historical Venezuelan cases suggest different checks. They supply context for study design. Each requires its own dated observations before a performance claim.

- [Cerro Negro, Orinoco Belt](https://www.ogj.com/general-interest/companies/article/17220659/geologic-reality-altered-cerro-negro-development-scheme) mixed extra-heavy oil with condensate for transport. Reconcile undiluted oil and blend volumes before scoring.
- [Bachaquero Lago, Lake Maracaibo](https://www.osti.gov/etdeweb/servlets/purl/21008386#page=1) used cyclic steam injection. Distinguish injection, soak and production. Hold out entire cycles when testing transfer to a new cycle.
- [El Furrial, eastern Venezuela](https://www.searchanddiscovery.com/abstracts/html/1996/intl/abstracts/1324b.htm) used water injection for pressure maintenance. Test whether dated pressure and injection histories reduce error on held-out groups of connected wells.
