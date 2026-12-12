# DCA-008 · Can a pressure change look like a reservoir boundary?

[Español](dca-superposition.es.md) · [Step response](../evaluation/dca_superposition.py) · [Independent simulation](../evaluation/check_dca_superposition.py) · [Tests](../tests/test_dca_superposition.py)

The [DCA-007 benchmark](dca-boundary.md) holds flowing pressure fixed. Here a seven-day restriction produces an apparent deficit in both a closed reservoir and a distant-boundary control. Known daily pressures remove the false signal in the clean synthetic experiment. Small volume errors can bring it back.

## Reproduce

Start from the [Lab wheel setup](dca.md) with a fresh Python 3.11 environment. Run from a trusted checkout. Only the experiment needs NumPy and SciPy.

```sh
py="$work/env/bin/python"
uv pip install --python "$py" numpy==2.2.6 scipy==1.15.3 pytest==9.2.0
"$py" -I -W error -m pytest -q --import-mode=importlib tests/test_dca_superposition.py
"$py" -I -W error evaluation/dca_superposition.py > "$work/superposition.json"
```

The final command runs all 30 simulations. The ordinary suite checks arithmetic and observability. Keep the wheel digest, source revision and report locally. Protocol `wellkit-dca-superposition-v1` records three source fingerprints, versions, schedules, mesh errors and the 512-cell daily histories.

## Inputs and outputs

Use the same linear single-phase radial problem as DCA-007, with no skin or wellbore storage. Here u=(pᵢ−p)/Δp_ref is normalized drawdown and d is its prescribed sandface value. Δp_ref is a fixed positive pressure scale. Production is positive, return flow negative. Withdrawals are dimensionless reservoir volumes, not stock-tank barrels. Hold the scaling fixed at 100 dimensionless time units per day so that the DCA-007 effect at R=100 falls within January. January–March 2024 supply 31, 29 and 31 daily intervals.

Schedule offsets start at zero. Output days start at one. The initial drawdown is 1. The constant case keeps it. The pulse halves it on days 13–19 inclusive. The shifted pulse does so on days 23–29. Both January means equal 27.5/31. The restored case prescribes zero drawdown on days 13–19, which forces fluid back into the depleted region. The shut case prescribes zero sandface flux instead, then reopens. All cases return to d=1 after the intervention. Real surface closures can exhibit [afterflow](https://ihsenergy.ca/support/documentation_ca/WellTest/content/html_files/analysis_types/conventional_test_analyses/afterflow_analysis.htm).

## Superposition and its inverse

For zero-based day n, let Kₙ=W((n+1)Δt)−W(nΔt) be the unit-step withdrawal. For the sealed annulus R=100, difference the DCA-007 spectral cumulative. For the infinite reference use the installed [pressure-step cumulative](../specs/wd-infinite-pressure.md) for the singular first interval and the installed [radial interval means](../specs/fetkovich-radial.md) times Δt thereafter. A step can start at any day boundary.

With d₋₁=0, Δdⱼ=dⱼ−dⱼ₋₁, linearity and time invariance give

```text
Vₙ = Σⱼ₌₀…ₙ Δdⱼ Kₙ₋ⱼ
K̂ₙ = (Vₙ − Σⱼ₌₁…ₙ Δdⱼ K̂ₙ₋ⱼ) / d₀
```

This is discrete pressure superposition following [Van Everdingen and Hurst, sections IV and VII](https://doi.org/10.2118/949305-G). The inverse uses simulated daily V and known steps. It requires d₀≠0 and stops at the first missing pressure, missing volume or flux-controlled interval. Reopening alone cannot recover the missing pressure history. A measured zero drawdown remains valid. The monthly approximation replaces each day's drawdown with the full month's mean before recomputing V. It is retrospective and uses information unavailable within that month.

This controlled inversion differs from [Blasingame et al.'s variable-rate and variable-pressure analysis](https://doi.org/10.2118/21513-MS). It estimates neither reservoir parameters nor an unknown pressure history. See [Onur et al.](https://blasingame.engr.tamu.edu/0_TAB_Public/TAB_Publications/SPE_102575_PA_%28Cinar%29_Comparative_Study_of_Deconvolution.pdf) on the challenges of deconvolution. Three MIT projects reviewed statically illustrate the distinction. [Welltest-pta](https://github.com/geoharkat/welltest-pta/blob/5aac57d9cab42c047900285d98751066a181eb1a/src/welltest_pta/analysis/deconvolution.py#L329-L396) regularizes a pressure response to rate steps. [SRT fracture control](https://github.com/adrianambrus/srt-fracture-control/blob/7c0fa2947a0eb4115972e91c4b3aa9a5edf176cc/srt_fracture_control/reservoir_simulator.py#L310-L327) evolves a radial pressure profile under rate control. [DFIT diagnostics](https://github.com/tarunjoshi03/dfit-pressure-diagnostics/blob/7d57ff7face235225c494362fedef4175809bc71/dfit/gfunction.py#L173-L196) provides a falloff time transform. No source was imported as a numerical oracle.

## Verification and decision

The independent finite-volume calculation carries the full drawdown profile between intervals. It uses Radau and 128, 256 and 512 logarithmic cells. Both outer boundaries are sealed. R=3000 approximates infinite behavior only over this window. Require storage imbalance below 10⁻⁷ of peak absolute withdrawal to date, decreasing maximum error from coarse to fine, and final forward and inverse errors below 0.001 of the positive infinite daily unit volume. That scale avoids dividing by signed or near-zero net withdrawal. No pressure-only comparison is assigned during a shut-in.

Compare the first day with deficit 1−Vₙ/K∞,ₙ ≥ 1% to the same calculation with K̂ₙ. This is a synthetic daily-volume diagnostic. At R=100 the clean pulse moves the apparent crossing from day 28 to day 13. Inversion recovers day 28 and removes the distant-control signal. With alternating +0.5% and −0.5% errors on daily volumes starting positive, both trigger on day 20. This deterministic stress case gives no field false-positive probability. A null day must be interpreted alongside usable days. Keep this unregularized inverse experimental.
