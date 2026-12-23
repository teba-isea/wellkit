# Oil state with checked external Bg

## Status and scope

Contract `pvt-oil-checked-state/v1`. It composes the public APIs of
[equilibrium #68](pvt-oil-equilibrium.md) and [transport #73](pvt-oil-transport.md),
without modifying them. It brings to production the Bg metadata check that
[#91](pvt-oil-reference-checks.md) performed only in tests. The result contains
Pb/Rs/Bo/co and dead/live viscosities, plus derivatives and their explicit side.

## Inputs

```python
from wellkit.fluids import BlackOil, FreeGasVolumeFactor, oil, oil_bubblepoint

fluid = BlackOil(
    temperature_f=150, stock_tank_api=35, gas_specific_gravity=.75,
    solution_gor_at_bubblepoint_scf_stb=600,
)
# Synthetic value declared by the caller.
bg = FreeGasVolumeFactor(
    formation_volume_factor_rb_scf=.003, pressure_psia=1000, temperature_f=150,
    standard_pressure_psia=14.65, standard_temperature_f=60,
)
below = oil(fluid, pressure_psia=1000, gas_volume_factor=bg)
at = oil(fluid, pressure_psia=oil_bubblepoint(fluid))
above = oil(fluid, pressure_psia=4000)
```

`BlackOil` declares T, API, gas gravity and Rsb. The API fixes the standard basis
at 14.65 psia and 60 °F. Query pressure is absolute in psia. Bg is a frozen
`FreeGasVolumeFactor`, or the result of `gas_from_gravity` or
`gas_volume_factor_from_z`. `formation_volume_factor_rb_scf` is in RB/scf. The
standard conditions of `FreeGasVolumeFactor` default to 14.65 psia and 60 °F.
The public result names `negative_log_formation_volume_factor_derivative_per_psi`. Absolute
pressures and temperatures in the record are expressed in psia and °F. Numerator:
barrels of dry gas at state; denominator: cubic feet of the same dry gas at the
standard reference. Wet gas, oil volume, STB/scf or mixing ft³/scf with RB/scf
are not accepted.

Finite value 0<Bg<=1, p/T identical to the queried state and standard identical
to the fluid (14.65 psia/60 °F) are checked. Comparison is exact after validating
finite int/float numbers, excluding bool; no tolerance hides a different basis.
Inconsistent metadata are rejected **before** invoking transport below Pb. It is
a formal guarantee about declarations, not proof that the datum actually
corresponds to the sample gas: identity/composition, measurement/EOS, Zsc and
provenance remain the caller's responsibility. The API does not infer ideal gas,
Bg, Z or field information.

Below Pb Bg is required; at Pb and above it must be omitted (`None`). Even a valid
Bg unused by that branch is not accepted. The result includes a copy of the
validated record, or None. No output object shares dictionaries with inputs; the
call does not modify them.

## Intersection and branches

Explicit inherited operating window, **not a calibration range**: T100–175 °F;
p and correlated Pb130–5000 psia; API16.5..<45; gas gravity air=1 .59...95;
Rsb20–1425 scf/STB; declared black oil. Additionally co>0 and K>0 must result
where applicable. Standard and units are those of #68. `oil` assigns the
`OilState` phase according to p<Pb, p==Pb or p>Pb, with exact comparison against
the correlated Pb.

The implementation calls public `bubblepoint_pressure` and `oil_transport`. The
latter composes Standing below, Martin co below and documented viscosities. Above,
co=K/p and Bo=Bob*(Pb/p)^K integration from #73 are used, **not** the constant-co
branch of #68 nor substitution co(p)*(p−Pb).

New outputs alongside all #73 values/labels:

| Field | Below Pb | At Pb / above |
| --- | --- | --- |
| `derivative_side` | `saturated_local` | `undersaturated_right_limit` / `undersaturated_local` |
| `compressibility_definition` | `martin_effective_with_gas_release` | `negative_log_bo_derivative_fixed_rsb` |
| `solution_gor_derivative_scf_stb_per_psi` | Rs/[.83*(p+25.48)] | 0 |
| `formation_volume_factor_derivative_rb_stb_per_psi` | (dBo/dRs)*(dRs/dp) | −co*Bo |
| `negative_log_bo_derivative_per_psi` | −(dBo/dp)/Bo | co |

With r=sqrt(g/(141.5/(131.5+API))), dBo/dRs=.000144*(Rs*r+1.25*T)^.2*r.
Below Pb the identity **co=(Bg*dRs/dp−dBo/dp)/Bo** is kept: co is positive even
though −dlogBo/dp is negative. The two quantities are not called the same
derivative. Co and derivatives may jump at Pb; there the right limit is returned
and labeled without requesting Bg. Rs/Bo/mu are algebraically continuous at the
junction. Continuity of derivatives nor a left co without Bg of that state is not
promised.

## Rejections

`OilEquilibriumError` with `code`/`field` from #68/#73 is kept. New codes:
`missing_gas_volume_factor`, `invalid_gas_volume_factor`,
`unused_gas_volume_factor`, `gas_state_mismatch`. Units/standard/numbers/domain
reuse their existing codes, with field `gas_volume_factor.<name>` where applicable.
Order: fluid and Pb, pressure/intersection, phase, Bg metadata, transport and
derivatives. There are no partial results, sign repairs or filled missing data.

[Synthetic fixture](cases/pvt-oil-checked-state.json): three fluids
(T/API/g/Rsb=100/25/.65/300, 150/35/.75/600, 175/40/.9/900) with
p=0.5/0.999/1.001/1.2 times Pb; Bg=.003 RB/scf is an invented external hypothesis
at each lower state, **not** implicit ideal gas nor a measurement. Independent
80-digit Decimal oracle of the declared equations and integral, using the actual
binary64 supplied pressures; relative tolerance 3e-12. These twelve points are the
compared synthetic domain, not a certification of every combination inside the
window.

Tests through the new API: equality of previous values with #73; both sides of Pb
and continuity at one ULP; labels and co jump; derivatives against central
differences at 1000/4000 psia; Martin balance; pressure error of one ULP;
metadata, volume, unit and standard errors rejected before the backend; invalid/
non-finite numbers, zeros/negatives, missing/unused Bg; intersection, phase and
non-positive co; absence of mutation and aliasing. Final verification on installed
wheel without dependencies, Python -I outside the checkout; SHA/digest/suite in PR.

## Contract evaluation and limits

**It does satisfy a bounded contract of documented correlations and conditioned
state**, within its own intersection, named branches, positivity and verified
external declarations. It makes both regimes usable without formal Bg ambiguity
and without changing #73. It does not demonstrate the broader contract of
empirically compared correlations for real samples: that part remains pending per
#91. TODO is not modified nor general empirical closure claimed.

The source and its audit are linked in [#91](pvt-oil-reference-checks.md) and
previous specs: Standing's original bases not fully verified, primary ranges
missing from some branches and absence of a joint primary laboratory example
persist. No primary limits have been added nor coefficients fitted. Metadata
checks do not calibrate equations and do not justify experimental accuracy,
multiphase, volatile hydrocarbons or a field model.
