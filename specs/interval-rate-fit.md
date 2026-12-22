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

Pass `base_weight="uniform"` for equal importance or
`base_weight="active_days"` for importance proportional to reported
producing exposure. Normalize the weights to sum to the number of retained
periods. The raw residual is predicted midpoint rate minus measured active
rate. The fit uses the bounded ordinary or soft-L1 objective and solver
checks of [historical monthly Arps](historical-rate-window.md). The
`IntervalRateFit` result records period-based exclusions, retained midpoint
observations and weights, solver attempts and objective in squared rate
units.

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
