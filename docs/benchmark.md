# Public benchmark

The benchmark is the fixed synthetic smoke suite in
[`evaluation/evaluate.py`](../evaluation/evaluate.py). It exercises the installed
public API across the stable and experimental modules and prints one JSON record
with protocol id `wellkit-public-v2`. It is a reproducibility check, not a field
uncertainty estimate.

## What the evaluator checks

- Protocol id: `wellkit-public-v2`.
- Every check records its `id`, `inputs`, `expected` value, `observed` value,
  `rel_tol`, `abs_tol` and `passed` flag.
- The relative tolerance is `1e-12` and the absolute tolerance is `0.0`. A zero
  reference requires exact zero; the tolerance is a numerical verification margin
  for well-scaled binary64 examples, not a physical uncertainty bound.
- A check that raises an exception or returns a non-finite or non-numeric value
  is recorded with `observed: null` and fails. Checks remain local so one failure
  does not stop the rest of the report.
- The suite covers series calendar rate conversion, exponential decline and
  monthly production comparison/persistence/rejection, typewell alignment and
  median forecast, IDW spatial interpolation, covered-volume integration, pattern
  injection allocation, isolated radial transit time, gas volume factor from
  supplied Z, and closed-tank reservoir states.

## Run against an installed wheel

From the repository root, build the wheel and install it into a clean environment
outside the checkout. On this machine that was:

```sh
uv build --wheel --out-dir /tmp/wellkit-bench/dist
uv venv /tmp/wellkit-bench/venv --python 3.11
uv pip install --python /tmp/wellkit-bench/venv/bin/python /tmp/wellkit-bench/dist/wellkit-0.6.0-py3-none-any.whl
cd /tmp/wellkit-bench
/tmp/wellkit-bench/venv/bin/python -I /path/to/wellkit/evaluation/evaluate.py
```

Use an absolute path to `evaluation/evaluate.py`; `-I` keeps the checkout and
`PYTHONPATH` out of the import path. The script exits with status 0 when every
check passes and 1 otherwise. Accessing experimental exports emits
`ExperimentalWarning` on stderr; that is expected and does not affect the JSON
result on stdout. Replace the Python version and temporary paths as appropriate
for your environment.

Run the separate [segmented THM evaluator](../evaluation/evaluate_segmented_thm.py)
in the same environment to check the fractional-day curve and modular monthly
fits. It uses independent quadrature and two synthetic recipe forecasts with
fixed tolerances. NumPy and SciPy are installed with the wheel.

```sh
/tmp/wellkit-bench/venv/bin/python -I /path/to/wellkit/evaluation/evaluate_segmented_thm.py
```

## Results (Wellkit 0.6.0)

Reproduced at the PR head on Python 3.11.15 using the installed wheel and the
`python -I /path/to/wellkit/evaluation/evaluate.py` command above.
Protocol `wellkit-public-v2`: **41/41 checks passed**;
overall `passed` is `true`.

