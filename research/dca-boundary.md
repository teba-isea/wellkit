# DCA-007 · When does the outer boundary matter?

[Español](dca-boundary.es.md) · [Reference](../evaluation/dca_boundary.py) · [Finite volumes](../evaluation/check_dca_boundary.py) · [Diagnostic tests](../tests/test_dca_boundary.py)

This synthetic benchmark separates two questions. When does a sealed reservoir depart detectably from an infinite one? When does one exponential describe both rate and decline? The answer depends on resolution. A good [DCA-005](dca-selection.md) forecast alone cannot establish a physical regime.

## Reproduce

Use the fresh Python 3.11 wheel environment in [the Lab guide](dca.md) from the trusted checkout. Only this study needs SciPy and NumPy. Write to a fresh local directory.

```sh
py="$work/env/bin/python"
uv pip install --python "$py" scipy==1.15.3 numpy==2.2.6 pytest==9.2.0
"$py" -I -m pytest -q -W error --import-mode=importlib evaluation/check_dca_boundary.py tests/test_dca_boundary.py
"$py" -I evaluation/dca_boundary.py > "$work/boundary.json"
```

Keep the wheel digest, versions, source revision and checks with the report. The ordinary test suite exercises the diagnostic arithmetic. Run the explicit command above for the independent simulation. Protocol `wellkit-dca-boundary-v1` uses synthetic controls only.

## Physical problem and derivation

Consider a homogeneous horizontal annulus, slightly compressible single-phase fluid, Darcy flow, uniform initial pressure and constant properties. At time zero impose a fixed lower flowing pressure at a finite wellbore. Exclude skin, wellbore storage, injection, gravity and phase changes. Follow [Van Everdingen and Hurst, section VII](https://doi.org/10.2118/949305-G) and [Fetkovich](https://doi.org/10.2118/4629-PA). With consistent SI inputs, all outputs below are dimensionless.

- r = radius / r_w, R = r_e/r_w, t = kT/(φ μ c_t r_w²), x = t/(R−1)². T is elapsed time in seconds. Scaling by the squared annulus width lets us compare diffusion across radii.
- u = (p−p_wf)/(p_i−p_wf). Solve u_t = (r u_r)_r/r with u(r,0)=1, u(1,t)=0, u_r(R,t)=0. This is the complement of [Wellkit drawdown](../specs/pvt-aquifer-finite-sealed.md). The infinite reference retains u→1 at infinity.
- q = u_r(1,t), C = (R²−1)/2 and W = ∫₁ᴿ r(1−u)dr. Conservation gives W′=q and W→C. These are instantaneous dimensionless rate and cumulative withdrawal at reservoir conditions.

For each positive root a of Y₀(a)J₁(aR)−J₀(a)Y₁(aR)=0 set λ=a² and F(r)=π[J₀(a)Y₀(ar)−Y₀(a)J₀(ar)]/2. The [Wronskian](https://dlmf.nist.gov/10.5.E2) gives F′(1)=1. Integrate the eigenvalue equation to get ∫rF dr=1/λ over the annulus. The [Bessel product integral](https://dlmf.nist.gov/10.22.E5) gives ∫rF² dr=(R²F(R)²−1/λ)/2. Projecting initial u=1 gives A=2/[(aRF(R))²−1].

Thus q=Σ A exp(−λt) and W=C−Σ A exp(−λt)/λ. Scan a(R−1) in π/8 increments, refine sign changes with Brent's method and retain 48 modes. Compare 24 versus 48 modes on the nine sample times to relative 10⁻⁸. This convergence check applies to the fixed grid. It gives no uniform bound near the initial flux singularity.

## Two diagnostics

Use R in {10,30,100,300}, 0.01 ≤ x ≤ 10. The corresponding t stays inside [the public infinite radial domain](../specs/fetkovich-radial.md). Check sampled ordering and solve the two bracketed crossings separately. A null crossing means the threshold was not bracketed.

1. Detectable effect when E = 1−q/q∞ reaches ε. This is a comparison to a known counterfactual, not a field measurement.
2. Late approximation when L = max(1−q₁/q, (−d ln q/dt)/λ₁−1) falls to ε. Here q₁ is the slowest term. The instantaneous logarithmic decline is a rate-weighted average of the decay constants. Fast modes can still affect decline after their rate contribution becomes small.

Use 1% as a synthetic working resolution and 0.5%, 2% and 5% for sensitivity. At 1% the effect precedes the late criterion for all four radii. At 5% the order reverses. When both approximations agree within tolerance, report the overlap. The thresholds cannot date a unique physical transition.

## Numerical checks and limits

The independent solver integrates local conservation on 64, 128 and 256 logarithmic cells using Radau. Flux through each face uses the logarithmic pressure gradient. The inner half-cell doubles conductance and the sealed face has zero flux. Integrate inner flux as an extra state and compare with lost storage to 10⁻⁸ of C. Tighten relative/absolute time tolerances from 10⁻¹⁰/10⁻¹² to 10⁻¹²/10⁻¹⁴ and require relative changes below 10⁻⁵. At each radius the maximum relative errors in q and W must shrink with each refinement and fall below 5×10⁻⁴, ten times smaller than the tightest diagnostic resolution. These checks concern grid values, not uncertainty bounds on crossing times.

Separately compare sealed W with the installed public API at nine points within R=1.5–3 using its default absolute plus relative tolerance. No public domain is extended. [Ehlig-Economides, Table B.2, p. 88](https://pangea.stanford.edu/ERE/pdf/pereports/PhD/Ehlig-Economides79.pdf#page=96) offers a zero-skin rate and cumulative comparison. [Pywaterflood](https://github.com/frank1010111/pywaterflood/blob/e782366e7dbb9737dc42dce80c69f1ba774a0b1d/python/pywaterflood/aquifer.py#L124) (BSD-2-Clause) shares the finite radial spectrum. The [PyReservoir well-test approximation](https://github.com/yohanesnuwara/pyreservoir/blob/66b3aefe37413c19761598b8b7eefcd4debbb47e/welltest/wellflo.py#L48) (MIT) lacks a finite-storage late tail. These source reviews provide context. Neither codebase was imported or treated as an independent field label.
