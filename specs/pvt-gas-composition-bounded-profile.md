# Bounded gas-property profile by composition

## Available outputs and contracts

The descriptive coverage review asks to distinguish composition/preparation,
Z, volume factor, compressibility and viscosity. Density is derived from molar
mass and volume. Another engine listing those outputs does not fix their bases or
a single independent correlation. This profile does not reproduce selectors,
formats or conversions from an external file nor incorporate private references.

| Available block | Explicit physical inputs | Outputs | Basis and scope |
| --- | --- | --- | --- |
| [PR state](pvt-gas-composition-state.md) | Composition, Tc/Pc/w per component, masses, all k_ij, p/T and reference p/T, gas assumptions at both states | Z, rho, Bg, dZ/dp, Cg | Two assumed homogeneous states, well-conditioned unique root and numeric PR envelope; no flash |
| [Binary transport](pvt-dilute-gas-mixture-viscosity.md) | Two mole fractions, masses, pure viscosities, η12 and A*12 at a common T | Dynamic viscosity μ0 | Zero-density limit, without p or density correction |

No "complete state" container is added. Composition and temperature may coincide
in both calls, but that does not equate the regime. The current PR state requires
positive pressure and its A/B limits; it does not accept p=0. Transport is μ0, not
μ(p) at that pressure. Therefore **there is no accredited finite-pressure state
intersection for all outputs simultaneously**. A low-pressure PR evaluation does
not by itself certify that μ0 is a good approximation there either.

The profile documents existing conditional capabilities, not a field certificate
or automatic catalog. Viscosity is not attached to dense states.
k_ij is not interpreted as η12/A*12 nor are latter deduced from Z or
pseudocriticals. The user supplies sources for each magnitude; a label keeps
provenance but does not authenticate physical validity. PR g/mol masses are not
mixed with transport kg/mol without explicit conversion by 1000.

## Thermodynamic evidence and its limit

The [PR evidence spec](pvt-gas-composition-evidence.md) documents eight density
comparisons of CH4/N2, CH4/CO2 and CH4/H2S, with explicit constants and k_ij=0
chosen before evaluation. They are not a universal calibration nor authorize
extrapolation to all mixtures. Their aggregate deviations and limitations are
kept; this PR neither repeats nor artificially improves those measurements.

The Decimal oracles of [PR state](pvt-gas-composition-state.md) verify the
Z/rho/Bg/Cg implementation. A measured density and Z deduced from it with the same
mass are not two independent experimental verifications. Bg and Cg remain
calculated properties of that EOS and explicit reference, not properties
experimentally verified by those eight points.

## Retained CO2/N2 transport comparison