| Check id | Expected | Observed | Result |
| --- | ---: | ---: | --- |
| `series.february_bbl_day` | 10 | 10.0 | pass |
| `decline.april_bbl` | 300 | 300.0 | pass |
| `production.fit_wape` | 0.11594202898550725 | 0.11594202898550725 | pass |
| `production.persistence_wape` | 0.32608695652173914 | 0.32608695652173914 | pass |
| `production.rejection_rate` | 0.5 | 0.5 | pass |
| `typewell.april_bbl` | 300 | 300.0 | pass |
| `spatial.idw.1.1` | 3.0 | 3.0 | pass |
| `spatial.idw.1.2` | 1.8 | 1.8 | pass |
| `spatial.idw.2.2` | 1.8 | 1.8 | pass |
| `spatial.idw.2.3` | 1.0 | 1.0000000000000002 | pass |
| `spatial.idw.2.4` | 0.5294117647058824 | 0.5294117647058824 | pass |
| `spatial.idw.4.4` | 0.5294117647058824 | 0.5294117647058824 | pass |
| `spatial.idw.4.5` | 0.2727272727272727 | 0.2727272727272727 | pass |
| `spatial.idw.4.6` | 0.13846153846153847 | 0.13846153846153852 | pass |
| `spatial.idw.4.7` | 0.06976744186046512 | 0.06976744186046513 | pass |
| `spatial.idw.4.8` | 0.03501945525291829 | 0.035019455252918295 | pass |
| `spatial.idw.8.8` | 0.03501945525291829 | 0.035019455252918295 | pass |
| `spatial.idw.8.9` | 0.017543859649122806 | 0.017543859649122806 | pass |
| `spatial.idw.8.10` | 0.00878048780487805 | 0.00878048780487805 | pass |
| `spatial.idw.8.11` | 0.004392386530014641 | 0.0043923865300146405 | pass |
| `spatial.idw.8.12` | 0.002196729314132292 | 0.0021967293141322932 | pass |
| `spatial.idw.8.13` | 0.0010984987184181618 | 0.0010984987184181625 | pass |
| `spatial.idw.8.14` | 0.000549282880683552 | 0.0005492828806835522 | pass |
| `spatial.idw.8.15` | 0.00027464982147761604 | 0.00027464982147761615 | pass |
| `spatial.idw.8.16` | 0.00013732700611868105 | 0.0001373270061186811 | pass |
| `spatial.covered_m3` | 6 | 6.0 | pass |
| `patterns.injection_m3` | 180 | 180.0 | pass |
| `sweep.radial_days` | 3 | 2.9999999999999996 | pass |
| `fluids.formation_volume_factor_rcf_scf` | 0.01039120980622318 | 0.010391209806223182 | pass |
| `reservoir.average_pressure_pa.0` | 20000000.0 | 20000000.0 | pass |
| `reservoir.rate_m3_per_s.0` | 0.01 | 0.01 | pass |
| `reservoir.cumulative_m3.0` | 0 | 0.0 | pass |
| `reservoir.average_pressure_pa.1` | 15000000.0 | 15000000.0 | pass |
| `reservoir.rate_m3_per_s.1` | 0.005 | 0.005 | pass |
| `reservoir.cumulative_m3.1` | 50.0 | 50.00000000000001 | pass |
| `reservoir.average_pressure_pa.2` | 12500000.0 | 12500000.0 | pass |
| `reservoir.rate_m3_per_s.2` | 0.0025 | 0.0025 | pass |
| `reservoir.cumulative_m3.2` | 75.0 | 75.00000000000001 | pass |
| `reservoir.average_pressure_pa.4` | 10625000.0 | 10625000.0 | pass |
| `reservoir.rate_m3_per_s.4` | 0.000625 | 0.000625 | pass |
| `reservoir.cumulative_m3.4` | 93.75 | 93.75000000000001 | pass |

The complete JSON report, including each check's inputs and `observed` value, is
produced by the command above and is not checked into the repository.

## Forecast bake-off (public data)

Forecast bake-off results on public data come from the private lab harness and
will be published here.

## Open gaps

These experimental specifications have open citation gaps. Some inherit
sources through linked contracts or cite a comparison without sourcing their
implemented policies.

- `specs/fetkovich-late-free-b.md`
- `specs/fetkovich-radial.md`
- `specs/grid-bilinear-resample.md`
- `specs/grid-contours.md` (comparison documentation covers ambiguity and open contours, while the implemented contour policies lack a primary source)
- `specs/grid-coverage-integral.md`
- `specs/grid-idw.md`
- `specs/grid-polygon-mask-area.md`
- `specs/grid-subtract-aligned.md`
- `specs/grid-thin-plate.md`
- `specs/pattern-aggregation.md`
- `specs/pattern-allocation.md`
- `specs/pattern-anisotropic-fronts.md`
- `specs/pattern-anisotropy.md`
- `specs/pattern-fronts.md`
- `specs/pattern-geometry.md`
- `specs/pattern-multiwell-time.md`
- `specs/pattern-streamlines.md`
- `specs/pattern-sweep-allocation.md`
- `specs/pattern-travel-time.md`
- `specs/pattern-weighted-allocation.md`
- `specs/pvt-oil-checked-state.md`
- `specs/pvt-physical-typecurve-fit.md`
- `specs/pvt-physical-typecurve-joint-fit.md`
- `specs/pvt-physical-typecurve-observables.md`
- `specs/pvt-pressure-schedules.md`
- `specs/pvt-pss-material-balance.md`
- `specs/pvt-pss-variable.md`
- `specs/pvt-vertical-pss.md`

Stable-module specs that carry the statement **Method defined by Wellkit**:
`specs/anchoring.md`, `specs/arps-monthly.md`, `specs/arps-schedule.md`, `specs/decline-rate-cum-active.md`, `specs/decline-rate-time-refinement.md`, `specs/forecast-limits.md`, `specs/series-calendar.md`, `specs/series-comparison.md`, `specs/series-discount.md`, `specs/series-interpolation.md`, `specs/series-numerics.md`, `specs/series-polynomial-fit.md`, `specs/series-reductions.md`, `specs/series-scaling.md`, `specs/typewell-alignment.md`, `specs/typewell-events.md`, `specs/typewell-forecast.md`, `specs/typewell-statistics.md`, `specs/workflow-controls.md`.
