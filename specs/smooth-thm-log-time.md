# Smooth transient hyperbolic decline and log-time diagnostics

## Smooth THM

`decline.SmoothTHM(q0_bbl_day=Q, decline_per_day=D0, final_b=B, telf_days=T)`
is a frozen experimental Python curve, [deprecated](../docs/stability.md#deprecated-decline-options):
use `SegmentedTHM`. It uses the segmented curve's
scalar elapsed-age interface. `rate(t)` returns surface bbl/d,
`cumulative(t)` and `volume(start, stop)` return surface bbl,
`D(t)` returns nominal decline in inverse days, and `beta(t)` and
`b(t)` are dimensionless. Q, D0 and T must be finite and positive,
B must be in [0, 2], ages must be finite and nonnegative, and the
half-open volume interval must have positive width.

[Fulford and Blasingame, SPE-167242](https://doi.org/10.2118/167242-MS),
equations 1–7 and Appendix B, define the loss ratio and Gompertz transition.
With natural logarithms, Euler's constant gamma, and early exponent 2:

```text
k = exp(gamma) / 1.5
z(t) = exp(exp(gamma) + k*(1 - t/T))
b(t) = B + (2-B)*(1 - exp(-z(t)))
D(t) = 1 / (1/D0 + integral(b(u), u=0..t))
beta(t) = t*D(t)
q(t) = Q * exp(-integral(D(u), u=0..t))
V(s,t) = integral(q(u), u=s..t)
```

The transition scale T is the nominal end of linear flow in days. The
Gompertz inflection is at 2.5 T. At zero age the curve has q=Q, D=D0,
beta=0 and cumulative=0. Its b(0) is the value of the Gompertz function
at zero, slightly below 2 unless B=2. At late ages b tends to B. For
B>0, D behaves as 1/(B t) and beta tends to 1/B. For B=0, D tends
to a positive constant and the late decline is asymptotically exponential.
B=2 reduces to constant-exponent Arps. As T tends to zero from above,
the curve approaches Arps at B for fixed positive age. Rate, nominal
decline, cumulative, beta and b are continuous through the transition.

The [pinned Petbox implementation and its tests][petbox-thm] use annual
effective secant decline, a selectable early exponent and optional
terminal controls. This curve takes nominal daily decline at age zero,
fixes the early exponent, and runs continuously through boundary-dominated
flow by default. See [General Arps and terminal THM options](petbox-decline-options.md)
for selectable exponents, annual secant conversion and terminal behavior.
Volumes integrate the requested interval directly. Very small rate or
volume can round to zero. Reject unrepresentable intermediates as
`numeric_range` and quadrature nonconvergence as `integration_failed`.
Input errors use `invalid_model`, `invalid_b`, `invalid_time` and
`invalid_interval`. The model assumes a single continuing decline from
age zero. No calibrated forecast uncertainty is supplied.
Numerical tolerance and field uncertainty are distinct.

## Log-time diagnostics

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
The smooth curve, like the segmented curve, is a Python-only model.

## Acceptance

Run `evaluation/evaluate_smooth_thm_log_time.py` against a wheel installed
outside the source tree. Its independent THM reference solves the
initial-value problem for reciprocal decline, log-rate and cumulative
by step-doubling classical Runge–Kutta. Closed-form Arps cases, short
intervals and local derivatives supply separate checks. The diagnostics
use exact geometric points, a log-linear signal, and polynomials on an
uneven log axis with explicit stencil expectations. The baseline fails
each feature check because the three requested routes are absent.

[petbox-thm]: https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/primary.py#L1398-L1717
[petbox-grid]: https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/base.py#L188-L208
[petbox-bourdet]: https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/bourdet.py#L30-L148
