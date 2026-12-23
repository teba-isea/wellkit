# Independent comparisons of PR state by composition

## Status and scope

This specification describes how to compare `gas_state_peng_robinson1976` with eight
published points that the reader must obtain independently. **It contains no
measured rows, experimental fixture or distributed test with those rows.**
Package fixtures remain exclusively synthetic. Aggregate results do not establish
a continuous range or field validation.

## Sources and decisions

The official NIST/TRC ThermoML extraction from original articles is used:

- Chamorro et al. (2006), CH4/N2, *J. Chem. Thermodyn.* 38, 916–922,
  [DOI](https://doi.org/10.1016/j.jct.2005.10.004),
  [NIST record](https://trc.nist.gov/ThermoML/10.1016/j.jct.2005.10.004.html),
  [XML](https://trc.nist.gov/ThermoML/10.1016/j.jct.2005.10.004.xml).
- Liu et al. (2018), CH4/CO2, *J. Chem. Eng. Data* 63, 4368–4380,
  [DOI](https://doi.org/10.1021/acs.jced.8b00433),
  [NIST record](https://trc.nist.gov/ThermoML/10.1021/acs.jced.8b00433.html),
  [XML](https://trc.nist.gov/ThermoML/10.1021/acs.jced.8b00433.xml).
- Gonzalez Perez et al. (2016), CH4/H2S, *Fluid Phase Equilib.* 427, 371–383,
  [DOI](https://doi.org/10.1016/j.fluid.2016.08.002),
  [NIST record](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.html),
  [XML](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2016.08.002.xml).

Evaluation was performed by reading XML, not curves or OCR. It is not claimed
that the original tables of the three articles were inspected. NIST is a curated
extraction that may contain errors; its [file description](https://trc.nist.gov/ThermoML/)
explains this limitation. To reproduce it, the reader must obtain the XML from
those official links, keep them in their own directory outside the checkout and
verify the following hashes (complete-file bytes):

| Article | XML SHA256 |
|---|---|
| CH4/N2, 2006 | `39e9fa7a4d33175ca26c1a9151ca15fdb928ab2bc253b17db6c77210af0e1166` |
| CH4/CO2, 2018 | `c716f937064ed26f6114f4d3c928f111014f2cd026a0adfd192f833e88c3a501` |
| CH4/H2S, 2016 | `c584e010d99cd8d58311f9939e5bfdfe6857a65d39a3c2b3163bf2c0fa6235bd` |

Nothing is downloaded automatically nor are those files added to the suite or
fixtures. A different hash requires reviewing version and selectors; it must not
be silently accepted as the same evidence.

The property is `Mass density, kg/m3`; variables are mole fraction,
`Temperature, K` and `Pressure, kPa` (thermodynamic absolute pressure). In the
three chosen sets the phase is labeled `Gas`. That label is kept as source
metadata: it is not our own stability certification nor a flash result.
`U` is the expanded density uncertainty recorded by the NIST compiler (95 %
confidence level), read from each point supplied by the reader; its values are
not transcribed here.

## Fixed parameters and selection

Fixed before computing deviations: explicit k_ij=0 for each binary; it is not a
calibrated value nor a recommendation for acid gas.
Author parameters fitted to test points are not used. Formulation and root
selection are those of the [accepted EOS](pvt-gas-composition-eos.md) and
[accepted state](pvt-gas-composition-state.md).

The following input constants are a public, rounded choice from the
`Fluid Information` tables of official CoolProp documentation; they are test
configuration data, not a new catalog incorporated into the library. CoolProp is
neither installed nor executed and its predictions are not the experimental
oracle. In particular, these acentric factors are taken from that documentation,
**not** attributed to new primary measurement nor deduced from a plot of the
original PR.

| Component and parameter source | Tc K | Pc kPa abs | w | M g/mol |
|---|---:|---:|---:|---:|
| [CH4](https://coolprop.org/fluid_properties/fluids/Methane.html) | 190.564 | 4599.2 | 0.01142 | 16.0428 |
| [N2](https://coolprop.org/fluid_properties/fluids/Nitrogen.html) | 126.192 | 3395.8 | 0.0372 | 28.01348 |
| [CO2](https://coolprop.org/fluid_properties/fluids/CarbonDioxide.html) | 304.1282 | 7377.3 | 0.22394 | 44.0098 |
| [H2S](https://coolprop.org/fluid_properties/fluids/HydrogenSulfide.html) | 373.1 | 8999 | 0.1005 | 34.08088 |

These pages cite original formulations by Setzmann–Wagner, Span et al.,
Span–Wagner and Lemmon–Span respectively. Their reference EOS are not confused
with PR. Results depend on constants and declared k_ij; sensitivity analysis or
uncertainty propagation of those parameters has not been done.

Result-independent selection rule: first XML set labeled `Gas`; sort the distinct
compositions of its variable 1; use all if up to three and, if more, take first,
index `len//2` and last. For each composition, take the first row in XML order
with p>=3000 kPa and T>=300 K (T>=290 K for H2S). The result is 2, 3 and 3 rows
respectively. The rule was fixed before evaluating PR and no points were removed
for deviation. It is not a statistical sample.

To compose the state, calculation reference is chosen as 100 kPa abs and 400 K,
same composition; its own root is solved. It is not an implicit industry standard.
Bg or Cg are not experimentally validated with these density measurements.

## Procedure with files supplied by the reader

The selectors contain no measured densities or coordinates:

| XML | `nPureOrMixtureDataNumber` | `NumValues` indices, from 1 |
|---|---:|---|
| CH4/N2 | 2 | 97, 204 |
| CH4/CO2 | 1 | 1, 85, 142 |
| CH4/H2S | 1 | 468, 319, 139 |

1. Verify SHA256 and DOI of the local XML. Process with
   `xml.etree.ElementTree`, using namespace
   `http://www.iupac.org/namespaces/ThermoML`. Select the set by its explicit
   number, not by an XML element position.
2. Confirm `Property` number 1: `Mass density, kg/m3`, and `PhaseID/ePhase`
   equal to `Gas`. Check `VariableID`: variable 1 is mole fraction,
   variable 2 temperature K and variable 3 pressure kPa. The fraction variable
   corresponds to component `nOrgNum=1`: CH4 in N2/H2S and CO2 in the other
   XML. Verify identity in `Compound`, without assuming it from order.
3. Read exclusively the indicated `NumValues` rows. Associate each `VariableValue`
   through `nVarNumber`; read `nPropValue` of property 1 and its
   `CombinedUncertainty/nCombExpandUncertValue`. Check 95 % confidence level in
   `Property` metadata. Keep original decimal strings in the reader's local
   experiment.
4. Build both fractions, x and `Decimal(1)-Decimal(x)`, according to the preceding
   identity. Do not normalize or round composition. Create `PRComponent` with the
   preceding table constants and explicit sources; create `ComponentMolarMass`
   for both components.
5. Call `gas_state_peng_robinson1976` with explicit `PRInteraction` k_ij=0 and
   source `Explicit zero-interaction baseline; not fitted`, p and T of each row,
   reference 100 kPa/400 K and both phase statements `True`. Record any contract
   rejection, without changing parameters or removing the point to improve the
   comparison.
6. Compute `delta_rho=100*(rho_PR/rho_exp-1)` and count points where
   `abs(rho_PR-rho_exp)>U`. Aggregate count and extremes; do not store obtained
   rows in `specs/cases`, the suite or distributed artifacts.

No downloader or experiment script is included in the package. This procedure
uses only XML the reader obtains and explicitly provides. It does not depend on
network in tests nor modify dependencies or APIs.

## Aggregate results and meaning

In the evaluation of these eight points, all passed the contract's numerical
checks, including both roots and the conditioning margin. All eight had one real
root, so the gas-root rule does not change them. The rows span 293.19–313.17 K
and 3002.0–8009.69 kPa, mole fraction of the second component 0.10–0.90. The
density deviation interval was **−6.31604 % to +4.26772 %** (mean absolute
3.09 %; by system: N2 +2.21 to +2.44 %, CO2 +1.61 to +4.27 %, H2S −6.32 to
+2.92 %). In **7 of 8** points the absolute
discrepancy exceeded recorded U. Agreement within experimental uncertainty or a
validated physical range is not claimed. Parameter and composition uncertainties
were not propagated; comparison with U is also not a statistical validation test.

Only density was compared. A Z deduced from experimental density and the same
molar mass would not be another independent measurement. Bg, Cg, viscosity or
stability are not validated through those aggregate results. Measurements are not
re-described as synthetic data: they remain outside distributed fixtures and suite.

## Viscosity evaluation and gaps

Relevant primary evidence exists, but not a new verified implementation in this
delivery:

- Humberg et al. (2018), [DOI 10.1016/j.jct.2018.01.015](https://doi.org/10.1016/j.jct.2018.01.015),
  [NIST](https://trc.nist.gov/ThermoML/10.1016/j.jct.2018.01.015.html):
  N2/CO2 data between 253.15 and 473.15 K and up to 2 MPa, and a modified Enskog
  model. It is a candidate for future comparison of that binary; alone it does not
  provide validation of CH4/H2S or high reservoir pressure. Coefficients are not
  implemented from the abstract.
- Vogel (2011), [DOI 10.1021/je200371n](https://doi.org/10.1021/je200371n),
  [NIST](https://trc.nist.gov/ThermoML/10.1021/je200371n.html):
  low-density measurements of **pure** CH4 and H2S, 292–682 K. They do not
  constitute a validated mixing law. The existence of a pure-H2S correlation,
  [Quiñones-Cisneros et al. (2012)](https://doi.org/10.1021/je300601h),
  does not close that gap either.
- Wilke (1950), [DOI 10.1063/1.1747673](https://doi.org/10.1063/1.1747673):
  dilute-mixture candidate with explicit pure viscosities. The publisher PDF was
  not accessible in this session and its original equations/tables were not
  visually verified. A secondary reproduction is not turned into an
  implementation nor extrapolated to high pressure.

Sweet-gas Lee is not reused. A viscosity correlation with inspected primary
formula, consistent pure viscosities and an independent mixture oracle in bounded
composition/T/p remains open.

The item `Gas properties by composition, with impurities in the compared ranges.`
remains **partial**. These eight binary states have been compared with their
deviations, not a continuous interval nor a ternary CH4/CO2/N2 mixture or one
with all three impurities simultaneously. Broader empirical validation of rho/Z
and Bg/Cg, mixture viscosity, stability and equilibrium are missing; field
suitability or parity with historical selectors is not promised.
