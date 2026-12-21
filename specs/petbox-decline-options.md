# General Arps and terminal THM options

Synthetic single-stream surface oil, forward elapsed days, rate in bbl/day
and volume in bbl. These experimental Python options extend
[Arps profiles](arps-profiles.md), [segmented THM](monthly-segmented-thm.md)
and [smooth THM](smooth-thm-log-time.md). Their existing defaults and
JSON contracts still apply. Numerical accuracy on synthetic cases does
not quantify reservoir, parameter or forecast uncertainty.

## General fractional Arps

`decline.GeneralArpsProfile(anchor, q0_bbl_day, decline_per_day, b,
segments=(), end_days=None)` takes keyword-only optional inputs.
Each `ArpsSegment(at_days, *, q0_bbl_day=None, decline_per_day=None, b=None)`
starts at a strictly increasing positive day, before any finite endpoint.
Absent rate and nominal decline inherit their left limits and absent b
inherits the previous exponent. Input floats must be finite. Nonzero D and
nonzero b share a sign, b=0 can accompany either sign, and flat D requires
b=0. Initial zero rate requires D=b=0. An explicit zero-rate splice sets
D=b=0 and rejects conflicting explicit values. A positive restart from
zero requires explicit D. All rates are nonnegative. No time before the
anchor is supported.

Use the Arps rate and decline equations and interval integral in
[Arps profiles](arps-profiles.md), with local age inside each segment.
Rate and diagnostic values are right-continuous at knots. Cumulative is
continuous even across rate resets. `diagnostics_at_days` reports nominal
D, global-age beta=t*D and the local b (undefined as `None` when D=0).
Date, elapsed-day, volume and endpoint semantics follow `ArpsProfile`.

`time_at_rate` searches forward across all active segment windows. Include
the left edge, exclude the right edge at a splice, and include an explicit
profile endpoint. Return the sole hit, including an exact knot. Use
`ambiguous_rate` for multiple hits, `flat_rate` for an attained plateau,
`unreachable_rate` for no hit and `invalid_rate` for negative or nonfinite
targets. Zero can be attained on a shut-in plateau. An asymptote or a skipped
rate at a jump does not count. If an interior answer rounds onto a boundary
or exceeds floating-point range, use `numeric_range`. Flat takes precedence
over multiple isolated hits. The original `ArpsProfile.time_at_rate`
retains its monotone-only contract.

`parameter_descriptors()` on both profiles and the segment record returns
immutable `ArpsParameter` entries with name, unit and domain. These
describe Wellkit's validation, including relational conditions, with no
random generator or optimizer-bound inference. [Petbox 2.3.1 general
segments and inverse][petbox] supply the comparison. Petbox's general
segment decline inputs are annual secant, its inverse can extrapolate before
zero and returns the earliest match. Convert decline explicitly per segment
using `convert_decline` if adapting those inputs. With a signed nominal
exponential Wellkit permits b=0 and negative D. A terminal exponential
can be specified by an explicit segment or by the original constrained
profile's floor for that profile's supported domain.

## THM inputs and terminals

Both THM curves accept keyword-only `initial_b=2` and `terminal=None`.
Inputs require (0 \le b_f \le b_i \le 2), positive rate, nominal daily
initial decline and transition age. `from_annual_secant(q0_bbl_day=...,
annual_secant=..., initial_b=..., final_b=..., telf_days=..., terminal=...)`
converts an effective fraction in (0,1) via
`D0=expm1(-bi*log1p(-annual_secant))/(bi*365.25)`. At bi=0 use
`-log1p(-annual_secant)/365.25`. The divisor is 365.25 fixed days.
This conversion uses the declared bi, including for the smooth law whose
instantaneous b at zero can differ.

- `THMHyperbolicTerminal(at_days=..., b=...)` requires at_days >= T and
  0 <= b <= bf. Convert source terminal years by multiplying by 365.25.
  The segmented model uses the declared age at or after (e+1)T, and 7T
  when the declared age is earlier, following Petbox's segmented convention.
  A coincident third knot contains the new exponent once. The smooth
  model uses the requested age. Both inherit q and D at the active knot.
- `THMExponentialTerminal(annual_tangent=...)` uses a fraction in (0,1)
  converted as `floor=-log1p(-annual_tangent)/365.25`. Segmented THM
  starts the exponential when the last hyperbolic segment would first
  reach the floor. If the floor is already met or exceeded at the third
  knot, or bf=0, it starts there with the inherited D. This reproduces
  the source's continuity-preserving collapse and the declared floor can
  differ from that inherited D. Smooth THM follows the floor at the first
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
