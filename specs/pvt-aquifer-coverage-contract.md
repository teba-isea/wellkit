# Radial response: independent coverage of cumulative Wd and pressure pD

## Public contract (stable)

`aquifer_response(times_d, *, inner_boundary, exterior)` is the stable entry, also
as a `wellkit.call` operation (contract 1) and as JSON.

| Argument or field | Meaning and unit |
| --- | --- |
| `times_d` | dimensionless times t_D = k t / (phi mu c_t r^2), r the inner radius |
| `inner_boundary` | `"pressure_step"` (cumulative influx W_D) or `"constant_rate"` (inner pressure drop p_D) |
| `exterior` | `InfiniteAquifer(relative_tolerance=1e-4, max_cells=2048)` or `SealedAquifer(radius_ratio, absolute_tolerance=3e-5, relative_tolerance=1e-5, max_cells=1024, max_modes=128)` |
| `quantity` | `cumulative_influx_d` or `pressure_drop_d` |
| `samples` | `AquiferSample(time_d, response_d)`, in the order given |
| `mesh_change_d` | largest change between the last two meshes; `None` for the infinite constant-rate route |

Physical influx is 2 pi phi c_t h r^2 (pressure drop) W_D, and the physical
pressure drop is q mu p_D / (2 pi k h).

| Exterior and boundary | Accepted t_D | Largest measured error at default controls |
| --- | --- | --- |
| infinite, `pressure_step` | 0, or 1e-8 to 1e6 | 3.3e-5 relative (5.4e-6 with `relative_tolerance=2e-5`) |
| infinite, `constant_rate` | 0, or 1e-4 to 1e3 | 2.8e-12 relative |
| sealed R 1.5 to 3, `pressure_step` | 0, or 0.001 to 100 | 1.5e-5 absolute |
| sealed R 1.5 to 3, `constant_rate` | 0, or 0.001 to 100 | 1.1e-5 absolute |

Measured by `evaluation/evaluate_radial_aquifer_precision.py` against a Talbot
inversion with SciPy's Bessel functions, including both ends of each range and
R = 1.7 and 2.7. The errors are numerical and say nothing about a field aquifer.

Two numerical methods change with the input, and neither jumps beyond the errors
above:

- **Infinite pressure step:** the accepted number of mesh cells changes with t_D.
  The largest step found at such a change is 2.5e-5 relative.
- **Sealed annulus:** one mesh serves the whole call and is chosen from all its
  times, so a time can give a slightly different number alone and inside a batch,
  by up to 1.5e-5.

Rejections raise `wellkit.WellkitError` with the field, value, unit and limit:
`unsupported_inner_boundary`, `unsupported_exterior`, `controls_not_used`,
`invalid_iterable`, `invalid_number`, `invalid_domain`, `invalid_tolerance`,
`invalid_budget`, `numerical_failure`, `mesh_not_converged`,
`eigensystem_not_converged` and `spectral_not_converged`.

## Published evidence