The open primary source [Vogel, Bich and Hellmann (2023), International Journal
of Thermophysics 44:129](https://doi.org/10.1007/s10765-023-03233-y), section 3
and tables 1/5, was consulted in publisher HTML and PDF. Table 1 contains pure
and mixture viscosities extrapolated to the zero-density limit; table 5 contains
A*12 of a non-spherical potential and η12 deduced by composition. They are not
direct measurements at zero density. η12 values of one composition and the average
are not independent data of that same mixture viscosity.

It was chosen **before evaluating** to use only the η12 column of the first
composition to predict the other two at the same temperature. The η12 average is
excluded: it includes information from the retained compositions. No parameter
is fitted in the package nor changed by the verification result.
It is retained transfer between compositions, not an independent instrumental
campaign nor a statistical generalization test.

Reproducible procedure, with files the reader obtains outside the repo:

1. Obtain from the publisher [table 1](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/1)
   and [table 5](https://link.springer.com/article/10.1007/s10765-023-03233-y/tables/5).
   Check title, numbering, headers/units and notes. Save both captures outside
   the checkout; do not turn them into fixtures nor download in tests.
2. Choose all seven common main temperature rows. Omit only the final row marked
   as a check measurement in the note, a decision prior to evaluation. Match by
   decimal string of T, not by order of HTML objects. Table 1 has two panels for
   those same T.
3. For each T, take pure viscosities from table 1 and η12 **from the first
   composition column** of table 5, with A*12 of that row. Do not use the Average
   column, parameters derived from other compositions or infer η12 from the target.
4. Retain the other two compositions of table 1 as targets. Convert their fractions
   with Decimal and complement with `1-x`, without normalization.
   Convert viscosities μPa*s→Pa*s by 1e−6. Fix molar masses CO2=44.0098
   and N2=28.01348 g/mol, coherent with the public choice already documented in
   the PR spec; they are not changed to reduce residuals. Transport API receives
   kg/mol and row temperature K, `regime='zero_density_limit'`.
5. Call `binary_dilute_viscosity`, retain every rejection and compute
   `100*(μ_calculada/μ_retenida-1)`. Report only aggregates; do not store
   measured compositions/T/viscosities in distributed fixtures or suite.

Consulted HTML captures (SHA256 of complete bytes; web presentation may change
and require semantic review before repeating): table 1
`1f2f4b4e4c369f983c9ba2c6ee7908fc4742cf7cc0b6a7593d67fa3b53573392`;
table 5 `6b83931aa48ec81746dec683ca71e2526bd71281d722cd689efae6ae82eaf0ec`.

Result of the **14 retained comparisons**, without rejections: minimum deviation
−0.06096250 %, maximum +0.11362429 %, mean absolute 0.05045352 %. These aggregates
include parameter/table rounding and first-order model dependence.
Campaign uncertainties or correlations were not propagated; agreement within
experimental uncertainty or a uniform bound is not claimed. The evaluator's
2e−15 synthetic algebraic accuracy is not physical precision here.

The published pair parameter depends on the first experimental composition.
The two retained ones are not used to select it, but share preparation, pure
properties, instrument and extrapolation. This limitation prevents presenting
the 14 comparisons as fully independent experiments. They do not validate
μ at positive pressure, H2S, ternary mixtures or a multicomponent acid system.

## Portable test of contract separation

[cases/pvt-gas-composition-bounded-profile.json](cases/pvt-gas-composition-bounded-profile.json)
is exclusively synthetic: CO2/N2 are class identities with Tc/Pc/w/masses rounded
to test the API, not a real characterization nor copies of the preceding tables.
k_ij=0.02 is declared synthetic. State 5000 kPa/400 K, calculation reference
100 kPa/400 K and explicit gas assumptions.

The PR oracle uses Decimal90 bisection of the dimensional EOS p(v) and derivative
with respect to v, without the production cubic/derivative. Z, volume, density,
Bg and Cg are compared. A second rational oracle solves the two-component
transport linear system with hypothetical viscosities/interaction, independent of
the production determinant formula. It is labeled zero density, although it shares
composition/T with the PR example.

The test calls both public APIs; it verifies g/kg conversion and composition
conservation, μ0 output without pressure and PR state without μ, immutability,
rejection of injecting μ into the state, pressure into transport, dense regime,
zero pressure into PR and omitting k_ij. It does not implement an object with
incompatible physical properties nor execute network or measured data during tests.

## Coverage decision

**Two separate blocks** are documented and checked: PR state properties with
explicit parameters/reference, and dilute binary transport with external pair,
including a retained public CO2/N2 comparison. This profile can be used as a
bounded independent contract of calculated properties.

The general gas-by-composition/impurities item remains partial if it requires
Z/rho/Bg/Cg and μ **at the same state**: a viscosity law with density correction,
grounded pair inputs and evidence in a common domain are missing. That overlap
is not faked nor is a regression tolerance taken as physical validation.
Stability/flash, broad empirical ranges and external selectors also remain
outside. No exclusion implies that the algebraic evaluator of each block is
incomplete within its contract. TODO, index, modules, dependencies or CI are not
modified.
