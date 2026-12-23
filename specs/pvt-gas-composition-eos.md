# Gas volume by composition: original Peng–Robinson (1976)

## Status and scope

Independent contract: `wellkit._kernels.pvt.gas_composition_eos`. It computes Z and
molar volume for a supplied composition, under the caller's explicit
assumption of homogeneous gas. It accepts only one real root separated
numerically. It does not determine phase, stability, equilibrium, dew point or
flash. A unique root of the cubic does not certify stability or that the state
is gaseous.

## Sources and decisions

Peng, D.-Y. and Robinson, D. B., *A New Two-Constant Equation of State*, Industrial
& Engineering Chemistry Fundamentals 15(1), 59–64 (1976),
[original DOI](https://doi.org/10.1021/i160057a011),
[visual copy of the article](https://www.slideshare.net/slideshow/peng-amp-robinson-1976/67750123).
Page 60 was inspected visually: equations 4–10, 12–13, 17–18 and 20–22.
The [official NIST TDE specification](https://trc.nist.gov/TDE/Help/TDE103b/Model_Fitting_Control_Center/Activity_Coefficient_Model_Fitting/BinaryEOS-Peng-Robinson.htm)
confirms the coefficients and symmetric mixing rule. The untranslated original
formulation is implemented, without later alpha or volume changes.

For each component, with `Tr_i=T/Tc_i`:

```
kappa_i = 0.37464 + 1.54226*w_i - 0.26992*w_i²
alpha_i = [1 + kappa_i*(1 - sqrt(Tr_i))]²
a_i = 0.45724*(R*Tc_i)²*alpha_i/Pc_i
b_i = 0.07780*R*Tc_i/Pc_i
a = sum_i sum_j y_i*y_j*(1-k_ij)*sqrt(a_i*a_j)
b = sum_i y_i*b_i
A = a*p/(R*T)²; B = b*p/(R*T)
p = R*T/(v-b) - a/(v²+2*v*b-b²)
Z³ + (B-1)*Z² + (A-3*B²-2*B)*Z - A*B+B²+B³ = 0
v = Z*R*T/p
```

The implementation mixes equivalent dimensionless parameters to cancel R
before computing A and B. It uses `R=0.00831446261815324 kPa m³/(mol K)`, the
product of the exact SI constants `k_B` and `N_A` divided by 1000;
[NIST CODATA](https://physics.nist.gov/cgi-bin/cuu/Value?r=).
There is no implicit standard state. Volumes correspond to the supplied absolute
pressure and temperature, without using Zsc=1.

## Inputs

```python
from wellkit._kernels.pvt.gas_composition_eos import (
    PRComponent, PRInteraction, gas_volume_peng_robinson1976,
)

# Deliberately synthetic properties, independent of any methane catalog.
components = [PRComponent(
    name="HC-A", species_class="hydrocarbon", mole_fraction=1.0,
    critical_temperature_k=200.0, critical_pressure_kpa=4500.0,
    acentric_factor=0.01, source="Synthetic example, not field data",
)]
state = gas_volume_peng_robinson1976(
    components, interactions=[], pressure_kpa=1000.0,
    temperature_k=400.0, gas_phase_assumed=True,
)
assert abs(state.z_factor - 0.9910885702814650) < 2e-13
assert abs(state.molar_volume_m3_mol - 0.003296147547553673) < 2e-15
```

`PRComponent` requires a unique name, class (`hydrocarbon`, `CO2`, `H2S` or `N2`),
mole fraction, Tc in K, Pc in absolute kPa, acentric factor and a non-empty
`source` reference. It does not provide properties, molecular weights or C7+.
The reference is kept as caller traceability; the library does not check the
authenticity or physical pertinence of that reference.

From 1 to 32 components; fractions in [0,1], `math.fsum(y_i)==1.0` exactly
in binary arithmetic. Any other sum is rejected. There is no normalization;
the caller must explicitly make any composition change.
Rows with zero fraction are also validated.

`interactions` is required, even for the pure case (empty collection).
For **each distinct pair**, including rows with zero fraction, a
`PRInteraction(component_1, component_2, kij, source)` is required. Each pair is
supplied once, in any order; imposed symmetry, diagonal k_ii=0 by the pure
parameter convention. Diagonal pairs, duplicates or unknown names are not
accepted. A k_ij=0 requires explicit supply and reference.
CO2, H2S and N2 keep separate identities; interactions between them are not
inferred and no acid correction is applied to them. This quadratic rule is
not Kay or Wichert–Aziz.

`PRGasVolume` is immutable: it contains rows and pairs ordered by name,
p and T, A, B, Z, molar volume m³/mol and `root_policy="unique_real_root"`.
Accepted numbers are finite `int`/`float`, excluding booleans.

## Implemented domain and root selection

The **numeric envelope of this API**, not a universal experimental validation
range for acid gases, requires:

- p, T, Tc_i, Pc_i positive; `-0.5 <= w_i <= 0.5`.
- `-1 <= k_ij <= 1`, `0.2 <= T/Tc_i <= 5` for each row and
  `1+kappa_i*(1-sqrt(T/Tc_i)) > 0`.
- `1e-5 <= A <= 5` and `1e-5 <= B <= 0.5`.

The formulation allows explicit impurity parameters to be used; physical
accuracy depends on their data and interactions. The synthetic cases verify
the equation and the algorithm, **not calibration of H2S/CO2/N2 or field
suitability**. Success is not guaranteed at every point of the envelope:
states with more than one real root or poorly conditioned states are rejected.

For coefficients c2,c1,c0 of the monic cubic, form
`P=c1-c2²/3`, `Q=2*c2³/27-c2*c1/3+c0` and `D=(Q/2)²+(P/3)³`.
If `abs(D)<=1e-12*max(abs((Q/2)²),abs((P/3)³),1e-30)`, it is rejected for
numerical ambiguity. If D<0 it is rejected for multiple roots. For positive D
the root is bracketed between B and `1+max(abs(c2),abs(c1),abs(c0))` (Cauchy
bound), signs are checked and bisection runs until 100 steps or float
stagnation. Separation `Z-B>1e-10*max(1,Z)`, cubic slope >1e-8 and residual
relative to the sum of absolute terms <=1e-13 are required. This policy does
not automatically select a liquid or gas branch in coexistence.

`GasCompositionEOSError(ValueError)` exposes `code` and `field`. Codes:
`invalid_number`, `invalid_text`, `invalid_collection`, `invalid_component`,
`duplicate_component`, `unsupported_species`, `species_mismatch`,
`sum_not_one`, `invalid_interaction`, `invalid_pair`, `duplicate_pair`,
`missing_pair`, `invalid_domain`, `gas_assumption_required`,
`ambiguous_root`, `non_unique_root`, `numerical_failure`.

## Synthetic cases and acceptance

[Portable JSON fixture](cases/pvt-gas-composition-eos.json): five cases,
pure, dilute and a synthetic mixture with all three impurities; two states of
the same mixture use a **chosen** reference 100 kPa/300 K. The oracle uses
90-digit Decimal, dimensional parameters and bisection of the p(v) equation,
without using the cubic or the production algorithm. The test reproduces it.
It includes Z, v, A and B as decimal strings to avoid precision loss.

The tests also compare a p/T grid, pure and zero-fraction reduction,
permutation invariance, an independently constructed Decimal spinodal limit
and rejections of data, pairs and domain. A volume ratio for the same
composition shows how to obtain reservoir/reference volume without assuming a
reference Z; an explicit synthetic molar mass checks rho=M/v. No Bg or density
API is added and modules validated only for sweet gas are not called.

The item `Gas properties by composition, with impurities in the compared
ranges.` remains **partial**. Physical validation of parameters and real
mixture states, acid viscosity and the other unverified composed properties
are still missing. There is no Wichert–Aziz correction, Lee viscosity for acid
gas, flash, stability, derivatives or parity with historical selectors. The
Kay, gas-by-gravity, Kareem, transport and water modules are not modified.
