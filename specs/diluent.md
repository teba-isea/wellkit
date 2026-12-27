# diluent

## Status and scope

`wellkit.diluent`, stable in Python and `wellkit.call`. It gives the gravity and dead viscosity of a crude mixed with a lighter diluent, the diluent that reaches a target gravity or viscosity, and the net crude of a well that receives diluent. It is a separate module because net crude is a balance of measurements, not a fluid property.

Not covered: water-in-oil emulsions, asphaltene stability, solution gas of the blend, vapour loss, allocation between wells, pumps and transport.

## Stability and evidence of the gravity functions

`blend_density` with `ideal` volumes is a mass balance. With `api_12_3` it is a correlation whose
original, API MPMS 12.3, was not read: two independent reprints, AER Directive 017 and James,
print the same equation, each with a solved case, and James prints the data range. Crude or
diluent outside it is refused, never extrapolated. `diluent_for_api` inverts it by bisection and
reproduces James's three printed diluent volumes within 0.15 m³ in 1500. The equation is stated
at 15 °C and Wellkit applies it to densities at 60 °F, a difference no source quantifies. No
uncertainty of the shrinkage is given by either reprint, so the results carry none.

## Stability and evidence of the viscosity rules and the net crude

`blend_viscosity` and `diluent_for_viscosity` are stable for two rules of published equations, each with a solved case: `refutas` with that of Haverly, `shu` with the calculated table of a patent. Neither original paper was opened. Their error is that of the measured blends below, and no source gives one for naphtha or Orinoco crude. `wallace_henry` was removed: no source that could be opened prints a solved case of it.

`net_crude` is a volume balance defined here. It is stable on hand-worked cases, on two published shrinkage cases solved backwards, and on finite differences and random sampling for its error. No published solved case and no measured well has checked it.

## Sources

Opened:

