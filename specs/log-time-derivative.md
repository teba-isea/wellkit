# Log-time grid and Bourdet derivative

`series.log_time_grid(start, stop, *, count)` returns a tuple of strictly
increasing float times retaining both supplied endpoints. Require finite
positive start < stop and an integer count >= 2. For interior index i,
the mathematical point is `start * (stop/start)**(i/(count-1))`. Equal
log spacing is independent of log base. Times retain the input unit.
When float resolution cannot represent strictly increasing points,
raise `numeric_range`. Invalid bounds and count use `invalid_time`
and `invalid_count`. The [pinned Petbox grid][petbox-grid] uses a base-10
NumPy grid with defaults. Here the domain and count are explicit.
The grid definition is stable in Python and JSON. It is deterministic with
binary64 rounding of intermediate points. Its unit is chosen by the caller
and used consistently at both endpoints.

`series.bourdet_derivative(times, values, *, smoothing_decades)` returns
a tuple of derivatives at the supplied sample times. Inputs are paired,
one-dimensional iterables of at least two finite observations. Times
are strictly increasing and strictly positive. Values may have either
sign and keep their original units. Define x=ln(time) in a consistent
time unit. For a left neighbor j and right neighbor k, apply
[Bourdet, Ayoub and Pirard, SPE-12777, equation 8](https://doi.org/10.2118/12777-PA).

```text
hL = ln(t_i/t_j)
hR = ln(t_k/t_i)
sL = (y_i - y_j)/hL
sR = (y_k - y_i)/hR
dy/dln(t) = (hR*sL + hL*sR)/(hL+hR)
```

The finite nonnegative smoothing distance is in log10 decades.
Zero uses adjacent points. On each side choose the nearest observation
at least that far away, with comparisons in floating point. If a side
has observations but none that far away, use the outermost observation
on that side. At the two endpoints use the one available secant. This
defines both threshold ties and wide windows. The [pinned Petbox
derivative and its tests][petbox-bourdet] also use a window in decades
and default to differentiation with respect to natural log of time.
Petbox exposes additional axis switches and its search uses different
inclusivity on the two sides. In Wellkit one decade is ln(10) on the
natural-log axis. A derivative per decade is ln(10) times the returned
value. Smoothing can obscure a flow transition and endpoint derivatives
are only one-sided estimates. No uncertainty interval is inferred.
Shape and value errors use `invalid_samples`, time errors use
`invalid_time`, invalid windows use `invalid_smoothing`, and
unrepresentable derivatives use `numeric_range`.

`wellkit.call("series.bourdet_derivative", request)` is method contract version
1. The published check is Table 1 of SPE-12777 (superposition time, pressure
change in psi and the derivative for L = 0 and L = 0.1), read through the
[MIT-licensed transcription in petbox-dev/dca](https://github.com/petbox-dev/dca/blob/master/docs/bourdet_validation.py).
The SPE paper itself was not read. The paper's L is in natural log units, so
L = 0.1 is `smoothing_decades=0.1/ln(10)`, with `times=exp(superposition time)`.
Over the 102 interior rows, 100 (L = 0) and 99 (L = 0.1) agree within 0.1 %.
With the printed rounding (pressure 0.005 psi, time 0.000005) propagated through
the stencil, all interior rows agree except those from 0.25 to 0.333 h for
L = 0, where the largest difference is 0.32 psi (0.17 %), and from 0.229 to
0.333 h for L = 0.1, also at most 0.32 psi. The cause of that difference was not found.
The test copies the last 15 rows. On y = A ln(t) + B the derivative is A at
every point to binary64 rounding.

`log_time_grid` and `bourdet_derivative` are stable and have named JSON
operations. Their float tuples can be serialized by Wellkit's JSON value API.

## Acceptance

Run `evaluation/evaluate_log_time.py` against a wheel installed
outside the source tree. The diagnostics use exact geometric points, a
log-linear signal, and polynomials on an uneven log axis with explicit
stencil expectations.

[petbox-grid]: https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/base.py#L188-L208
[petbox-bourdet]: https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/bourdet.py#L30-L148
