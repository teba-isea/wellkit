# Gas by composition: molar core and Kay mixture without corrections

## Status and scope

`wellkit._kernels.pvt.gas_composition.mix_kay` is implemented: it validates
composition, each component's properties and an explicit fraction policy; it
delivers mean molar mass and molar pseudocriticals without correction. It keeps
the used composition and separates CO2, H2S and N2. It includes no hidden property
catalog.

Partial delivery of the item «Gas properties by composition, with impurities in
the compared ranges.» It does not allow closing it: corrections and verified
domains/cases for acid gas and nitrogen, Z and other composed properties in those
ranges are missing. Existing sweet viscosity is not reused or presented as
validated for acid gas. Already accepted APIs remain intact and are not
automatically connected.

## Published rule and sources

```text
M = sum(y_i M_i)
Ppc = sum(y_i Pc_i)
Tpc = sum(y_i Tc_i)
```

Kay's pseudocritical molar-average rule is explicitly published in Kareem, Iwalewa
and Al-Marhoun (2016), equation 4, p. 482 of the
[original PDF](https://link.springer.com/content/pdf/10.1007/s13202-015-0209-3.pdf),
visually compared with the [original HTML](https://link.springer.com/article/10.1007/s13202-015-0209-3).
The molar-mass average is published in McCain (1991), SPE 18571, equation 27,
p. 267 of the [TAMU original](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P324_03A/Lecture_Refs_%28pdf%29/P324_Mod1_02_McCain_%28SPE_18571%29.pdf).
Kay's (1936) bibliographic reference is [DOI 10.1021/ie50321a008](https://doi.org/10.1021/ie50321a008);
the ACS page did not give access to the full article, so formulas were not
extracted from its abstract or ambiguous OCR. The implemented rule is the
verifiable expression published in Kareem's open original, not a new correlation.

Computed pseudocriticals are mixing parameters, not a physical critical point of
the mixture. Arithmetic accuracy of an average does not certify accuracy of a
corresponding-states model for a concrete composition.

## Inputs and units

```python
from wellkit._kernels.pvt.gas_composition import GasComponent, mix_kay
# Propiedades deliberadamente sintéticas; no son datos de una base física.
rows = [
    GasComponent('HC-A', 'hydrocarbon', .8, 16, 600, 350),
    GasComponent('HC-B', 'hydrocarbon', .2, 30, 700, 550),
]
mixture = mix_kay(rows, fraction_policy='strict')
# M=18.8 g/mol; Ppc=620 psia; Tpc=390 °R.
```

`GasComponent` is an immutable dataclass whose six fields are required:

| Field | Type and domain |
|---|---|
| `name` | Non-empty str, without leading/trailing spaces, unique case-sensitive identifier |
| `species_class` | Exactly hydrocarbon, CO2, H2S or N2 |
| `mole_fraction` | Finite non-boolean int/float in [0,1], dimensionless |
| `molar_mass_g_mol` | Positive finite, g/mol |
| `critical_pressure_psia` | Positive finite, absolute critical pressure in psia |
| `critical_temperature_rankine` | Positive finite, absolute critical temperature in °Rankine |

The caller supplies each property and its appropriate characterization: no lookup
by name, no inference of units, air molar mass, pressure, temperature, phase or
residual composition. There are no standard volume conditions because volumes or
Bg are not computed.

Species class is explicit, not guessed from a label. Canonical identifiers CO2,
H2S and N2 are reserved for their corresponding class to avoid an obvious
contradiction. Other labels are kept as is; there is no alias resolution or
chemical identity verification by properties.
Classes only serve to report grouped fractions, not to choose a physical model or
apply a correction.

A C7+ or pseudocomponent may participate only if the caller supplies its fraction
and all properties; the name does not generate values, disaggregation, molecular
weight or phase conditions. The C7+-supplied acceptance case uses only synthetic
numbers and does not certify a C7+ characterization method.

## Sum and normalization: required decision

`components` admits a non-empty iterable of `GasComponent`. `fraction_policy` is
required and keyword-only; there is no default policy nor percentage detection.

- `strict`: requires abs(fsum(y)-1)<=1e-12. It literally keeps fractions converted
  to float, even a difference accepted within that tolerance; it does not divide
  by the sum, set a residual fraction or force total to 1.
- `normalize`: requires positive sum and explicitly divides each fraction by the
  sum. Each input must still be in [0,1]; values 80 and 20 are not interpreted as
  percentages. The original sum is kept in output so the closure of input
  composition is not hidden.

A zero sum is always rejected. Normalization does not add missing components, and
the caller's choice does not certify that a physical analysis is complete.
No second correction is applied to force exactly 1 after binary rounding.
The sum actually used is reported.

## Output, impurities and determinism

Immutable dataclass `KayMixture` contains:

- `used_components`: tuple of used components and properties, ordered by name;
  fractions are those of the chosen policy.
- `fraction_policy`, `input_fraction_sum` and `used_fraction_sum`.
- `molar_mass_g_mol`, `pseudocritical_pressure_psia`, `pseudocritical_temperature_rankine`.
- `hydrocarbon_mole_fraction`, `co2_mole_fraction`, `h2s_mole_fraction`, `n2_mole_fraction`.

All properties are validated, even on a zero-fraction component; invalid data are
not accepted through an inactive branch. Duplicate names are rejected without
combining rows. After validation, sums use canonical order and `math.fsum`, so
inverting input does not change the result. The iterable is not modified nor are
mutable caller structures retained.

All components, including the three impurities, participate through their supplied
properties in the uncorrected average. CO2, H2S and N2 are counted separately.
Molar limits 0 and 1 are algebraic composition limits, not validity ranges of an
acid correction. Zero impurity does not change results; a pure component
reproduces its supplied properties. Wichert–Aziz, a CO2/H2S to N2 correction,
sweet-gas viscosity or an acid-gas model are not applied.

## Rejections

`GasCompositionInputError` inherits from `ValueError`, with stable `code` and
`field`. First policy and iterable are validated; per row, type, name/duplicates,
class, canonical contradictions, numbers/finiteness and domains. Then sum,
normalization and result representability are checked. Failure is total.

| Code | Condition |
|---|---|
| `INVALID_POLICY` | Policy other than strict/normalize |
| `INVALID_COMPONENTS`, `EMPTY_COMPOSITION` | Non-iterable or empty composition |
| `INVALID_COMPONENT` | Row other than GasComponent |
| `INVALID_NAME`, `DUPLICATE_COMPONENT` | Invalid or repeated identifier |
| `UNSUPPORTED_SPECIES_CLASS`, `SPECIES_CLASS_MISMATCH` | Invalid class or canonical-name contradiction |
| `INVALID_NUMBER` | Wrong type, boolean, non-finite or integer not convertible to float |
| `OUTSIDE_DOMAIN` | Fraction outside [0,1] or non-positive property |
| `ZERO_TOTAL_FRACTION`, `SUM_NOT_ONE` | Sum incompatible with policy |
| `UNREPRESENTABLE_FRACTION` | A positive fraction is lost to zero on normalizing |
| `UNREPRESENTABLE_RESULT` | Non-representable finite positive average |

Row errors indicate original index and field. A fraction not representable after
normalization indicates name and field. Missing required parameters/fields raise
`TypeError`; they are not filled with hidden values.

## Synthetic cases and acceptance

The [JSON fixture](cases/pvt-gas-composition.json) includes seven cases and five
rejections. All component properties are synthetic, not a physical-constant
catalog. The 80-digit Decimal oracle computes sums directly and normalizes only
when the policy requests it. Relative tolerance 1e-12 for averages and absolute
1e-15 for zero/rounded fractions.

Pure-component reduction, analytic dry mixture (18.8,620,390), zero and
differentiated impurities, 0/1 limits, explicit normalization, strict tolerance
without renormalization, deterministic order, immutability, supplied C7+,
non-finite/boolean numbers, required properties and extreme numerical loss are
tested. The suite runs against an installed wheel in a clean venv, with Python -I
from outside the checkout and import check. These cases do not validate a
physical mixture, reservoir pressure/temperature, acid transport or phases.

## Pending work to close the capability

An inspectable original of Wichert–Aziz (1972) together with its domain and
reference cases has not been verified in this delivery. References and later
reproductions were located, but they are not turned into a blindly implemented
correction. A correction for N2 is not grounded by extrapolating the acid one.

Closing the item requires impurity corrections with sources, limits and verifiable
examples, and composed gas magnitudes (Z/Bg/density, viscosity and Cg) at a single
state in those ranges. Existing sweet viscosity is not presented as valid for
acid gas. The verifiable core is delivered while that part explicitly remains
pending.
