# Fetkovich type curves: closed circle, depletion stems and match

## Sources

- M. J. Fetkovich, *Decline Curve Analysis Using Type Curves*, SPE 4629, JPT, June 1980, pp. 1065-1077
  ([TAMU copy](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P648_17A/P648_17A_Lectures/20170412_P648_17A_Lec_18_SPE_004629_PA_%5BPDF%5D.pdf)):
  Eqs. 1-7 and 17-22, Figs. 1, 3 and 4, Tables 1-3.
- A. F. van Everdingen and W. Hurst (1949), T.P. 2732
  ([TAMU copy](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf)):
  Section VI (constant terminal pressure), Eq. VI-32 and Table II, p. 315.
- Talbot inversion as in Abate and Valko (2004), shared with the [finite aquifer](finite-aquifer.md).

## Model and units

A well of radius r_w at constant bottomhole pressure in the centre of a circle of radius r_e with no
flow across it; single-phase, slightly compressible, homogeneous; no skin beyond an effective well
radius and no storage. With t_D, q_D and Q_D on the wellbore radius, R = r_e/r_w,
A = (R^2 - 1)/2 and L = ln R - 1/2:

```text
t_Dd = t_D / (A L)      q_Dd = q_D L      Q_Dd = Q_D / A = integral of q_Dd d(t_Dd)
```

Q_Dd tends to 1: all the expandable fluid, c_t dp times the pore volume, is produced.

In Laplace space the rate is the reciprocal of s^2 times the sealed-circle pressure of the finite
aquifer (VEH Eq. VI-32), so its transform is reused. Below t_Dd = 0.02 it is inverted on a 32-point
fixed Talbot contour; from 0.02 the eigenvalue series is summed:

```text
J1(a R) Y0(a) - Y1(a R) J0(a) = 0
k = (J1(a R)^2 + Y1(a R)^2) / (J0(a)^2 + Y0(a)^2)      w = 2 k / (1 - k)
q_D = sum w exp(-a^2 t_D)      Q_D = A - sum w exp(-a^2 t_D) / a^2
```

At a root (J1(aR), Y1(aR)) is parallel to (J0(a), Y0(a)), so k equals J1(aR)^2/J0(a)^2. That quotient is
0/0 where J0(a) and J1(aR) vanish together (r_e/r_w = j_{1,m}/j_{0,n}, the first being 2.9173); the
moduli are never zero.

No root is missed. With J + iY = M exp(i theta), the equation is sin(theta0(a) - theta1(aR)) = 0, so
the roots are where p(a) = theta1(aR) - theta0(a) is a multiple of pi. p' is positive at every root, so
each level is crossed once, upwards: one root for each k from 0. Since x M1(x)^2 >= 2/pi, p' <= R and
roots are at least pi/R apart. The search uses cells of pi/(16 (R-1)) from below the first root and
checks the number found against floor(p/pi) at the end.

## The stem: `decline.FetkovichStem(re_over_rw, b=0)`

`rate_dd(t_dd)` and `cumulative_dd(t_dd)`, for 2 <= r_e/r_w <= 1e5, 1e-4 <= t_Dd <= 100 and
0 <= b <= 1. The printed plate covers r_e/r_w from 10.

- b = 0 is the closed-circle solution itself, and its cumulative is a material balance. It is not
  replaced by exp(-t_Dd), which it approaches only approximately: its late exponent in t_Dd is
  a1^2 A L, 1.08495 at r_e/r_w = 10 and 1.022 at 1e5.
- b > 0 follows the closed circle until, after t_Dd = 0.02, it comes down to the Arps curve
  (1 + b t_Dd)^(-1/b), and follows that curve from there (`junction_t_dd`). This junction is this
  library's definition of the overlaid plate (Fig. 4). It is continuous in time, and empirical: no
  single-phase closed circle declines hyperbolically.
- **The tail of a stem with b > 0 is not a material balance.** Its integral can exceed the fluid the
  circle holds (b = 1 diverges). `cumulative_dd` is refused with `beyond_reservoir_volume` once it
  passes 1; `rate_dd` remains the plate curve.
