# Explicit Z from Kareem, Iwalewa and Al-Marhoun

## Status and scope

`wellkit._kernels.pvt.gas_z.z_kareem` is implemented, an independent Z contract in
pseudoreduced coordinates. It partially advances «Gas properties from specific
gravity»: it allows an explicit composition of existing pseudocritical, Z and Bg
APIs in their common domains. The broad item remains open: it does not implement
gas viscosity or compressibility, impurity corrections, composition or all
historical families. It is not recovery of selectors, exact DAK or
Hall–Yarborough, nor does it promise field suitability.

## Sources and decisions

Kareem, L.A., Iwalewa, T.M. and Al-Marhoun, M., *New explicit correlation for the
compressibility factor of natural gas: linearized z-factor isotherms*, Journal of
Petroleum Exploration and Production Technology 6, 481–492 (2016), electronic
publication 2015, [DOI and original HTML](https://link.springer.com/article/10.1007/s13202-015-0209-3),
[original PDF](https://link.springer.com/content/pdf/10.1007/s13202-015-0209-3.pdf).
Pages 486–487 and 490–491 were visually inspected and compared with the HTML
equations and [HTML table 3](https://link.springer.com/article/10.1007/s13202-015-0209-3/tables/3).
The original is open access under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
This is a new mathematical implementation: it adds domain and gas validation,
without copying vendor software code or data.

Equations 14–15 and exclusively table 3 are pinned. They are not mixed with
different roundings from table 4, simplified equations 16–17 or implicit
equations cited in the article.

## Autonomous formula

For P=Ppr, T=Tpr and t=1/T, coefficients a1…a19 are:

```text
(0.317842, 0.382216, -7.768354, 14.290531, 0.000002,
 -0.004693, 0.096254, 0.166720, 0.966910, 0.063069,
 -1.966847, 21.0581, -27.0246, 16.23, 207.783,
 -488.161, 176.29, 1.88453, 3.05921)

A = a1 t exp(a2 (1-t)²) P
B = a3 t + a4 t² + a5 t⁶ P⁶
C = a9 + a8 tP + a7 t²P² + a6 t³P³
D = a10 t exp(a11 (1-t)²)
E = a12 t + a13 t² + a14 t³
F = a15 t + a16 t² + a17 t³
G = a18 + a19 t
seed = (1+A²)/C - A²B/C³
y = DP/seed
Z = DP (1+y+y²-y³) / ((DP+Ey²-Fy^G) (1-y)³)
```

It is an explicit multistage expression; there is no search or root selection of an
implicit equation. `seed` is only an intermediate, not output. The correction is
not repeated until convergence. C>0, seed>0, 0<y<1, denominator>0 and positive
finite Z are checked; an invalid result is not replaced by another model nor values
clipped.

## Inputs

```python
from wellkit._kernels.pvt.gas_z import z_kareem
z = z_kareem(pressure_reduced=3, temperature_reduced=1.6,
             dry_hydrocarbon_gas=True)
```

Three required keyword-only arguments. Ppr must be in (0,15] (fitted from 0.2; see [low pressure](pvt-gas-state.md)), Tpr in [1.15,3],
both inclusive, dimensionless. The 1.05 cited at the beginning of the article
describes the general problem; it is not this new correlation's limit. No
extrapolation below 1.15, nor to zero pressure or standard conditions outside the
range. There is no tolerance to accept inputs exterior to the domain.

Ppr=p/Ppc requires absolute pressures in the same unit; Tpr=T/Tpc requires
absolute temperatures in the same scale. The API receives the ratios; it does not
convert psig or °F, nor infer Ppc/Tpc or composition. Output is a dimensionless
`float` Z without rounding.

`dry_hydrocarbon_gas` must be exactly `True`: the caller states a dry hydrocarbon
natural gas phase appropriate for the corresponding-states model, without
impurities requiring correction. Gravity alone does not establish composition,
dryness or phase; the contract does not compute phase separation or corrections
for CO2/H2S/N2/water. The article does not provide an impurity-limit matrix for
this formula, so admissible percentages are not invented.

## Explicit composition with accepted APIs

```python
from wellkit._kernels.pvt.gas_gravity import pseudoreduced_mccain, bg_from_z
state = pseudoreduced_mccain(gas_specific_gravity_air=0.75,
    pressure_psia=2500, temperature_rankine=640, dry_hydrocarbon_gas=True)
z = z_kareem(pressure_reduced=state.pressure_reduced,
    temperature_reduced=state.temperature_reduced, dry_hydrocarbon_gas=True)
bg = bg_from_z(pressure_psia=2500, temperature_rankine=640, z_factor=z,
    standard_pressure_psia=14.65, standard_temperature_rankine=519.67,
    standard_z_factor=0.99, dry_hydrocarbon_gas=True)
```

The caller validates both domains and passes each result explicitly. McCain
accepted pseudocriticals keep coefficient 131.0; it is not changed to 131.07 from
Kareem's example. Bg receives its required reference and Zsc. The example
reference lies outside Kareem's Ppr domain, so it is not evaluated there nor is
Zsc=1 assumed. It is not automatically connected to water Cw.

## Rejections

`GasZInputError` inherits from `ValueError`, with stable `code` and `field`
attributes. First Ppr,Tpr type/finiteness are validated, then their domains in
that order and finally the gas statement. Finite `int`/`float` are accepted except
booleans. There is no global state and failure is total.

| Code | Condition |
| --- | --- |
| `invalid_number` | Wrong type, boolean, non-finite or integer not convertible to float |
| `invalid_domain` | Ppr not in (0,15] or Tpr outside [1.15,3] |
| `unsupported_gas` | Gas statement other than True |
| `correlation_undefined` | Invalid intermediate; field indicates c, seed, reduced_density, denominator or z_factor |

Missing or unknown arguments raise `TypeError`. No invalid intermediates were
observed in the tested synthetic grid; that does not formally prove absence of
singularities for all real numbers in the rectangle.

## Synthetic cases and acceptance

The [portable synthetic fixture](cases/pvt-gas-explicit-z.json) contains seven own
states and five rejections, plus a composed case with previous APIs. The
independent oracle uses 80-digit Decimal, Horner, a common-denominator form for y
and exp(G ln(y)) for the non-integer power. Relative tolerance 1e-11. It does not
replace experimental validation nor reproduce a vendor database.

The original numerical example has a discrepancy kept as a limitation, not
corrected with invented coefficients. At Ppr=3.0153 and Tpr=1.6155, table 3 and
equations 14–15 produce Z=0.8255204644828577; p. 491 prints 0.8242. Its printed
E,F,G (6.56232,-17.08860,3.80547) are not reproduced either: approximately
6.52959,-16.61537,3.77819 are obtained. The text also labels the example pressure
as psig and forms its ratio without atmospheric correction.
Therefore comparison uses exclusively the printed reduced coordinates and does not
reproduce that physical conversion. Four-decimal agreement is not claimed.

The published graphical reading Z≈0.83 (figure 10) is compared with absolute
tolerance 0.005. Two approximate readings of figure 4 are compared with tolerance
0.02, distinct from the fixture's arithmetic precision. Table 5 of the article
reports maximum percentage error 5.9976 for equation 14; it is not a numerical
tolerance of our implementation nor a per-state guarantee.

Tests cover both corners and extremes, immediately exterior floats, types/
non-finite values, explicit composition with units and imposed Zsc, and a
representative grid of 2850 positive finite states. Wheel installation in a clean
venv outside the checkout, Python -I, import path check and full suite are
required. Modules and fixtures accepted in #25/#32 are not altered.

## Stable public function

`wellkit.fluids.gas_z_kareem(pressure_reduced=..., temperature_reduced=...)`, also
`wellkit.call` operation contract 1, is stable and returns Z as a float. Both
inputs are dimensionless. Ppr 0.2–15 and Tpr 1.15–3 are the article's own range;
Wellkit also answers under Ppr 0.2 ([evidence](pvt-gas-state.md)). Outside that the code is `invalid_domain`.

Original source: the article above, read. Published solved case: its example on
pp. 490–491, gravity 0.7, Ppr 3.0153 and Tpr 1.6155, with the Fig. 10 reading
Z = 0.83, held to 1 %. This function gives 0.8255. The printed 0.8242 is wrong by the
article's own tables, as shown above, and is not used.

Tests: [test_stable_water_gas.py](../tests/test_stable_water_gas.py).
