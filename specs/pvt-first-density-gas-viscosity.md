# Binary first-density viscosity and CO2/N2 contrast

## Capability and source

`wellkit._kernels.pvt.first_density_gas_viscosity.binary_first_density_viscosity`
evaluates μ=μ0+μ1·ρm with explicit external transport, and permits a chain with
molar density of the [PR state](pvt-gas-composition-state.md). It is a conditional
low-density model, with a later CO2/N2 comparison. It is not Humberg's complete
correlation nor a predictor without external parameters.

The primary source [Vogel, Bich and Hellmann (2023), section 3,
equations 9–22](https://doi.org/10.1007/s10765-023-03233-y) was inspected; it
expresses H=H0+ρm H1, Y=x+ρm y1 and μ=YᵀH⁻¹Y. Its expansion gives:

```text
z = H0^-1 x
mu0 = x.T z
mu1 = 2*y1.T*z - z.T*H1*z
```

The source of contact and co-volume coefficients is [Humberg (2020), thesis,
§6.1, equations 6.4–6.23 and tables 6.1/6.2](https://doi.org/10.13154/294-7710),
which identifies the CO2/N2 results with Humberg et al. (2018),
[DOI](https://doi.org/10.1016/j.jct.2018.01.015). The thesis was read in text and
rendered pages. The evaluator keeps only the linear term, without inadvertently
retaining higher terms from a determinant ratio.

## Inputs

Two public `DiluteComponent`s from the
[zero-density contract](pvt-dilute-gas-mixture-viscosity.md), η12 and A*12 are
required, plus:

- `contact_diameters_m=(sigma_chi_1,sigma_chi_2)`, effective contact diameters;
- `co_volumes_m3_per_mol=(b11,b22,b12)`, external **thermal** co-volumes. The
  public `FirstDensity` takes them as `pure_co_volumes_m3_per_mol=(b11,b22)` and
  `cross_co_volume_m3_per_mol=b12`, so the order cannot be mistaken;
- `molar_density_mol_m3`, between 0 and 670 mol/m3 inclusive;
- common temperature and exact labels K, kg/mol, Pa*s, `mole_fraction`,
  `density_unit='mol/m3'`, `diameter_unit='m'`, `co_volume_unit='m3/mol'`,
  `regime='first_density_expansion'`.

Contact parameters, co-volume, pure and pair viscosities must correspond to the same
temperature and species. Contact diameter is not confused with a diameter deduced
from μ0. Neither is thermal b confused with PR's b parameter: they are **not**
connected by name. Transport is not inferred from k_ij or Z.

The routine uses matrices from the cited equations: χ1_ij comes from the two contact
diameters and their weighted moments; y1 uses the three co-volumes.
The crossed diameter pair is their arithmetic mean. NA is the exact SI constant;
π is represented as standard-library float. The μ0 and component checks compose the
public dilute API. REFPROP, GERG or network are not called.

All numbers must be incorporated int/float, without bool, finite. Diameters and
co-volumes are positive; pairs/lists must have the indicated lengths.
Fraction, mass, name, viscosity, unit and T validation is inherited from the dilute
API. Zero-fraction components are still validated.
Pure limits are evaluated analytically even if the binary matrix is singular.
μ1 and the correction may be negative, but total μ must be finite positive.

Immutable output `FirstDensityViscosity` records μ, μ0, μ1 in Pa*s*m3/mol,
correction in Pa*s, molar density, T and all transport parameters.
Matrix products/quotients use rationals of the float inputs; output is rounded to
float, including μ0 already returned by its public API.
This avoids intermediate overflow/cancellation, without making physical data or π
exact. Non-representable final values are rejected, including a non-zero μ1 or
correction that underflows. At ρm=0 the correction is exactly zero.

The 670 mol/m3 limit is just above the densest low-pressure measurement checked
below (660.5 mol/m3); it does not certify any mixture satisfying that number.
There is no nonlinear correction, automatic phase, dense acid gas, CH4/H2S
transport or extension of gas contracts by name.

## Measurements checked, CO2/N2

The public `wellkit.fluids.binary_gas_viscosity` is stable for any pair of
transport data; **only CO2/N2 was checked**. Source: K. Humberg, *Viscosity
measurements of gas mixtures*, doctoral thesis, Ruhr-Universität Bochum, 2020,
[DOI](https://doi.org/10.13154/294-7710). Inputs from that thesis: η0 and η12 by
Chapman–Enskog with the σ polynomials a(i,k) and L12 of Table 6.2, contact
diameters b(i,k) of the same table, co-volumes by equation 6.19 with Table 6.1,
crossed co-volume and diameter as arithmetic means, A*12 = 1.1. Table 6.2 prints
nitrogen's a(1,1) as -7.83691e-6 nm/K. With it nitrogen's zero-density viscosity
is more than half below the thesis's own values; -7.83691e-4 matches them. The
correction is our inference, not a published erratum.

| Measurements (xN2 about 0.25, 0.50 and 0.75) | Points | Deviation % |
| --- | --- | --- |
| Table D.22, zero-density fits, 253–473 K | 11 | largest 0.095 |
| Table D.20, low-pressure viscometer, up to 670 mol/m3, 0.1–2.0 MPa | 156 | -0.30 to +0.19 |
| Table D.21, viscometer-densimeter, up to 670 mol/m3 | 56 | -0.18 to +0.43 |

Deviation is 100·(model/measured − 1). Densities are the equation-of-state
values the tables print. 154 of the 156 and all 56 points lie within their
expanded uncertainty (k=2). The thesis table holds one more point below the
density limit, just above the pressure range of its row; the row leaves it out. Without the density term the largest error of those
low-pressure points is 1.6 %. The linear term was also run on the denser
densimeter points outside the accepted range: −0.45 to +0.50 % at 800–1100
mol/m3, −1.9 to +0.4 % at 1100–2000 and −8 % at the densest, which is why the
limit is not raised to the whole campaign.

This is not an independent validation: a(i,k) and L12 were fitted to the
zero-density values and b(i,k) to viscosities of the pure gases and of the
equimolar mixtures of the same campaign, so only the 0.25 and 0.75 mixtures at
density are predictions. The thesis's model keeps the whole Enskog determinant
ratio; this contract keeps its linear term. The tests reproduce the 11
zero-density values and seven of the low-pressure points (419–615 mol/m3)
through the public function.

## State chain at finite pressure

The caller evaluates PR with composition, masses, Tc/Pc/w, k_ij, p/T, reference and
explicit gas assumptions. It obtains `rho_m=1/state.reservoir.molar_volume_m3_mol`
and supplies external transport at the **same T and composition** to this evaluator.
kg/m3 is not passed as mol/m3, nor is μ0 attached as if it were μ(p).
A rejection of PR or transport domain prevents presenting the joint state.
PR validity remains that of its own contract, including unique root and conditioning.
The gas assumption does not replace a flash.

## Protocol fixed before the later test

Verification source: [Khosravi et al. (2022), Fluid Phase Equilibria 560,
113519](https://doi.org/10.1016/j.fluid.2022.113519), table 11, sample CN10.
[Public PDF record](https://nva.sikt.no/registration/0198cc76c74e-a70054f0-1ce5-492f-9b5d-1b3360906423).
Measured rows or per-case empirical parameters are not distributed in fixtures.

Parameters and choices frozen before computing residuals:

1. Pure μ0, η12 and A*12: seven main rows, without final check, from
   [table 1](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/1)
   and [table 5](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/5)
   of Vogel. For η12 only the first composition column; never Average.
   Linear interpolation by T between nodes, without extrapolation. They are data
   from the earlier Humberg campaign, not Khosravi. Publication of the reanalysis
   is later: it is not presented as a model fully published in 2018.
2. Contact diameters: b_i,k polynomials of Humberg table 6.2; evaluate in K,
   convert nm→m and use crossed arithmetic mean. Co-volumes: table 6.1 and equation
   6.19, convert cm3/mol→m3/mol and crossed arithmetic mean (6.20).
   Pure-viscosity or L12 coefficients a_i,k are neither used nor corrected.
3. It is a **conditional variant**: first-order matrices and published external
   parameters of those provenances. Identity with Humberg's entire original
   correlation is not claimed. No parameter is fitted to Khosravi.
4. Composition and masses: CN10 declared in table 4, xCO2=0.89980 and xN2=0.10020,
   two species preserved; CO2/N2 masses from the public choice already described in
   the [PR spec](pvt-gas-composition-evidence.md), converted to kg/mol.
   **CN10 is outside Humberg's non-pure mixture interval (0.25–0.75).**
   Empirical compositional overlap with that interval is not claimed. The
   conditional binary analytic law includes pure extremes; CN10 lies between pure
   CO2 and the first previous mixture. Transfer to a new composition is checked,
   not a repeated row or an extension of its μ table. Results do not validate a
   continuous composition interval.
5. PR: component constants from the previous spec, fixed k_ij=0, reference
   100 kPa/400 K and gas assumed at both states. k_ij is not calibrated to
   verification density or viscosity. Compare PR density and Khosravi's GERG density
   column separately; the latter is calculated, not measured.
6. Residue-independent selection: **Low-pressure viscometer** block of table 11,
   without Reproducibility checks, T≥323 K and T≤473.30 K, p≤2 MPa and both molar
   densities ≤300 mol/m3. Keep rejections. Do not take the 20 MPa equipment as
   permission to apply the expansion to its whole range.
7. Fixed engineering criterion: |100(μ/μ_exp−1)|≤1 % at each selected point.
   Also compare |μ−μ_exp| with individual U(k=2), separately. Do not turn U into an
   engineering tolerance nor assume zero model uncertainty.
   Compare μ0 alone, and corrections exceeding U and 2U, without changing threshold.

Fingerprints of consulted scientific PDFs: Khosravi
`6495f9b29f89d35c1451281af4dceccf4fde87f1451c72095e6bc061ec91d769`;
Humberg thesis `291675bbdf6b773cb34d3785ce5fa083dbe8c222b5983ffc5104eb2873301193`.
Vogel table selectors and HTML fingerprints are also in the
[previous profile](pvt-gas-composition-bounded-profile.md). They are references to
external captures; a different version requires reviewing units and selectors.

Verification tables were read from the PDF and visually compared.
The LPV block row count is 23; in descending page order, selected indices (from 1)
are **11–14 and 18–23**. Eight are excluded for T and five for GERG density.
There was no PR rejection or additional exclusion for its density. Sources/rows
remain outside the checkout and the suite uses no network.

## Aggregate results and independence limits

The ten retained points belong to superheated gas of the new campaign;
their marginal ranges are T=323.14–473.15 K and p=0.100–0.996 MPa. No guarantee
over the whole rectangle defined by those extremes is claimed.

| Calculation | Minimum/maximum deviation % | Mean absolute % | Outside U(k=2) | Within engineering 1 % |
| --- | --- | --- | --- | --- |
| Finite transport with published GERG density | −0.021603 / +0.052231 | 0.026162 | 0/10 | 10/10 |
| Finite transport with PR density | −0.021002 / +0.052291 | 0.026148 | 0/10 | 10/10 |
| μ0 alone | −0.569178 / −0.043339 | 0.247852 | 5/10 | 10/10 |

PR density differs from GERG between −0.725903 % and +0.114547 %, but the maximum
effect of substituting it in μ is 0.000602 % at these points. It is not an
independent density validation: GERG is another model and also enters the
viscometer measurement reduction.

Finite correction with PR exceeds U at 6 points and 2U at 2. The highest/lowest
pressure pairs at exactly common T within each group give measured differences of
1.154 and 2.006 times the quadratic combination of U. They are descriptive
indicators; the combination assumes independence and does not include systematic
correlation. The campaign has sensitivity to distinguish μ0 in part of the subset
at U scale, although **both** calculations pass the engineering threshold.
That 1 % threshold is not presented as evidence that the correction is necessary.

Measurements are new and did not enter Humberg fits, but share RUB laboratory,
rotating-body instruments and coauthorship (Span). The article's two pieces of
equipment are distinct from each other, not new relative to the whole previous
campaign. They also share method/calibration reference. Independence of systematic
errors is not attributed, nor are transport, composition or PR-density uncertainties
propagated. Counts within U do not constitute a statistical validation test or
field suitability.

## Portable verification and scope decision

The [synthetic fixture](cases/pvt-first-density-gas-viscosity.json) uses two
hypothetical components, without parameters taken from the trial. Decimal80 oracle
by independent determinant-ratio expansion; additional test by five-point central
difference of that ratio at zero. μ0/μ1/μ at 0,1,100,300 mol/m3, pure limit, negative
coefficient, permutation, scaling, non-mutation, units, errors and representability
are compared. Another test traverses the public PR→molar density→transport chain
with synthetic parameters. Algebraic tolerance 3e−14 is not experimental precision.

The profile resolves the **conditioned finite evaluation** gap and its later CN10
comparison within the declared subdomain. It permits a bounded contract with
Z/rho/Bg/Cg calculated by PR and finite μ with external transport, without
demanding a field certificate. It does not close dense acid gas or CH4/H2S, all
p/T/composition, stability or automatic coefficient prediction. TODO is not
modified.

`DiluteViscosityError` uses the same codes as the dilute API. Use
`invalid_shape` for a wrong number of contact diameters or co-volumes and
`nonpositive_viscosity` when the correction makes the total viscosity zero
or negative. `numeric_range` covers outputs outside floating-point representation.
