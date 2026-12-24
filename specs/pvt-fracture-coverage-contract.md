# Fractured geometry: independent PSS contract

In the public `reservoir` module, `FracturedSlabs` is stable and `FracturedRectangle` is experimental.

## Status and scope

This contract collects two independent fractured-geometry models:
[ideal fracture between two sealed slabs (#71)](pvt-fractured-linear-pss.md) and
[finite-conductivity fracture in a sealed rectangle (#86)](pvt-fractured-rectangle-pss.md).
It defines their assumptions, inputs, tests and exclusions within this library.
Both subcases are implemented and verified in the declared domain.
Coverage is limited to full penetration and pseudo-steady-state (PSS) closure:
it does not include partial penetration or transient diffusion.

| Model | Documented scope | Outside its contract |
| --- | --- | --- |
| #71 | Two equal sealed slabs and ideal uniform-pressure fracture; declared linear PSS profile. | Partial drainage of a rectangle, variable pressure inside the fracture and transient diffusion. |
| #86 | Complete sealed rectangle, finite conductivity, central well, two faces and two wings; matrix–fracture coupling in PSS. | Fracture ending before the boundary, partial height and early bilinear flow. |

## Families and penetration meanings

[Vertical geometry](pvt-vertical-pss.md) here designates a **vertical well**;
a vertical fracture does not turn a fractured well into that radial model.
[Horizontal geometry](pvt-horizontal-well.md) designates a **horizontal well**;
its restricted-entry corrections require their own contract.
Nor does the [vertical well in a rectangle](pvt-vertical-rectangle.md) certify a
rectangular fracture by sharing the outline shape.

«Partial penetration» needs at least two distinctions: fracture height less
than formation thickness, or plan-view length less than the corresponding block
dimension. They are different problems and both are excluded.
#86 declares full height and length reaching both sealed ends.
#71 certifies its two-slab geometry by A and L; reducing #86 to the ideal limit
identifies A=2Hh per face. A does not represent a partially drained rectangle.

## Assumptions, inputs and portable evidence of #71/#86

Both subcases assume homogeneous single-phase matrix, constant properties,
Darcy flow and closed boundaries. SI units, matrix mean pressure, total rate and
total storage are declared; no per-face or per-wing factors are added after they
have been counted. They contain no radial skin nor PVT/surface conversion.

| Complete subcase within its contract | Input and domain | Existing portable evidence |
| --- | --- | --- |
| Ideal fracture between two equal slabs (#71) | k, mu, area A of each face and length L of each slab, all positive; uniform fracture pressure and declared perpendicular PSS flow. | [Synthetic fixture](cases/pvt-fractured-linear-pss.json) and [tests](../tests/test_pvt_fractured_linear_pss.py): `test_independent_nested_profile_integration_and_two_faces`, `test_independent_fixture_through_public_geometry_forecast`. Independent profile integration and spatial mean. |
| Finite-conductivity fracture in complete symmetric rectangle (#86) | Block [-L,L]×[-H,H] of height h, fracture x=0, length 2H and central well. F=kf*w; 1/4<=L/H<=4, .01<=F/(kH)<=1e6. Own numerical verification window, not empirical range. | [Synthetic fixture](cases/pvt-fractured-rectangle-pss.json) and [tests](../tests/test_pvt_fractured_rectangle_pss.py): `test_high_precision_integral_oracles_through_public_constructor`, `test_independent_2d_matrix_1d_fracture_conservation_and_refinement`. High-precision quadrature and independent Poisson discretization coupled to 1D fracture. |
| Compatibility of the ideal limit | With A=2Hh, the #86 resistance tends to that of #71 as conductivity increases. | `test_infinite_conductivity_limit_two_faces_two_wings_and_bounds` in [#86 tests](../tests/test_pvt_fractured_rectangle_pss.py). Includes bounds and shows that summing a uniformly fed resistance is not the coupled solution. |
| Dynamic states under PSS shape closure | Derived constant J and explicit total S; constant bottomhole pressure, non-negative times; rate/cumulative at reservoir conditions. | `test_forecast_explicit_total_storage_half_life_and_public_composition` in [#86](../tests/test_pvt_fractured_rectangle_pss.py) and `test_exact_public_balance_composition_order_and_zero_head` in [#71](../tests/test_pvt_fractured_linear_pss.py). Composition with the [public tank](pvt-pss-material-balance.md). |
| Operational domain and errors | Units, types, windows, representable ranges, scaling, non-mutation and rejected inputs. | Methods `test_validation_*`, `test_scaling_*`, `test_extreme_products_*` of [#86](../tests/test_pvt_fractured_rectangle_pss.py); `test_validation_context_units_and_no_implicit_skin` and `test_public_balance_errors_and_numerical_range` of [#71](../tests/test_pvt_fractured_linear_pss.py). |

The closure criterion of **this contract** is that those inputs, outputs,
assumptions, rejections and checks remain reproducible from the installed
package. Linked implementation and evidence cover both full-penetration subcases.
The grid test demonstrates convergence with the error declared in #86, not table
precision nor field acceptance. Variable-rate composition with the tank is a PSS
shape approximation, not exact transient diffusion nor prediction of PSS onset.

## Proposed transient experiment outside the implemented contract

A concrete next experiment, separate from the preceding closure, could study
a finite-conductivity fracture of full height, medium limited to its plan length
and infinite normal to it, with constant total rate, uniform initial state,
no-flow tips and negligible fracture storage. It is the problem of appendix A of
[Luo et al. (2018), equation 1/A-21](https://doi.org/10.1016/j.petrol.2017.11.053),
whose public Laplace formulation corresponds to that domain. The infinite normal
boundary and initial state separate it from the sealed PSS rectangle.

Proposed oracle: compare numerical inversion of that equation with independent
time integration of 2D diffusion and Darcy conservation in a 1D fracture.
Use explicit k, mu, phi*c_t and H, C_fD=F/(kH)=1 and
t_D=k*t/(phi*mu*c_t*H²)=.01/.1/1/10; measure well pressure drawdown under imposed
**total** q, with p_D=2*pi*k*h*(p_initial-pwf)/(q*mu), and check q*t conservation.
Refine grid and time step and move the truncated normal boundary away before
accepting figures; verify time scale, two faces, two wings and initial condition
separately. It is not imposed bottomhole pressure nor cumulative aquifer influx.
Results and tolerances do not exist yet: it is a verifiable proposal, not coverage
evidence nor an implemented API.

## Reproduction

Linked specs contain public examples and units of each API.
Tests use only synthetic cases. The suite and examples must be runnable from the
installed package outside the checkout with Python -I.
This verification certifies the declared PSS subcases; it does not validate
excluded variants or the proposed transient experiment.