- As b tends to 0 from above, the stem tends smoothly to "closed circle, then exp(-t_Dd)", evaluated
  without loss down to the smallest float. That limit is not the b = 0 stem. The gap in rate,
  q(b -> 0+) / q(b = 0) - 1, depends on the ratio and on time:

  | r_e/r_w | t_Dd = 1 | t_Dd = 2 | t_Dd = 4 |
  | ---: | ---: | ---: | ---: |
  | 2 | 34 % | -15 % | -66 % |
  | 10 | 4.71 % | 13.99 % | 35 % |
  | 100 | 1.15 % | 6.78 % | 19 % |
  | 1000 | 0.46 % | 4.20 % | 12 % |
  | 10000 | 0.25 % | 3.03 % | 9 % |

  **Where it comes from.** SPE 4629 (Eqs. 20-21, Figs. 3-4) scales the closed circle so that it lies
  only approximately on the unit exponential: its late exponent in t_Dd is a1^2 A L, not 1. This
  library takes the exact circle at b = 0 and a unit Arps tail at b > 0, so the two do not meet.

  **What it does to a match.** For small drainage ratios a match with b > 0 can shift the fitted time
  scale, and so D_i, by several percent. In one synthetic case of the verification (r_e/r_w = 10.73,
  an Arps tail joined at the tangent, 1 % noise) the match converged with 0.88 % log RMSE and a time
  scale of 709 days (range 701 to 718) for a true 769 days. A range does not cover this difference
  of definition.

The infinite reservoir stays in `reservoir.radial_rate`, and the declared late branch in
`decline.fit_late`; both agree with the stem where their assumptions hold.

## The match: `decline.fit_fetkovich`

```text
fit_fetkovich(points, *, origin, cumulative=None, reservoir=None, rate_noise_fraction=0.02)
```

`origin` is the date production started at constant bottomhole pressure. `points` are 6 to 2000
`RatePoint` instantaneous surface rates (bbl/d), at distinct dates after it, the last elapsed time at
most 1e5 times the first. `cumulative` is optional `(date, bbl since origin)` pairs. Monthly volumes
are not instantaneous rates.

The match minimises the squared differences of logarithms (the distance on log-log paper), with equal
weights, over q_i, D_i, r_e/r_w from 10 to 1e5 and b. The closed circle (b = 0) and the stems with
b >= 0.001 are searched apart. r_e/r_w and b are continuous: a lattice is followed by descent, and
closed circles between 161 tabulated ones are interpolated in ln(r_e/r_w) (error in ln q_Dd at most
3e-4, below the smallest noise accepted). The same data are also matched to the infinite reservoir alone
and to the Arps stems alone.

A family explains the data when its least sum of squares is at most
`SSE_min + F(0.95; 1, n-4) s^2`, with `s^2 = max(SSE_min/(n-4), ln(1 + rate_noise_fraction^2))`.
The ranges use F(0.99), and are found by walking the profile of r_e/r_w and of b until the sum of
squares leaves that limit.

| `coverage` | Condition | Not given |
| --- | --- | --- |
| `transient_and_depletion` | neither the infinite reservoir nor Arps alone is accepted | nothing by coverage |
| `transient_only` | only the infinite reservoir is accepted | r_e/r_w, b, match points, drainage, oil in place |
| `depletion_only` | only Arps alone is accepted | r_e/r_w, permeability, skin, effective radius |
| `undetermined` | both are accepted | everything |

Each quantity is `None` or an `Estimate(value, low, high)`: the range of the accepted curves, with
`value` the best match, or `None` when the range is too wide: high over low above 3, b wider than
0.3, or skin wider than ln 3. `undetermined` names every quantity without a value.
`status` is `poor_match`, with nothing given, when the root mean square of the log differences
exceeds 0.25.

Each end of a range is widened by the resolution of the search (b 0.01, r_e/r_w 3 %, skin 0.01,
others 0.5 %), so no range has zero width. A transient-only fit takes k, skin and r_w' from the
infinite reservoir and from any closed circle that also explains the data.

