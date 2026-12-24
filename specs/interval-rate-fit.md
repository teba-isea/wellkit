# Arps rate fitting on declared intervals

`wellkit.decline.fit_interval_rate` prepares one well's released
[interval history](interval-history.md) beginning at `history_start`. It fits
eligible active rates V/A in bbl/day against calendar midpoint ages in days.
The fitted `Arps` curve is anchored at `history_start`. Calendar age advances
through missing and shut-in periods.

Choose fixed b or b bounds in [0, 1]. A fixed-b fit needs at least three
eligible periods. A free-b fit needs at least four. Use Arps equations 10 and
13, `q(t) = q0 (1 + b D t)^(-1/b)` for b > 0 and
`q(t) = q0 exp(-D t)` for b = 0. The initial rate q0 is in bbl/day and
the initial nominal decline D is in inverse days.
[Arps (1945)](https://doi.org/10.2118/945228-G).

Keywords `start` and `stop` keep the periods inside [start, stop); a bound that
cuts a declared period is `invalid_window`. `as_of`, by default the cutoff, is the
last release date used, as in the [interval history](interval-history.md). `weights` are (period start, weight)
pairs, exactly one per usable period in the window; 0 excludes and None means all
1. Weights proportional to reported active days give the exposure weighting. The
raw residual is predicted midpoint rate minus measured active rate. The loss,
solver checks and free-b rule are those of
[historical monthly Arps](historical-rate-window.md#public-form). The
`IntervalRateFit` result records `status`, `model` (None when a free b is not an
ordinary answer), loss, period-based exclusions, retained midpoint observations
and weights, solver attempts and `free_b`.

Use one decline regime and intervals short relative to its decline time.
For production distributed uniformly across an interval of length L, the
leading relative difference between the full-interval mean and the
midpoint rate is approximately `(1 + b) (D_mid L)^2 / 24` for small
`D_mid L`, where `D_mid = D / (1 + b D t)` is nominal decline at the
midpoint. This follows from the second-order midpoint expansion and
`q''(t) / q(t) = (1 + b) D_mid^2`. Long intervals or uneven exposure can
bias the fitted parameters. Weights express fitting priorities and do
not quantify measurement uncertainty or forecast confidence.

The installed-package [expectation](../evaluation/evaluate_interval_rate.py)
recovers q0 = 900 bbl/day, D = 0.004/day and b = 0.6 from exact daily,
weekly and irregular midpoint samples. The longest sample is 45 days,
with initial D times L equal to 0.18.

## Evidence

These are curve-fitting and laboratory data, not well data. On 67 periods of 30
days the Ceres curve-fitting data recover the printed m = 0.291861 and
c = 0.131439 within 5e-5 and the printed final cost 1.056751, with b = 0
([Ceres tutorial](http://ceres-solver.org/nnls_tutorial.html); Ceres stops on its
function tolerance, short of the optimum in the fifth digit). The 154 points of
[NIST StRD Bennett5](https://www.itl.nist.gov/div898/strd/nls/data/LINKS/DATA/Bennett5.dat),
one day each at irregular days, recover the certified curve with b free in
[0, 1] within 1e-4 and its residual sum of squares within 1e-3; rounding x to
whole days moves the fifth digit.
