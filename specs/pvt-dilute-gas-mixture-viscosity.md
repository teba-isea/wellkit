# Dilute binary viscosity with supplied interaction

## Verified primary scientific source

[Vogel, Bich and Hellmann (2023), International Journal of Thermophysics
44:129](https://doi.org/10.1007/s10765-023-03233-y) is used, open-access full text
from the publisher, section 3, equations **13, 15 and 17**. It is their binary
formulation in the zero-density limit of the first-order kinetic approximation.
Interaction η12 and A*12 are inputs, distinct from pure viscosities. Wilke is not
used: reading its original equation at sufficient resolution was not resolved.

Writing x=y1, y=y2, r=m2/m1, a=5/(3A*12),
`c=2xy m1 m2/[η12(m1+m2)²]`, the equations give:

```text
H11 = x²/η1 + c(a+r)
H22 = y²/η2 + c(a+1/r)
H12 = H21 = -c(a-1)
ηmix = (x² H22 + y² H11 - 2xy H12)/(H11 H22 - H12²)
```

Masses enter only as ratios; molar masses on the same basis may be used. A*12 is a
dimensionless cross-section ratio. This delivery is limited to those equations,
without their density extensions or interaction inferences from measurements.

## Independent API contract

`wellkit._kernels.pvt.dilute_gas_mixture_viscosity.binary_dilute_viscosity`
requires exactly two `DiluteComponent(name, mole_fraction,
molar_mass_kg_per_mol, viscosity_pa_s)` objects. Names identify consumer inputs;
they do not query a species registry nor select a correlation.
Viscosities are **dynamic**, not kinematic. Pa*s is returned.

Required:

- `interaction_viscosity_pa_s`: positive η12, supplied for the pair;
- `cross_section_ratio`: positive A*12, supplied for the same pair;
- `temperature_k`: positive common temperature of all those properties;
- `temperature_unit='K'`, `molar_mass_unit='kg/mol'`, `viscosity_unit='Pa*s'`;
- `composition_basis='mole_fraction'`, `regime='zero_density_limit'`.

Pure and interaction properties must correspond to that temperature and
zero-density basis. Temperature is explicit metadata; the routine **does not**
compute a T dependence. Changing only that metadata keeps the numeric value: the
consumer must supply new properties if T changes.
Experimental compatibility of supplied data or phase stability is not determined
by labels.

Both fractions are in [0,1] and their `math.fsum` sum in binary64 must be exactly
1.0. They are not normalized nor are percentages, masses or volumes converted to
mole fractions. Each name is a string non-empty after checking spaces; supplied
names must differ and are preserved unchanged.
Molar mass/viscosity of both components, even one with zero fraction, are
validated as positive finite. All numbers are incorporated int/float, without bool,
numeric subclasses or strings; converted to finite float.

Immutable output `DiluteViscosity` records viscosity, temperature, components,
η12, A*12 and regime. It does not mutate inputs. For x=0 or y=0 it returns exactly
the present component's viscosity, pure limit; interaction data remain required
and valid. In the interior it uses exact rational arithmetic of the float inputs
and rounds only the final quotient to float.

With positive data, the determinant is positive: its quadratic contribution in c
contains `a(r+1/r+2)>0`, besides positive diagonal terms. No epsilon is imposed
nor small determinant clipped. Rational arithmetic avoids cancellation and
intermediate overflow, even if the result is representable but H would not be in a
direct float evaluation. It does not make physical data exact nor remove rounding
prior to float conversion.

## Independent algebraic oracle

The [fixture](cases/pvt-dilute-gas-mixture-viscosity.json) contains hypothetical
A/B components, without real gas identity, at 350 K and viscosity scale
u=1e−5 Pa*s. There are no measured rows, experiment-fitted parameters or code from
another implementation.

For x=1/4, y=3/4, M1=0.02, M2=0.04 kg/mol, η1=u, η2=2u, η12=3u/2 and A*=1,
the kinetic system has an independent matrix, expressed in 1/u:

```text
H = [[115/432, -1/27], [-1/27, 347/864]] / u
```

The test solves `H z = [x,y]` by elimination and substitution, and evaluates
`[x,y]·z`. This mixture oracle is **2609u/1459**, without calling the module's
construction equations or using its determinant formula. It also verifies the
diagonal mass-equality limit, η1=u, η2=4u, η12=2u and A*=5/3, which gives 2u
(up to A* rounding). Splitting an identical hypothetical species into two labels
with η1=η2=η12 and equal masses returns that same viscosity for several fractions
and A*. Permutation, homogeneity when scaling all three viscosities, invariance
when scaling both masses, pure-component continuity and immutability are checked.

The error compared against these oracles is **algebraic/numerical**, relative
tolerance 2e−15 in ordinary cases. It is not measurement error nor a physical
error bound of the model. No experimental comparison was performed in this
delivery; no measurement uncertainties are assigned to synthetic data nor
agreement with experiments claimed. A future comparison would need to obtain pure
and interaction viscosities consistent with composition/T/basis and independent
mixture measurements outside the package, separating input uncertainty, model
truncation and numerical rounding. Repeating this formula as a physical oracle
would not suffice.

## Scope and remaining gap

**Algebraic binary zero-density evaluation with explicit external pair transport**
is implemented and checked. It is not a viscosity prediction from composition and
thermodynamic state alone. η12 is not invented by averaging η1/η2 nor is A* fixed
to a default constant.

Pressure or density are not accepted; supplying them as arguments raises
`TypeError`, instead of faking a correction. Zero density is the mathematical
dilute limit, not a claim of suitability at a specific positive pressure.
There is no moderate-pressure correction, dense acid gas, multicomponent mixture,
EOS, PVT, equilibrium, unit conversion or pure-component correlation.
Sweet-gas Lee is neither invoked nor reused. An N2/CO2 or impurity composition
could only use this API after supplying its pair transport and justifying the
regime: names do not certify those properties or empirical validation.

The general gas-by-composition/impurities item remains partial. The new contract
provides a testable dilute mixture; it does not replace a viscosity validated at
reservoir pressure/T/composition. It modifies no previous APIs or specs, TODO,
dependencies or infrastructure.

## Errors and extremes

`DiluteViscosityError(ValueError)` exposes stable `.code`:
`unsupported_units`, `unsupported_basis`, `binary_required`, `invalid_component`,
`invalid_name`, `duplicate_name`, `invalid_fraction`, `fraction_sum`,
`invalid_molar_mass`, `invalid_viscosity`, `invalid_temperature`,
`invalid_interaction_viscosity`, `invalid_cross_section_ratio`,
`nonpositive_matrix` (defensive guard) and `viscosity_range`.

The last rejects infinite, non-positive or zero-underflowed output; it does not
substitute artificial limits. Tested finite extremes are algebraic stress, not
physical ranges. An invalid iterable may raise standard `TypeError`.
There are no dependencies or network access in API or tests.

## Synthetic public example

```python
from wellkit._kernels.pvt.dilute_gas_mixture_viscosity import (
    DiluteComponent, binary_dilute_viscosity)

result = binary_dilute_viscosity(
    [DiluteComponent('A', .25, .02, 1e-5),
     DiluteComponent('B', .75, .04, 2e-5)],
    interaction_viscosity_pa_s=1.5e-5, cross_section_ratio=1,
    temperature_k=350, temperature_unit='K', molar_mass_unit='kg/mol',
    viscosity_unit='Pa*s', composition_basis='mole_fraction', regime='zero_density_limit')
assert abs(result.viscosity_pa_s / (2609/1459*1e-5) - 1) < 2e-15
```
