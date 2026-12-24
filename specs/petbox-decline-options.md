# General Arps and terminal THM options

Synthetic single-stream surface oil, forward elapsed days, rate in bbl/day
and volume in bbl. On segmented THM the options described here are stable. Smooth THM is
[deprecated](../docs/stability.md#deprecated-decline-options). They extend
[Arps profiles](arps-profiles.md), [segmented THM](monthly-segmented-thm.md)
and [smooth THM](smooth-thm-log-time.md). Their existing defaults and
JSON contracts still apply. Numerical accuracy on synthetic cases does
not quantify reservoir, parameter or forecast uncertainty.

## General fractional Arps

Segments, shut-ins, restarts, signed decline and the inverse are now part of the
stable `decline.ArpsProfile`; see [Arps profiles](arps-profiles.md). [Petbox
2.3.1 general segments and inverse][petbox] supply a cross-check. Petbox's
segment decline inputs are annual secant, its inverse can extrapolate before
zero and returns the earliest match. Convert decline explicitly per segment
using `convert_decline` if adapting those inputs.

## THM inputs and terminals

Both THM curves accept keyword-only `initial_b=2` and `terminal=None`.
Inputs require `0 <= bf <= bi <= 2`, positive rate, nominal daily
initial decline and transition age. `from_annual_secant(q0_bbl_day=...,
annual_secant=..., initial_b=..., final_b=..., telf_days=..., terminal=...)`
converts an effective fraction in (0,1) via
`D0=expm1(-bi*log1p(-annual_secant))/(bi*365.25)`. At bi=0 use
`-log1p(-annual_secant)/365.25`. The divisor is 365.25 fixed days.
This conversion uses the declared bi, including for the smooth law whose
instantaneous b at zero can differ.

- `THMHyperbolicTerminal(at_days=..., b=...)` requires at_days >= T and
  0 <= b <= bf. Convert source terminal years by multiplying by 365.25.
  The segmented model requires `at_days >= (e+1)*T`, where its last segment
  starts, and otherwise raises `invalid_terminal` with that limit.
  A coincident third knot contains the new exponent once. The smooth
  model uses the requested age. Both inherit q and D at the active knot.
- `THMExponentialTerminal(annual_tangent=...)` uses a fraction in (0,1)
  converted as `floor=-log1p(-annual_tangent)/365.25`. Segmented THM
  starts the exponential when the last hyperbolic segment would first
  reach the floor. A floor above the decline at the third knot raises
  `invalid_terminal_decline` with that decline as the limit. With bf=0 the
  decline stays constant after the third knot, so a lower floor is never
  reached and changes nothing. Smooth THM follows the floor at the first
  finite intersection, using the unmodified transient before that age.
  A floor equal to D0 takes effect at zero. A floor above D0 is rejected
  with `invalid_terminal_decline` to preserve the specified initial D.
  A floor at or below a smooth asymptote is never active at finite age,
  except when equal to D0. Other malformed terminal options use
  `invalid_terminal`.

Segmented exponents are (bi, bi-(bi-bf)/e, bf). Use the same segment
equations as the three-branch approximation, with the actual terminal
phase included in `knots_days`. `D`, `beta` and `b` report local
decline, global age times decline, and exponent. Smooth THM replaces 2
with bi in the Gompertz law in [SPE-167242, equations 5–7][spe] and
integrates D for rate and rate for volume. `terminal_start_days`
reports the active smooth knot or `None`. Diagnostics select the
right-hand exponent at the terminal knot. q, D, beta and cumulative
are continuous; an exponent can jump. Compare smooth outputs with
Petbox's `transient_*` methods. Its inherited interval volume uses the
segmented cumulative, so transient interval volume is compared against
differences of `transient_cum`. The pinned smooth hyperbolic exponent
switches strictly after its knot; this library uses the right-hand value
at the exact knot. Positive T is required for both Wellkit families.

### Terminals before the last segment

The author's two programs disagree on a timed terminal that starts before
(e+1)T: the workbook's code ignores it, and Petbox 2.3.1 moves it to 7T.
Petbox also accepts a floor above the decline at the third knot and starts
the exponential there with the inherited decline, so the declared floor does
not hold. No source read settles either case, so the segmented curve refuses
both instead of changing what was declared.

### Published evidence of the terminals

The values are in [the case file](cases/decline-promotion.json).

- The [author's workbook](https://github.com/dsfulf/thm-excel) stores the rate and
  cumulative of a curve with bi = 2, bf = 1.38, T = 31 days and a timed terminal
  with b = 0 at 5.7 years. The curve agrees within 1.2e-14 on all 200 rows. Eight
  rows are kept as cases. The workbook covers no other terminal.
- [Rfour Energy, Example 2](https://rfourenergy.com/blog/arps-dca-practical-guide)
  prints 378 bbl/d and an EUR of 696,000 bbl for b = 2 changing to 0.5 at one
  year. Example 4 and Table 6 print the switch to 8 % per year, the EUR and the
  life for b = 0.5, 0.9 and 1.3. These are the worked values of a company page,
  not of a reviewed paper, and use a single hyperbolic segment before the terminal.

[A comparison](../evaluation/compare_decline_promotion.py) runs petbox-dca 2.3.1
and pyResToolbox 3.10.3 on these cases. petbox-dca agrees with the workbook rows
as closely as Wellkit, and both libraries agree with Wellkit on the printed EURs.
pyResToolbox joins two segments at T instead of the author's three, so on the
workbook curve its rate is 5 to 10 % lower from day 188.

[SPE-167242][spe] was not read. The equations come from the author's workbook,
its code and the open Petbox source.

## Calendar fit

`production.MonthlyTHM(..., gaps="skip")` opts into missing selected months,
including missing manual endpoint months. Fit the observed calendar
midpoints with the first actually used midpoint as age zero. Missing
months add elapsed time, contribute no residual and are distinct from
measured zeros. The default `gaps="reject"` and `THMRecipeP` still reject
gaps, with the fixed P objective, perturbation and selection unchanged.
Gap handling belongs to the monthly adapter. Terminal options belong to
curve construction, with no new terminal parameters estimated by the fit.

## Verification

`evaluation/evaluate_petbox_decline_options.py` checks the installed
public API against closed-form Arps rates and independent numerical
integration or differential equations. The optional source cross-check
uses Petbox 2.3.1 at commit `a37d1506c175707c7dfdc8cc7505f6a35d37efab`
from a separate checkout on the evaluation import path. The supported
scalar cases and their tolerances do not establish package-wide parity,
optimization equivalence or historical equivalence.

[petbox]: https://github.com/petbox-dev/dca/blob/a37d1506c175707c7dfdc8cc7505f6a35d37efab/petbox/dca/primary.py
[spe]: https://doi.org/10.2118/167242-MS
