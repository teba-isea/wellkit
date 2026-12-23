# Gas state by composition with original Peng–Robinson

## Status and scope

API: `wellkit.fluids.gas_from_composition`, stable, also through `wellkit.call`.
It composes the accepted [Peng–Robinson 1976](pvt-gas-composition-eos.md) EOS with
component molar masses and an explicit reference state. It returns Z, density,
volume factor Bg, dZ/dp and isothermal compressibility Cg.
Both states are homogeneous gas **assumed by the caller**; stability, equilibrium
or flash are not computed. A unique root does not prove a gas phase. With three
roots above B each state uses the gas root only when it has the lower Gibbs
energy of the two outer roots ([root rule](pvt-gas-composition-eos.md)).

## Sources and decisions

Peng and Robinson, *A New Two-Constant Equation of State*, I&EC Fundamentals
15(1), 59–64 (1976), [DOI](https://doi.org/10.1021/i160057a011). **The original
was not read** (paywalled); constants and mixing rule come from the reprints
listed in the [EOS specification](pvt-gas-composition-eos.md), which also states
the constants used. Kay, Wichert–Aziz, Kareem or Lee are not used.

The following relations are algebraic derivations of that EOS, not a new empirical
correlation. At constant T and composition, with component properties and k_ij
constant with respect to p:

```
F = Z³ + (B-1)*Z² + (A-3B²-2B)*Z - AB+B²+B³ = 0
A' = A/p; B' = B/p
F_Z = 3Z² + 2(B-1)Z + A-3B²-2B
F_A = Z-B
F_B = Z² - (6B+2)Z - A+2B+3B²
dZ/dp = -(A*F_A + B*F_B)/(p*F_Z)
Cg = -(1/v)*(dv/dp) = 1/p - (1/Z)*(dZ/dp)
M = sum_i(y_i*M_i)
rho = (M/1000)/v
Bg = v_reservoir/v_reference
```

The implementation first computes `p*dZ/dp` and then
`Cg=(1-p*dZ/dp/Z)/p` to avoid dividing intermediate terms by p.
`math.fsum` reduces cancellation when forming the slope and numerator.
It does not evaluate shifted pressures or differentiate outside the domain.

## Inputs

`components` and `interactions` have the complete contract of the base EOS:
`PRComponent` requires mole fraction, Tc K, absolute Pc kPa, acentric factor,
class and reference; `PRInteraction` requires k_ij and reference for each pair,
even for CO2/H2S/N2 and zeros. Fractions with exact `math.fsum(y)==1.0`,
without normalization. The identities of the three impurities are kept.
The mixing rule is PR, without additional acid correction.

`molar_masses` is required: one row `ComponentMolarMass(name, molar_mass_g_mol, source)`
for **each** component, including zero fractions, without extra or duplicate
names. Positive finite mass in g/mol and non-empty reference; there is no catalog
or mass inferred from gravity. References are kept, without authenticating their
physical validity. Changing mass modifies M and rho, not the EOS, Bg or Cg.

`pressure_kpa`, `temperature_k`, `standard_pressure_kpa`,
`standard_temperature_k` are required. The API applies the gas-phase hypothesis
at both states. Both pressures are **absolute** and temperatures are in K.
There is no default standard state. The caller chooses and declares the state to
use as standard or reference; the API solves another root there with the same
composition and data.
It does not assume reference Z equal to one, nor component or condensate loss.

`CompositionGasState` is immutable and contains `reservoir` and `standard`
(`PRGasVolume` results with their inputs and roots), masses ordered by name,
`molar_mass_g_mol`, `density_kg_m3`, `formation_volume_factor_m3_m3`,
`dz_dp_per_kpa` and `compressibility_per_kpa`. Properties `z_factor` and
`standard_z_factor` access each root.
Bg expresses reservoir-state m³ per reference m³; Cg and dZ/dp are in kPa⁻¹.
They are not automatically converted to psi, scf or bbl.

```python
from wellkit.fluids import ComponentMolarMass, PRComponent, gas_from_composition

# Synthetic values; HC-A does not designate a physical catalog component.
rows = [PRComponent("HC-A", "hydrocarbon", 1.0, 200.0, 4500.0, 0.01,
                    "Synthetic EOS parameters")]
state = gas_from_composition(
    rows, interactions=[],
    molar_masses=[ComponentMolarMass("HC-A", 16.0, "Synthetic mass")],
    pressure_kpa=1000.0, temperature_k=400.0,
    standard_pressure_kpa=100.0, standard_temperature_k=400.0,
)
assert abs(state.z_factor - 0.9910885702814650) < 2e-13
assert abs(state.standard_z_factor - 0.9990816953472512) < 2e-13
assert abs(state.density_kg_m3 - 4.854151632828101) < 2e-11
assert abs(state.formation_volume_factor_m3_m3 - 0.09919995280636104) < 2e-13
assert abs(state.compressibility_per_kpa - 0.0010086844820427683) < 2e-15
```

## Domain and rejections

Each state must separately pass the base EOS domain: 1–32 components, w in
[-0.5,0.5], k_ij in [-1,1], T/Tc_i in [0.2,5], positive alpha root, A in
[1e-5,5], B in [1e-5,0.5], no coinciding roots, a stable gas root, Z>B and
residual checks. These limits are an implemented numeric envelope, **not
experimental acid-gas validation ranges**.

This composition adds a stricter margin on **both** roots:

```
F_Z > 1e-3*max(1, 3Z² + abs(2(B-1)Z) + abs(A-3B²-2B))
```

A reservoir state that fails is rejected. A standard state without a usable gas
root (`gas_root_not_stable`, `ambiguous_root` or `ill_conditioned_root`) does not
discard the reservoir state: `standard`, `standard_z_factor` and
`formation_volume_factor_m3_m3` are None and `standard_unavailable_reason`
repeats the refusal. A heavy gas can be stable hot and at pressure but not at
standard conditions. Invalid standard conditions still raise.
No derivative is returned near degeneracy nor Bg supported by an ill-conditioned
root. Finite dZ/dp, no underflow of a non-zero result, finite positive Cg and
representable finite positive M/rho/Bg are required. Success at every point of
the envelope is not promised.

`GasCompositionStateError(ValueError)` exposes `code` and `field`. Errors inherited
from EOS keep their code with prefix `reservoir.` or `standard.` in the field,
for example `gas_root_not_stable` in `reservoir.root`.
Own codes: `invalid_collection`, `invalid_text`, `invalid_number`,
`invalid_domain`, `invalid_molar_mass`, `duplicate_molar_mass`,
`molar_mass_names_mismatch`, `ill_conditioned_root`, `numeric_range`,
`nonpositive_compressibility`.

## Evidence and pending scope

[JSON fixture](cases/pvt-gas-composition-state.json): four synthetic cases (pure,
dilute, dense and mixture with CO2/H2S/N2) and portable rejections. The reproducible
oracle in the tests uses Decimal90, dimensional parameters, bisection of p(v) and
its independent derivative:

```
dp/dv = -RT/(v-b)² + a*(2v+2b)/(v²+2vb-b²)²
Cg = -1/(v*dp/dv)
dZ/dp = [v+p/(dp/dv)]/(RT)
```

It also compares five-point finite differences of Z with steps 0.001 and
0.0005 kPa, a p/T grid, conditioning near the cubic triple point and independent
failures of each root. Fixture cases: relative tolerance 5e-12 for states,
absolute difference <=2e-15 kPa⁻¹ for dZ/dp against finite differences. Grid and
near-margin case: relative tolerance 2e-9 in Cg; this is numerical evidence in
those cases, not a uniform empirical error guarantee. Identity Bg=1 in equal
states, mass consistency and g/kg conversion, and generators/permutations are
verified.

## Measured error against real mixtures

Against eight published densities of methane binaries with N2, CO2 or H2S,
k_ij = 0, 293–313 K and 3.0–8.0 MPa, the density error is **−6.3 % to +4.3 %**
(mean absolute 3.1 %) and 7 of the 8 exceed the measurement uncertainty. Details
and sources: [independent comparisons](pvt-gas-composition-evidence.md). Outside
those systems, ranges and k_ij = 0 the error is unmeasured. Bg, Cg and dZ/dp are
not compared with measurements. No acid viscosity is returned. There is no
flash, equilibrium composition or validated field suitability. A published
three-root n-butane/n-pentane vapour
([Chemical Engineering Education 35(2), 2001, pp. 112–113](https://journals.flvc.org/cee/article/view/122983/121996))
checks the equation and the root choice, not accuracy.