`rate_match_bbl_day` is the rate at q_Dd = 1 (q_i) and `time_match_days` the time at t_Dd = 1 (1/D_i).
In depletion only, they and b span every curve that explains the data, closed circle or Arps, since
the data do not say which. Rates that follow an Arps curve from the start match no closed circle,
with the diagnostic `no_closed_circle_curve_matches`. `stem` is set when the coverage is both and
r_e/r_w and b have values.

### How often the ranges hold the truth

Measured on 420 synthetic cases: r_e/r_w and b off any grid, irregular dates, noise of 0, 1, 2 and 5 %
with the default `rate_noise_fraction`, curves generated apart from the library, 60 of them plain Arps.
Every quantity was inside its range in at least 96 % of the cases of every noise level and coverage,
and 99 % or more overall. This is a simulation under these assumptions, not a confidence level for
field data: skin that changes, shut-ins or changing bottomhole pressure are not in it.

## Physical results

`FetkovichReservoir` needs `thickness_ft`, `porosity`, `viscosity_cp`,
`total_compressibility_per_psi`, `formation_volume_factor_rb_stb`, `initial_pressure_psia`,
`bottomhole_pressure_psia`, `wellbore_radius_ft` and `water_saturation`, with
c_t (p_i - p_wf) at most 0.1. In md, ft, cP, psi, bbl and days, derived from SI
(C_q = 0.0070819 and C_t = 0.0063283; Fetkovich prints 1/141.3 and 0.00634):

```text
k    = q_i mu B L / (C_q h dp)
r_w' = sqrt(C_t k / (phi mu c_t D_i A L))        skin = ln(r_w / r_w')
r_e  = R r_w'          area = pi r_e^2 / 43560   OOIP = pi r_e^2 h phi (1 - S_w) / (5.615 B)
```

**Drainage radius, area and oil in place rest on single-phase flow, so they need b = 0.** They are
given only when a b = 0 curve explains the data and b has a value (range at most 0.3), computed from
the b = 0 curves alone, with the diagnostic `volume_assumes_single_phase`. Otherwise they are `None`
with `no_volume_unless_b_is_zero`. With depletion alone the pore volume is (q_i/D_i) B / (c_t dp) bbl.

k, skin and r_w' come from the transient: the infinite reservoir's rate and time scales, or the
transient part of the stem (which holds r_e/r_w through L). Other diagnostics:
`b_above_zero_is_empirical`, `beyond_closed_volume` (the matched stem with b > 0 has, within the data,
produced more than its circle holds: do not use its curve as a balance), `re_over_rw_at_search_limit`
and `no_reservoir_properties`.

A first call builds the tables (about 4 s); then a match takes 1 to 10 s for 60 to 2000 points.

## Evidence

- [mpmath cases](cases/fetkovich-type-curves.json), made by
  [evaluate_fetkovich_type_curves.py](../evaluation/evaluate_fetkovich_type_curves.py): own transform
  and inversion, r_e/r_w 2 to 1e5, t_Dd 0.001 to 2; installed values agree within 1e-8.
- 2590 further points over the whole domain, including every coincident zero of J0 and J1 up to the
  eighth and third, against an Euler inversion (t_Dd < 0.05) and a Chebyshev collocation of the radial
  equation with no Bessel function: within 1e-7. Over 5074 ratios the rate never rises, the cumulative
  never falls, and the step at the change of method is below 5e-10.
- VEH Table II, r_e/r_w 3.5 to 10: printed Q_D within 0.25 %; printed first roots give the late decline.
- SPE 4629 Table 2: q_Dd = 2.02 and 697 BOPD at one day.
- SPE 4629 Table 1 (East Side Coalinga from year 8.5): the printed exponential match, D = 0.200/yr and
  q_i = 58,824 bbl/yr, lies in the ranges. b is not determined by those eight rates.
- SPE 4629 Table 3, well 13: the printed match point gives kh = 40.5 md-ft. The well's rates are
  only plotted, so the test uses synthetic rates with that match point.
- Recovery of the Table 2 reservoir from rates with 2 % noise generated apart from the library.

## Not covered

Variable bottomhole pressure, gas pseudo-pressure, multiphase flow, fractured or non-circular
drainage, monthly volumes as input, and automatic detection of the start of production.
