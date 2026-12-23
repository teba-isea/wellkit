# pvt-oil-transport

## Status and scope

This is an internal contract. The public, stable route is `wellkit.fluids.oil`,
described in [black-oil state](pvt-oil-checked-state.md), which has wider windows
and takes its data ranges and published cases from there.

Contract `pvt-oil-transport/v1`: black-oil state with dead oil viscosity, live
viscosity and co, coupled without changing [#68, Pb/Rs/Bo equilibrium](pvt-oil-equilibrium.md). It mathematically completes the basic properties in a **state conditioned** on the model and, below Pb, on supplied Bg. General empirical capability is not declared closed: primary calibration ranges for some branches are missing and the standard-basis/calibration limitations documented in #68 persist.

Base `1803755a7e9ed71a0f9d18398554455c3637fd1b`. It partially extends this exact
line, kept without editing:

Quoted from TODO.md in the original Spanish.

```text
TODO.md:85: - [ ] Correlaciones PVT de petróleo en los dominios cotejados.
```

Only new module, test, spec and fixture; it modifies no other PVT, exports, TODO,
infrastructure or dependencies. Own synthetic data, without incorporated or
executed historical material.

## Visually reviewed source

W. D. McCain Jr. (1991), *Reservoir-Fluid Property Correlations—State of the Art*, SPE 18571, [TAMU PDF](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf). PDF SHA256: `eef2e2e679e3cf56b9c73d656164d659def29559a282bbae347fe06ecc6582dd`. Rendered images of p. 267 (equations 9–19, coefficients and ranges) and p. 271 (nomenclature and references 6,7,10,11) were inspected again, besides the visual reading recorded in #68. OCR is not used as sole evidence nor PDF/images added to the repo.

Equation 14 attributed to Ng–Egbogah; 15–17 to Beggs–Robinson; 11 and 18–19 to
Vazquez–Beggs; identity 10 to Martin. The source gives 5..58 °API and 60..175 °F
for 14, and data caps 295 °F/5250 psig for 15–17. For 11 and 18–19 it mentions
pressures up to 9500 psig, **without a reported temperature range**. That missing
datum is not replaced by a supposedly published range.

## Inputs

Fluid and input units are exactly those of #68: declared black_oil; T in °F,
absolute pressure psia, tank API, gas gravity air=1 and Rsb scf/STB including tank
gas; contractual reference 14.65 psia and 60 °F. No conversions are made nor phase
inferred. This standard convention and the absence of complete verification of
Standing's original basis keep the previous explicit caveat.

This module's joint window is narrower: **100<=T<=175 °F**, **130<=p<=5000 psia**
and correlated Pb also <=5000 psia. The rest inherits API16.5..<45, gravity
.59...95, Rsb20..1425 and Pb>=130 from #68. T=175 respects the explicit dead-oil
equation ceiling; the T=100 floor and pressure caps are conservative operational
policies of our own, not calibration ranges inferred for all correlations.
5000 psia is below the cited gauge data maxima; **formulas are evaluated with
absolute p** per nomenclature, without inserting psig into them.

Below Pb Bg is required at the same p/T and with the same standard basis, in
**RB/scf**, explicitly declared through `gas_fvf_unit`. ft³/scf is not confused
with RB/scf; Bg is not derived from separator gas gravity nor an EOS chosen.
Own numeric window `0<Bg<=1 RB/scf`. The caller must supply a physically
appropriate value: the core checks units and sign consistency, not its
experimental/EOS provenance.

Volatile oil, gas from another zone, compositional corrections or extrapolation of
dead-oil viscosity above 175 °F are not admitted. Empirical viscosity has no
thermodynamic identity equivalent to volume; verifying its equations does not
establish laboratory accuracy.

## Dead/live viscosity: named equations

T is used in **°F** in these equations. `log10` is decimal; `ln`/exp are natural.

Ng–Egbogah, equation 14:

```text
L = 1.8653 - 0.025086*API - 0.5644*log10(T)
mu_dead = 10^(10^L) - 1      [cP]
```

The subtraction is evaluated with `expm1(ln(10)*10^L)`. It is oil without dissolved
gas at reservoir temperature and **one atmosphere** pressure, not tank viscosity
at 60 °F nor a live-state property at current pressure. It is a hypothetical
correlation reference, distinct from volume standard conditions.

Beggs–Robinson, equations 15–17, using current Rs below Pb or Rsb on reaching Pb:

```text
A = 10.715*(Rs+100)^(-0.515)
B = 5.44*(Rs+150)^(-0.338)
mu_live = A*mu_dead^B
```

A mu_live=mu_dead identity at Rs=0 is not forced, as these empirical expressions
do not guarantee it; this contract does not evaluate a live sample at zero Rs.
`mu_bubblepoint` uses exactly supplied Rsb.

Vazquez–Beggs, equations 18–19, for p>=Pb:

```text
E(p)=2.6*p^1.187*exp(-11.513 - 8.98e-5*p)
mu_live(p)=mu_bubblepoint*(p/Pb)^E(p)
```

It is evaluated through `exp(E*log1p((p-Pb)/Pb))`. At Pb the factor is one;
pressures are not moved by tolerance. The upper branch is used in the documented
own window; missing primary thermal range remains open, without adjusting
coefficients to fake parity.

## Co below Pb: coupled identity, not incompatible independent formula

Martin is used, equation 10:

```text
co = [Bg*dRs/dp - dBo/dp] / Bo
```

Standing Rs/Bo from #68 are kept exactly. Their analytic derivatives come from the
same expressions:

```text
dRs/dp = Rs / [0.83*(p+18.2*1.4)]
r = sqrt(gas_gravity/oil_gravity)
C = Rs*r + 1.25*T
dBo/dRs = 0.000144*C^0.2*r
dBo/dp = (dBo/dRs)*(dRs/dp)
co = (Bg-dBo/dRs)*(dRs/dp)/Bo
```

This respects the gas-release term in the balance. It is **not** `-dlog(Bo)/dp`
below Pb: Bo may grow as pressure rises, and omitting Bg would give the wrong sign
for co. An independent empirical co correlation below Pb is not mixed with
derivatives of another model nor is it claimed all satisfy the balance together.
Equations 12–13 of the article are not implemented in this coupled state.

If supplied Bg produces co<=0, `nonpositive_compressibility` is rejected; no
absolute value is taken nor Bg adjusted. A local property below Pb is returned,
without integrating that co as if dissolved gas content were constant.

## Co and Bo above Pb: explicit integration

Vazquez–Beggs, equation 11, with T in °F and constant Rs=Rsb:

```text
K=(-1433 + 5*Rsb + 17.2*T - 1180*gas_gravity + 12.61*API)/100000
co(p)=K/p
```

K>0 is required. A combination of inputs accepted by other correlations that
produces K<=0 falls outside this branch; no coefficient is changed to repair it.

The isothermal identity of equation 9b, `co=-dlog(Bo)/dp`, is integrated at
constant temperature/composition:

```text
integral_Pb^p co(s) ds = K*log(p/Pb)
Bo(p)=Bob*exp(-K*log(p/Pb))=Bob*(Pb/p)^K
```

Bob comes from #68 at Pb. The new module **does not** call its upper branch with
`co(p)` as an assumed constant coefficient and does not alter its supplied
constant-co API. In general `exp(-co(p)*(p-Pb))` is another function, not the
integral; acceptance demonstrates the difference numerically.

At Pb, the API uses and labels **the right undersaturated limit** for co. The left
limit includes gas release and may differ; continuity of co or derivatives across
phases is not forced. Bo, Rs and mu_live values are checked continuous.
An exact Pb state does not require Bg; querying the saturated side must be done
with p<Pb and its Bg.

## API and output

```python
from wellkit._kernels.pvt.oil_transport import oil_transport
from wellkit._kernels.pvt.oil_equilibrium import bubblepoint_pressure

# fluid is the explicit dictionary from #68, within T100..175.
below = oil_transport(fluid, pressure_psia=1000, phase="saturated_oil_with_free_gas",
                      gas_formation_volume_factor_rb_scf=0.002, gas_fvf_unit="RB/scf")
pb = bubblepoint_pressure(fluid)
at = oil_transport(fluid, pressure_psia=pb, phase="bubblepoint")
above = oil_transport(fluid, pressure_psia=4000, phase="undersaturated_oil")
```

Below Pb: Bg and unit required. At/above Pb: both must be omitted; an unused datum
produces `unused_gas_fvf`. Phase is declared relative to correlated Pb, with exact
binary64 comparisons and no tolerance. Physical phases of a real sample are not
inferred.

Output: Pb, p, T, phase; `solution_gor_scf_stb`, `formation_volume_factor_rb_stb`,
`dead_oil_viscosity_cp`, `bubblepoint_viscosity_cp`, `live_oil_viscosity_cp`,
`compressibility_per_psi`; labels `compressibility_branch`,
`formation_volume_factor_model`, `viscosity_model`; supplied Bg or None;
`standard_conditions` and `units` (adds viscosity cP and gas_fvf RB/scf). New
dictionaries; inputs and previous APIs unmutated. Labels identify Martin's
identity or the local/right-limit Vazquez–Beggs correlation, and whether Bo is
Standing or the K/p integral.

## Rejections

Order: complete fluid with #68; p/Bg and finiteness; own T/p/Bg window; Pb and own
cap; phase; required/unit Bg or unused datum; mu_dead/mu_bubblepoint; state branch;
positive co and finite positive outputs. Every supplied datum is validated even if
the branch would not use it. No partial output.

`OilEquilibriumError(ValueError)` with `code` and `field` is reused. Previous codes
for structure, fluid, units, numbers, standard, domain, phase and non-finite output.
New: `missing_gas_fvf`, `unused_gas_fvf`, `nonpositive_compressibility`.
Incompatible Bg units use `unit_mismatch`. There is no extrapolation, null values
hiding an error or sign repair.

## Synthetic cases and acceptance

[Fixture](cases/pvt-oil-transport.json): 12 synthetic cases, 100-digit Decimal
references for the named equations and integral, without invoking the
implementation as oracle. It includes saturated state, lower pressure limit,
integrated upper and 5000 cap, T100/T175, missing/wrong-unit/unused Bg, negative
co, T>175 and negative K.

Additional public tests: Martin balance against independent numerical derivatives
of #68; numerical derivative of log(Bo) above equal to -K/p; integral additivity
between states; demonstration against the wrong substitution co(p)*delta_p;
continuity of Bo/Rs/mu by one ULP at Pb; labeled right co and allowed
discontinuity; minimum mu at Pb in the synthetic case, distinct mu_dead; phase,
units, ranges, finiteness and non-mutation. Relative tolerance 3e-12 for
references; 2e-8 for finite differences.

Installed wheel in clean venv, import `Python -I` from outside checkout and full
suite. The **mathematical state is closed conditionally** to explicit inputs,
positive K/co and these windows. The article does not report a calibration
thermal range for 11/18–19, there are no real data, and Bg below Pb is an input,
not an integrated EOS. Published cases and data ranges are in
[black-oil state](pvt-oil-checked-state.md). The conservative window does not
turn those gaps into empirical validity claims.