Source: [van Everdingen and Hurst 1949](https://blasingame.engr.tamu.edu/z_zCourse_Archive/P620_12C/P620_12C_Final_Exam/P620_12C_Prob_01_ref_AIME_Trans_TP_2732_%28VEH%29_%28pdf%29.pdf), T.P. 2732, [DOI](https://doi.org/10.2118/949305-G), Tables I-III,
printed pages 314-316, read from the scan. Only the rows the tests need are
copied, in [the case file](cases/radial-aquifer-published.json).

### Table I, infinite reservoir

Rows from t_D = 0.01 to 20 (27 of W_D and 27 of p_D) and later rows of W_D to
t_D = 1e6 and of p_D to 1e3 are compared with a 0.5 % relative tolerance. That is
wider than print rounding: the paper integrated numerically with Simpson's rule
(p. 316) and the print is less exact than its three or four digits suggest.

Seven printed values are **not used**, each because an independent numerical
Laplace inversion (fixed Talbot contour, spot-checked with mpmath)
gives a different number from the print, and Wellkit agrees with the
inversion:

| Quantity | t_D | Printed | Inversion | Print minus inversion |
| --- | --- | --- | --- | --- |
| W_D | 0.01 | 0.112 | 0.117750 | -0.0057 |
| W_D | 0.05 | 0.278 | 0.276392 | +0.0016 |
| W_D | 0.15 | 0.520 | 0.507604 | +0.0124 |
| W_D | 0.2 | 0.606 | 0.598010 | +0.0080 |
| W_D | 0.25 | 0.689 | 0.680153 | +0.0088 |
| p_D | 0.01 | 0.112 | 0.108103 | +0.0039 |
| p_D | 0.25 | 0.469 | 0.465929 | +0.0031 |

All seven differences exceed the half unit of the last printed digit. At
t_D = 0.01 the print gives 0.112 for both W_D and p_D, which is the linear-flow
value 2 sqrt(t_D/pi) = 0.1128 of the paper's Eq. VI-30, the leading term that the
two responses share and not either of them. The middle digit of the printed p_D
at t_D = 0.25 is blurred in the scan; it is read as 0.469, and neither 0.459 nor
0.489 would match the inversion either.

### Table II, sealed, pressure step

Nine rows are tested with an absolute tolerance of 0.0015: R = 1.5 at t_D = 0.05,
0.1, 0.2; R = 2 at 0.1, 0.5, 1; R = 3 at 0.5, 1, 3. The largest difference is
0.0013, at R = 3 and t_D = 0.5. **The difference is in the printed table:** the
inversion gives 1.024328 against the printed 1.023, and Wellkit is within 6e-6 of
it. Why the table is off is unknown. The print is also inconsistent there: it
gives 1.024 for R = 2.5 and 1.023 for R = 3, although a larger sealed reservoir
cannot take in less.

All 156 rows printed for R = 1.5, 2, 2.5 and 3 were also compared once with the
inversion. Six differ by more than 0.0015 and are not used: R = 2 at t_D = 0.05
(0.278, inversion 0.2764); R = 2.5 at 0.1 (0.408, 0.4043), 0.3 (0.758, 0.7564),
0.75 (1.229, 1.2975, a misprint: the row lies between 1.248 and 1.348), 0.8
(1.348, 1.3464) and 0.85 (1.395, 1.3935). In all six the difference is in the
printed table: Wellkit is within 1.3e-5 of the inversion, and an independent
Stehfest inversion agrees. Why the table is off is unknown.

### Table III, sealed, constant rate

Nine rows are tested with an absolute tolerance of 0.0006: R = 1.5 at t_D = 0.1,
0.3, 0.6; R = 2 at 0.3, 1, 3; R = 3 at 0.6, 1, 3. The largest difference is
0.0005, the print rounding.

## Status and scope

The library computes **cumulative Wd under fixed inner pressure** in two explicit
contracts: infinite exterior and sealed finite outer ring. Their complementary
responses to **fixed inner rate** are pressure pD, not Wd or volume.
This independent functional scope is implemented and checked within the domains
of the following specs. It is not a general case catalog, and the printed tables
are matched only as stated under [Published evidence](#published-evidence).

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

All fixtures of those tests are synthetic. The printed rows are tested
separately, as listed under [Published evidence](#published-evidence). They are
not used to move scales, coefficients or numerical tolerances.

## Bounded R=5 investigation: evidence and budget limit

R=5 was investigated without changing the code tree: temporary in-memory copy of
#110 with only R and time guards widened for the experiment.
Algorithm, normalization, absolute_tolerance=3e-5, relative_tolerance=1e-5, max_cells=1024 and max_modes=128
were kept. Results in this section **are not API-admitted responses**: the package
continues rejecting R=5 with `invalid_domain` and R<=3,t_D=300 with `invalid_domain`.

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
