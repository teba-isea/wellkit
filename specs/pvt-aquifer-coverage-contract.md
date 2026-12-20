# Radial response: independent coverage of cumulative Wd and pressure pD

## Bounded functional boundary

The library computes **cumulative Wd under fixed inner pressure** in two explicit
contracts: infinite exterior and sealed finite outer ring. Their complementary
responses to **fixed inner rate** are pressure pD, not Wd or volume.
This independent functional scope is implemented and checked within the domains
of the following specs. It is not a general case catalog nor parity with printed
figures.

| Delivery and spec | Inner condition | Exterior | Output | Current public domain |
| --- | --- | --- | --- | --- |
| [#99: imposed pressure](wd-infinite-pressure.md) | Fixed unit drawdown | Infinite, zero perturbation far away | `WdResponse.wd`, cumulative Wd | t_D=0 or [1e-8,1e6]; explicit grid controls |
| [#106: imposed rate](pvt-aquifer-rate-pressure.md) | Fixed unit total extraction | Infinite | float pD at inner radius | t_D=0 or [1e-4,1e3] |
| [#109: cross-check](pvt-aquifer-infinite-crosscheck.md) | Compares the two preceding steps without combining them into one problem | Infinite | consistency evidence by convolution, not a new API | review times .37/3.7/37; keeps #99/#106 domains |
| [#110: imposed pressure](pvt-aquifer-finite-sealed.md) | Fixed unit drawdown, `pressure_step` | Sealed, finite R | `cumulative_influx_D`, cumulative Wd | 1.5<=R<=3; t_D=0 or [.001,100] |
| [#110: imposed rate](pvt-aquifer-finite-sealed.md) | Fixed unit total extraction, `constant_rate` | Sealed | `pressure_drop_D`, pressure pD at inner radius | same finite domain |

Windows are verified numerical contracts, not empirical fluid ranges nor
convergence guarantees with any budget. Specs keep their rejections and
diagnostics. No core or validation is modified in this review; in particular,
R=5 and t_D=300 remain outside the #110 API.

## Normalization, boundary and conservation

Scientific source: A.F. van Everdingen and W. Hurst (1949), *The Application of
the Laplace Transformation to Flow Problems in Reservoirs*,
[DOI 10.2118/949305-G](https://doi.org/10.2118/949305-G),
[readable primary publication](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_19C/P620_19C_Reading_Portfolio_%28Refs%29/12_SPE_949305-G_%28van_Everdingen_Hurst%29.pdf),
sections II/IV/VI/VII. Section VII imposes zero outer flow; its solution is
written for a general R>1. That mathematical domain does not automatically widen
an implementation's numerical domain.

Inner radius a, r=radius/a, R=outer_radius/a and
`t_D=k*T/(phi*mu*c_t*a²)`, with coherent units and constant properties.
Linear radial diffusion `(r*u_r)_r/r=u_t` is solved. No extra factor 4 appears in
time nor are physical properties inferred from results.

| Mode | Drawdown normalization u | Physical result at reservoir conditions |
| --- | --- | --- |
| Fixed inner pressure | u=(p_initial-p)/Delta_p; u(1,t)=1 | W=2*pi*phi*c_t*h*a²*Delta_p*Wd |
| Fixed inner rate | u=2*pi*k*h*(p_initial-p)/(q*mu); u_r(1,t)=-1 | boundary drawdown=q*mu*pD/(2*pi*k*h) |

q is total positive toward the well. Circumference is already included in 2*pi;
it is not multiplied again by faces. It is not converted to surface volume.
Dimensionless mean ring pressure is interpreted in its mode scale:
Wd/C in imposed pressure and t_D/C in imposed rate, C=(R²-1)/2.

In the sealed ring, `Wd=integral_1^R r*u dr`, 0<=Wd<=C and Wd→C; imposed rate
keeps `integral_1^R r*u dr=t_D` and its late pressure has slope 1/C. In infinite
exterior there is no such finite capacity: C is not applied with a computational
truncation radius. Late linear growth of the ring is not applied to the infinite
problem either.

The exact relation of #109 is a convolution of infinite responses, not
Wd(t)=pD(t), Wd(t)=1/pD(t) or a pointwise equality of products. Its numerical
review records diagnostics of both kernels; it is not a rigorous error enclosure
of the solvers and does not by itself verify another outer boundary.

## Existing portable evidence

| Check | Library test |
| --- | --- |
| Infinite Wd, initial integral, spectral/Laplace oracles and rejections | [Tests #99](../tests/test_pvt_wd_infinite_pressure.py): `test_synthetic_spectral_oracles_including_initial_window`, `test_laplace_independent_crosscheck`, `test_initial_singular_rate_is_integrated_not_sampled_or_discarded` |
| Infinite pD, oracles and independent PDE | [Tests #106](../tests/test_pvt_aquifer_rate_pressure.py): `test_public_response_against_independent_laplace_oracles`, `test_finite_volume_balance_converges_toward_public_response` |
| Convolution, normalizations and distinct domains | [Tests #109](../tests/test_pvt_aquifer_infinite_crosscheck.py): `test_vi31_monotone_stieltjes_enclosures_and_physical_balance`, `test_distinct_normalizations_and_early_limits`, `test_separate_domain_endpoints_and_rejections` |
| Ring: oracles, capacity, slope/intercept, conservation and lack of convergence | [Tests #110](../tests/test_pvt_aquifer_finite_sealed.py): `test_independent_laplace_references_through_public_batch_api`, `test_capacity_late_slope_and_independently_integrated_intercept`, `test_direct_time_domain_mass_conservation`, `test_mesh_refinement_tolerance_and_budget_rejection` |

All fixtures of those tests are synthetic. Tabular discrepancies declared in
specs #99/#110 remain open; the comparison is not repeated nor used to move
scales, coefficients or tolerances. This review does not incorporate printed or
measured rows and does not declare their cause resolved.

## Bounded R=5 investigation: evidence and budget limit

R=5 was investigated without changing the code tree: temporary in-memory copy of
#110 with only R and time guards widened for the experiment.
Algorithm, normalization, atol=3e-5, rtol=1e-5, max_cells=1024 and max_modes=128
were kept. Results in this section **are not API-admitted responses**: the package
continues rejecting R=5 with `radius_window` and R<=3,t_D=300 with `time_window`.

Independent synthetic oracle: PDE transforms with sealed exterior, using Bessel
I/K and z=sqrt(s):

```
N=K1(R*z)*I0(z)+I1(R*z)*K0(z)
D=I1(R*z)*K1(z)-K1(R*z)*I1(z)
Laplace[pD]=N/(s*z*D)
Laplace[Wd]=D/(s*z*N)
```

They were inverted at t_D=.001/.01/.1/1/10/100/300, for both modes, with external
reference arithmetic: 50 requested digits, Talbot degrees 24 and 36. The solver
was not imported to generate those 14 values. Maximum change between degrees was
<3.1e-15; that is observed inversion agreement, not physical accuracy or
certified error proof. Already available reference tools are not added as package
or test dependencies.

| Experimental query with default budget | Result |
| --- | --- |
| Batch .001/.1/1/10/100/300, both modes | `spectral_not_converged`; no partial approximation delivered |
| Batch .01/.1/1/10/100/300, fixed pressure | `mesh_not_converged` |
| Batch .01/.1/1/10/100/300, fixed rate | converges, 1024 cells and 46 modes; insufficient to accredit both modes at that minimum |
| Batch .1/1/10/100/300, fixed pressure | converges, 1024 cells/16 modes; grid change 1.01290e-5 and discrete tail 6.18927e-7 |
| Batch .1/1/10/100/300, fixed rate | converges, 512 cells/14 modes; grid change 2.39070e-5 and discrete tail 9.07086e-7 |

Against the independent oracle, maximum absolute error of the last two batches
was 3.37595e-6 (Wd) and 7.97165e-6 (pD); maximum relative 8.34931e-6 and
2.53685e-5, respectively. These five points do not accredit a new continuous
interval nor turn an earlier failed batch into a convergent one.
No asymptotic correction, grid extrapolation or budget increase is adopted to
present an API expansion in this review.

### Early, late and conservation controls at R=5

The early oracle at .001 differs from the leading term 2*sqrt(t_D/pi) by
1.39309% (Wd) and 1.37676% (pD). The early limit is compatible with both problems,
but does not replace the solver when it exhausts its budget.

Derived capacity is C=12 and pD late slope is 1/12. The intercept is that of the
sealed solution, derived from zero spatial mean:

```
A=R²-1
I(R)=R^4*log(R)/A²-(3*R²-1)/(4*A)
I(5)=0.975518568179362...
pD(t_D) ~ t_D/12+I(5)
```

At the t_D=300 oracle, Wd distance to 12 is approximately 4.58e-10; the pD
increment between 100 and 300 has slope 1/12 to inversion precision. They are
controls of mathematical models, not table rows.

Another independent time integration used finite volumes and BDF with sparse
Jacobian, rtol=1e-9 and atol=1e-11. Inner flux was also integrated for imposed
pressure; it was compared with inventory sum(m_i*u_i). For imposed rate that
inventory was compared with t_D. For 200/400/800 cells and the seven preceding
times:

| Mode | Maximum error versus Laplace, grids 200/400/800 | Maximum absolute conservation residual |
| --- | --- | --- |
| Fixed pressure, cumulative Wd | 9.31114e-4 / 2.25158e-4 / 5.58811e-5 | <5.5e-10 |
| Fixed rate, pressure pD | 8.55915e-4 / 2.11642e-4 / 5.27761e-5 | <1.2e-8 |

Conservation of the second mode is measured in inventory, not pD. Response
errors decrease approximately four times per refinement; the 800-cell grid is
not presented as a many-digit oracle. No rate, geometric factor or boundary
condition is adjusted to obtain that reduction.

## Closure and real gap

The independent functional capability of **cumulative Wd** is covered in the two
declared public domains, with pD pressure complements correctly separated.
Closure is limited to unit steps, constant properties and the indicated boundaries.
It does not require reproducing tables to use the APIs.

R=5 up to 300 is not incorporated: reproducible oracles and convergent late cases
exist, but the current budget fails in the indicated early intervals and the
public domain does not admit them. That is a concrete numerical and acceptance gap
for a future expansion; it is not hidden by calling pD Wd. Variable histories,
other boundaries, a general case catalog, nonlinearity or field are not accredited
either.

Verify installed wheel --no-deps in a clean venv, with Python -I from outside the
checkout; it allows reproducing current-contract tests and rejections. PR records
SHA, digest and results. This spec does not change modules, fixtures, tests, TODO,
index or dependencies, and does not widen convergence guarantees of linked APIs.