- Alberta Energy Regulator, Directive 017, September 2026, [PDF](https://static.aer.ca/prd/documents/directives/Directive017.pdf). Appendix 7 prints equation 3 of API MPMS 12.3 and a solved case. Section 14.3.2 charges the shrinkage to the diluent and not to the heavier oil.
- H. James, Shrinkage Loses Resulting from Liquid Hydrocarbon Blending, [PDF](https://nfogm.no/wp-content/uploads/2014/04/Shrinkage-Loses-Resulting-from-Liquid-Hydrocarbon-Blending-by-James.pdf). The same equation, the density range of its data, a solved blend and the inverse case.
- S. Mohammadi and others (2019), Iranian Journal of Oil & Gas Science and Technology 8(1), [page](https://ijogst.put.ac.ir/article_55719.html). Equation 2, the double-log rule.
- H. R. Motahhari (2013), PhD thesis, University of Calgary, [PDF](https://www.ucalgary.ca/ENCH/AER/theses/2013%20PhD%20Thesis%20Hamed%20reza%20Motahhari.pdf). Equation 2.32, the Shu rule, and Appendix E, measured blends.
- F. Ramos-Pallares (2017), PhD thesis, University of Calgary, [PDF](https://www.ucalgary.ca/eng/ENCH/AER/theses/2017%20PhD%20Thesis%20Francisco%20Ramos%20Pallares.pdf). Table 2.1, the Shu rule again, and Appendix B, measured blends.
- A. Miadonye and A. J. Britten (2001), WIT Press, [PDF](https://www.witpress.com/Secure/elibrary/papers/CMEM01/CMEM01016FU.pdf), Table 2b, Lloydminster heavy oil with toluene.
- Haverly Systems, [Blending by Index](https://www.haverly.com/kathy-blog/716-blog-60-blend-index), a solved case of the double-log rule.
- US patent 10017698B2, Single solvent method and machine for separating bitumen from oil sand, [text](https://patents.google.com/patent/US10017698B2/en). Equations 1 to 3, the Shu rule again, and Table 4, six blends calculated with it.
- NIST Chemistry WebBook, viscosity and density of pentane, heptane and toluene.

Not opened, cited through the above: API MPMS 12.3, Shu (1984), Lederer (1933), Cragoe (1933).

## Inputs

API gravities are at 60 °F, with water at 999.016 kg/m³. The crude must be heavier than the diluent. The diluent fraction is over crude plus diluent before mixing, by volume or by mass as declared. The viscosity functions take both viscosities in cP and both densities in lbm/ft³ at one temperature. Net crude takes volumes at 60 °F over one interval, the basis of the water and sediment, and one standard deviation for each measured input. No argument has a default. Net crude uses the gravities only for `api_12_3`, and takes None for them otherwise.

## Rules

**Gravity.** With x the volume fraction of diluent and the two densities in kg/m³ at 60 °F:

```text
rho = ((1 - x) * rho_crude + x * rho_diluent) / (1 - S)
S = 0                                                                              ideal
S = 269 * C * (100 - C)^0.819 * (1/rho_diluent - 1/rho_crude)^2.28,  C = 100 x     api_12_3
```

The published equation gives percent with the factor 26900. The data behind it cover crude of 644 to 979 kg/m³ and diluent of 581 to 889 kg/m³, near 15 °C and 100 to 700 kPa. A crude or diluent outside is refused. The equation is in SI at 15 °C, and Wellkit uses the densities at 60 °F, 15.56 °C.

**Viscosity.** With w the mass fraction of diluent, nu in cSt and mu in cP:

```text
refutas        ln(ln(nu + 0.8)) = (1 - w) ln(ln(nu_c + 0.8)) + w ln(ln(nu_d + 0.8))
shu            ln(mu) = X ln(mu_c) + (1 - X) ln(mu_d),  X = a V_c / (a V_c + V_d)
               a = 17.04 (r_c - r_d)^0.5237 r_c^3.2745 r_d^1.6316 / ln(mu_c/mu_d)
```

V is the volume fraction and r the density in g/cm³, both at the temperature. The double-log rule is kinematic. Wellkit turns cP into cSt with the density of each component, and back with the ideal density of the blend. The index of the double-log rule has two printed coefficients, 14.534 and 14.543. They cancel from the blend.

Decisions the sources do not make:

- **Densities at the temperature.** Using densities at 60 °F instead moved the double-log result by up to 33 % on the condensate blends.
- **Double-log from 0.3 cSt, in both fluids.** The rule has no value when a fluid is at or below 0.2 cSt. Between 0.2 and 0.3 cSt its error on the condensate blends reached -39 %. The limit was chosen on the same blends that measure the rule, so the errors below flatter it.
- **Crude above diluent in cSt.** The double-log rule is refused otherwise. A crude can be more viscous in cP and less in cSt because it is denser.
- **Shu up to a = 1.** The weight is defined between 0 and 1. The limit is a crude of mu_d exp(a ln(mu_c/mu_d)) cP, which does not depend on mu_c.
- **Viscosities from 0.001 to 10⁹ cP.** Outside it an input is an error of units.

**Inverse.** The gravity and the two rules change in one direction with the fraction, so bisection finds the least diluent that reaches the target.

**Net crude.** Wellkit defines the balance. With G the gross liquid, f the water and sediment, D the diluent, and S from the volume method at x = D / (C + D), the crude C solves:

```text
blend basis   (C + D) (1 - S) = G (1 - f)
crude basis   (C + D) (1 - S) + C f / (1 - f) = G
```

Without shrinkage these are C = G (1 - f) - D and C = (G - D) (1 - f). The sign of the shrinkage follows section 14.3.2 of Directive 017: the crude is not reduced by it.

**Error.** The three standard deviations are taken as independent and carried to first order through the derivatives of the solved equation. `diagnostics` holds `not_distinguishable_from_zero` when the crude is at most twice its error. That limit is Wellkit's.

### Implied crude gravity

`implied_crude_api` solves the ideal-volume mass balance for the crude: ρ_c = ρ_b + R (ρ_b − ρ_d), R = V_d/V_c, with ρ = 141.5 ρ_w / (131.5 + API). Derivatives: ∂API_c/∂API_b = (1 + R)(ρ_b/ρ_c)², ∂API_c/∂API_d = −R (ρ_d/ρ_c)², and per 1 % of R, −0.01 R (ρ_b − ρ_d) 141.5 ρ_w/ρ_c². The diluent must be lighter than the blend (`diluent_not_lighter`); a crude below −10 degAPI is refused (`inconsistent_blend`), a Wellkit bound. Ignoring shrinkage makes the implied gravity tend low. The result does not check itself: it returns the blend read by construction. The test builds blends with `blend_density` and recovers the crude.

## Outputs

Each function returns a frozen record with units in the names. `BlendViscosity` and `DiluentForViscosity` have both rules, with a reason where one cannot be used, and `outside_evaluated`, the inputs beyond the measured blends below. `NetCrude` has volume, rate, error, the part of each input, the share of the gross liquid, the diluent fraction of the oil, water, shrinkage and `diagnostics`.

## Rejections

| Code | When |
| --- | --- |
| `invalid_gravity`, `invalid_fraction`, `invalid_viscosity`, `invalid_density`, `invalid_temperature`, `invalid_volume`, `invalid_interval`, `invalid_error` | A value is not a finite number inside its limits |
| `unknown_volume_method`, `unknown_fraction_basis`, `unknown_water_basis`, `unknown_rule` | A choice is not one of those listed |
| `diluent_not_lighter` | The diluent is not lighter or less viscous than the crude |
| `outside_shrinkage_data` | A gravity is outside the data of API MPMS 12.3 |
| `rule_not_applicable` | The named rule has no sound value for these fluids. The error names the crude or the diluent, its value in cSt (cP for Shu) and the limit |
| `target_unreachable` | The target is not between the crude and the diluent |
| `missing_diluent` | The diluent volume is None |
| `missing_gravity` | `api_12_3` is asked for without a gravity |
| `negative_net_crude` | The liquid without water and sediment is smaller than the diluent |

## Cases and acceptance

[Cases and measurements](cases/diluent.json), [tests](../tests/test_diluent.py), [acceptance through JSON](../evaluation/evaluate_pump_diluent_promotion.py), [measured blends](../evaluation/evaluate_diluent.py), [open libraries](../evaluation/compare_pump_diluent.py).

- **Shrinkage.** Directive 017 prints 0.3993 % and 12.38 m³ for 2300 m³ of 963 kg/m³ with 800 m³ of 700 kg/m³. James prints 0.199873 % and 22.985 m³ for 10,000 m³ of 845 kg/m³ with 1500 m³ of 645 kg/m³. Tolerances are half of the last printed digit, and one digit for James, who rounds along the way.
- **Diluent for a density.** James prints 1500, 1561.9 and 1507.5 m³. The tolerance is 0.15 m³ because the target is printed to 0.001 kg/m³.
- **Double-log.** Haverly prints 2.4 % of a 1.5 cSt stream to bring 34 cSt to 30 cSt, and 19 cSt with 12.3 %.
- **Shu.** Table 4 of the patent prints six blends of bitumen, 75,762 mPa·s and 998 kg/m³, with a solvent 1:1 at 35 °C. It is a calculated example, not a measurement. The patent does not say if 1:1 is by mass or by volume; its printed blend densities are those of equal masses. Each row is compared at the corners of the rounding of its inputs. Propane, butane, pentane and hexane agree with the bitumen as printed. Naphtha, 15.17 against 15.12, agrees only if the bitumen density was rounded from between 997.5 and 998. Heptane, 4.78 against 4.70, does not agree inside any rounding, and its printed blend density, 802, does not follow from 674 kg/m³, which gives 804.6.
- **Net crude.** Five balances are worked by hand, two of them each side of the limit of twice the error. No published solved case was found. The two shrinkage cases, inverted: the volume of the blend and the diluent must return the crude, with and without water, on both bases. The error is checked by hand, by finite differences and by random sampling.

Error against measurements in percent, over 70 points of twelve blends. The double-log rule accepts 31 of them:

| Crude and diluent | refutas, points | median absolute | range | shu, points | median absolute | range |
| --- | --- | --- | --- | --- | --- | --- |
| Heavy oil and bitumens, condensate at 3, 6 and 30 % | 14 | 9 | -20 to +19 | 33 | 12 | -37 to +44 |
| Bitumen, heptane at 15 and 30 % | 6 | 8 | -10 to +12 | 9 | 15 | -14 to +51 |
| Bitumen, pentane at 15 and 30 % | 2 | 23 | -14 to +32 | 10 | 24 | -55 to +61 |
| Bitumen, toluene at 5, 25 and 50 % | 9 | 8 | -9 to +17 | 18 | 47 | +4 to +185 |

The rules are cited from 1989 or before and the measurements are from 2013 and 2017, so these data did not fit them. The 0.3 cSt limit of the double-log rule was chosen on these same data. The Lloydminster and toluene data give +7 to +33 % with the double-log rule; without densities, Shu is not scored there. Pure solvents take NIST properties at 2.5 MPa, and the toluene crude was measured at 50.3 °C and used at 50 °C.

A deasphalted bitumen with 30 % of a light crude gave 754 cP at 25 °C, and the two rules are 46 and 50 % below it. The title of that table names the whole bitumen. The text of the thesis and the measured density of the blend say it is the deasphalted one.

The two theses print different viscosities for bitumen WC-B-B2, with equal densities from 50 °C and a constant ratio of about 2.38. Neither explains it. Each blend is compared with the crude of its own thesis. With the higher crude, the condensate blends would give -13 to +19 % with the double-log rule and -27 to +70 % with Shu.

## Limits

- The measured blends hold condensate and pure solvents from 0.16 to 0.62 cSt. No naphtha, and no crude from the Orinoco belt, was found with readable and consistent tables.
- James reports that API MPMS 12.3 did not predict well some heavy crudes of eastern Alberta with condensate.
- At 25 °C and 0.1 MPa, oils of 990 and 1012 kg/m³ with 3 and 6 % condensate shrank 0.01, 0.22, 0.17 and 0.47 %. The equation, used outside its data, gives 0.10, 0.19, 0.12 and 0.22 %.

## Left out

- **Wallace-Henry.** Removed. It was in line with the measurements, -16 to +9 % on the condensate blends, but no readable source prints a solved case.
- **Cragoe.** Reprints give the constant 0.0005 without its unit. On the condensate blends the error is -8 to +98 % with cP and -78 to -35 % with poise.
- **Arrhenius by volume.** -3 to +549 % on the same blends.
- **The fitted rules of Mohammadi and others.** Their data include condensate blends of the Calgary group.
- **Emulsions.** Out of scope and not searched.
- **Iranian heavy oils with naphtha and condensate (Dehaghani and Badizad, 2016).** The tables give the same solvent amounts as weight and as volume percent, and do not print the viscosity of the undiluted oil.

Open libraries: a search of the source of pyResToolbox 3.10.3, pvtlib 1.18.0 and petropt 1.0.1 found no function for diluent, viscosity blending or net crude. `chemicals` 1.5.2 has a general logarithmic average. On the condensate blends its error is +7 to +1374 % by mass and -3 to +549 % by volume, and on the Haverly case it gives 31.55 cSt where 30 is printed and the double-log rule gives 30.02.
