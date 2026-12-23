# Conservative allocation with explicit flow weights

## Status and scope

Autonomous core to allocate net rates through declared arrivals and flow weights
supplied per seed or tube. It does not replace or modify the equal-weight API of
sweep_allocation. It keeps its sign convention: non-negative injector,
non-positive or unknown producer, in common units and basis.

«Producer–injector allocation factors from the sweep» advances to the verified
weighted contract. Calculation with supplied weights is resolved; the item
remains **partial** as to obtaining general physical weights from the sweep under
interference. Measurements are not invented nor is uniform angular spacing
interpreted as proof of uniform flow. The only analytic weight generator in this
module is limited to an **isolated** isotropic radial source.

The previously tested isotropic/SPD homogeneous lines scope is preserved; its
implementation and status are not modified. No field models, multiphase flow,
losses, per-tube flow anisotropy, geodesy, times or fronts are added. Synthetic
code and data only, without new dependencies.

## Weight and conservation contract

For each injector i with rate Q_i>=0, the caller declares a fraction of its
**total rate** for each known seed/tube, `w_is` in [0,1]. It is not a relative
score to normalize. Zero weights and absent weights are allowed.
The sum of all declared weights of that injector must be <=1, including seeds
without an outcome or that did not arrive at a producer.

Exact rational fractions are used, supplied as integer numerator/denominator. No
float weights are accepted nor binary decimals silently converted to fractions.
This allows rejecting an arbitrarily small excess without balance tolerance or
clipping. If a source has uncertain measurements, it must resolve and document
its budget before calling this API.

For confirmed arrivals at producer j:

```
W_ij = sum_{s arrived at j} w_is
Q_assigned_ij = Q_i * W_ij
factor_productor_ij = Q_assigned_ij / (-Q_productor_j)
Q_unassigned_i = Q_i * (1 - sum_j W_ij)
```

It is not divided by total reported or arrived weights. Zero or None production
leaves factor None; assigned rate remains visible. Factors greater than 1 are
kept, without clipping or readjusting to observed production. Zero injector rate
produces zero assigned rates even with declared weights/arrivals.

The unassigned part distinguishes exact fractions:

- terminated: weight of seeds terminated without arrival.
- incomplete: weight of seeds whose final outcome is unknown.
- missing_outcome: declared weight without termination row.
- unrepresented: one minus all declared weights, not attributed to a seed.

With assigned, these five parts sum exactly to 1 as Fraction. The unrepresented
fraction may be positive even if all seeds have weight: the contract allows
representing only part of the rate. That remainder is not distributed in
proportion to other weights. A seed without weight receives neither 1/N nor zero:
any reported outcome for it fails, including arrival with presumed zero weight.
Known zero is declared with an explicit zero weight.

## Inputs

```python
from wellkit.sweep import ExplicitWeights, Injector, Producer, SeedTermination, SeedWeight, allocate

result = allocate(
    [Injector("I", 100, 3)], [Producer("A", -50), Producer("B", -25)],
    [SeedTermination("I", 0, "arrived", "A"),
     SeedTermination("I", 1, "arrived", "B")],
    weighting=ExplicitWeights(
        weights=(SeedWeight("I", 0, 2, 5), SeedWeight("I", 1, 1, 5), SeedWeight("I", 2, 1, 5))),
    rate_unit="m3/day", rate_basis="reservoir",
)
a, b = result.pairs
assert (a.assigned_rate, b.assigned_rate) == (40, 20)
assert result.injectors[0].balance.unassigned_rate == 40
```

Injector, Producer and SeedTermination are the existing public records, unchanged.
seed_count declares the total planned population, not the number of successful
outcomes. Weight/outcome indices must be in `[0,seed_count)`. Well identities
unique per role and disjoint between roles. Arrival targets known and declared.
One row per outcome and one row per weight for each `(injector_id,seed_index)`.
Duplicates are not summed nor revisions overwritten.

`SeedWeight(injector_id,seed_index,numerator,denominator)` is immutable. Non-empty,
non-whitespace-only identity; non-negative integer index without bool. Numerator
and denominator are Python int without bool, `0<=numerator<=denominator`,
denominator>0. They reduce to canonical exact form; `.fraction` returns Fraction.
An index may represent a tube instead of a line, but must keep the link with its
outcome and not duplicate the same physical flow under another identity.

`allocate(injectors, producers, outcomes, *, weighting=ExplicitWeights(weights=...), rate_unit, rate_basis)`
copies iterables and validates all rows, even at zero rate. rate_unit admits
m3/day or bbl/day; rate_basis requires reservoir. All rates must be in the same
unit and reservoir conditions; PVT factors are not converted or inferred. Rates
and signs keep the validations of sweep_allocation records: finite int/float
without bool; valid negative producer, invalid positive producer; None allowed
only in production. Temporal/revision provenance of weights, rates and arrivals
must be coherent and is guaranteed by the caller.

## Outputs

`WeightedAllocation(pairs,injectors,producers,rate_unit,rate_basis)` and all its
records/tuples are immutable, ordered by identity:

- WeightedPair(injector_id,producer_id,arrivals,flow_fraction,assigned_rate,
  producer_factor,exact_fraction): Cartesian product, even pairs without arrival.
  arrivals is a diagnostic count and does not determine flow. flow_fraction is
  float for numeric consumption; exact_fraction keeps the Fraction sum before
  conversion. A zero-weight arrival counts once and assigns zero.
- WeightedInjectorBalance(balance,weighted_seeds,unweighted_seeds,declared_fraction,
  assigned_fraction,terminated_fraction,incomplete_fraction,missing_outcome_fraction,
  unrepresented_fraction, exact): the six fractions are floats and `exact`
  (ExactInjectorShares) holds them as "numerator/denominator" strings. balance is the public
  InjectorBalance record with counts, assigned rate and remainder. missing_seeds
  counts absent outcomes, whether their weights are known or not; unweighted_seeds
  counts indices without weight. They are distinct absences and are not summed as
  the same deficit.
- producers: public ProducerBalance, with total assigned and factor per producer.

Total assigned per producer sums the same pair rates as the injector balances.
Fractions conserve mass exactly; rates are float, with math.fsum and numeric
tolerance when checking balances. Equality with observed production is not forced.
Without weights/outcomes, all injection is unrepresented and unassigned.
With empty roles, empty tuples or zero balances are returned as appropriate.

Assigning to **all** seeds of each injector the exact rational weight 1/N_i
produces the same result as using `EqualSeeds()`. The sum per pair is n_ij/N_i
before converting `flow_fraction` to float. Output keeps rational fractions and
weight coverage. The test compares common numeric fields without tolerance for
N=3,7,10,13, two injectors and two producers, with incomplete/absent outcomes.
N floats of 1/N are not summed and then normalized.

## Isolated radial partition: grounded weight source

`isolated_radial_partition(injector,boundaries_in_turns,*,rate_unit,rate_basis)`
accepts an Injector with **positive** rate and N+1 integer/Fraction angular
limits, strictly increasing, starting at 0 and ending at 1 turn. Floats, bool,
gaps, overlaps and unclosed circles are rejected. Arc/tube k is identified by
seed_index=k; the caller declares that link, a seed position is not read.

For an isolated isotropic source, imposed rate q>0, uniform thickness h and
physical radius r>0, radial conservation gives superficial flux
`u=q/(2*pi*r*h)`. A cylindrical arc element has area `h*r*dtheta`, therefore:

```
dQ = u*h*r*dtheta = q*dtheta/(2*pi)
w_arc = (theta_b-theta_a)/(2*pi) = turn_b-turn_a
```

h or r are not needed for the final weight because they cancel. It is not a pore
velocity or multiphase front. `IsolatedRadialPartition(weights,arc_rates,
boundaries_in_turns,rate_unit,rate_basis)` contains exact weights and float arc
rates in the declared unit, without conversion. Fractions sum exactly to 1.
Example: q=80 and limits 0,1/8,1/2,1 produce weights 1/8,3/8,1/2 and rates
10,30,40. A zero source does not define this physical normalization and is rejected
in the generator, although it is a valid record for general allocation.

**Do not apply this generator under interference from other wells**, to physical
arcs of an anisotropic tensor, or because equiangular tracer seeds are observed.
Those situations need flow weights supplied and grounded by another model.
The function cannot verify isolation from an Injector record: the assumption is
explicit in its contract and the caller must check it.
No default value is offered to replace missing weights.

## Composition and evidence

Fixture `specs/cases/pattern-weighted-allocation.json`: explicit synthetic weights,
not measurements or tracing-derived results. I=100, five seeds with weights
.4/.2/.1/.1/.2. Two arrivals assign 40 to P1 and 20 to P2; .1 is incomplete, .1
terminates and .2 has no outcome. J=40, three seeds: weight .25 arrives at P1,
weight .5 incomplete, third weight absent (unrepresented fraction=.25).
Assigns 10 and leaves 30. Producers P1=-50/P2=-25: totals 50/20, factors 1/.8.
Total 140=70 assigned+70 unassigned.

Composition uses explicit data from public APIs:

- Isotropic tracer generates one arrival and one boundary exit. Multi-well timer
  receives explicit h/phi/rates and produces SeedTermination. Supplied synthetic
  weights 4/5 and 1/5 give assigned 80 and unassigned 20 for Q=100.
- SPD tracer generates physical outcomes with preserved classification. They are
  explicitly adapted to SeedTermination and weights 2/5 and 3/5 supplied: assigned
  40, unassigned 60. The radial generator is not applied nor SPD time computed.

They are composition and accounting tests, not demonstrations that those weights
are the physical flow of those configurations. No field flow is measured nor the
isolated generator extended to interference. Tracer discretization and capture
criterion may change destination and therefore allocation.

Tests cover two-producer oracles, exact weight conservation, rate balance,
zeros/signs, absent production, factors >1, duplicates, excess smaller than float
resolution, incomplete weight sources, exact uniform equivalence, common rate
conversion, order invariance and range errors. Weights are compared exactly;
float balances/transformations use 1e-12 where appropriate.

## Rejections

WeightedAllocationError(ValueError) exposes `.code`: invalid_record, invalid_unit,
invalid_rate_basis, invalid_identity, invalid_seed_index, invalid_weight,
duplicate_well, ambiguous_role, unknown_injector, duplicate_weight,
overallocated_weights, duplicate_seed, missing_weight, unknown_producer,
invalid_isolated_source, invalid_partition, nonfinite_result. Reused public
constructors keep SweepAllocationError and its codes. Omitted required arguments
raise TypeError. There is no partial result on error.

Fraction sum and conservative validation are exact in Fraction. Rates and factors
use double precision; very small ratios may convert or underflow to zero and exact
fractions remain available. Overflows in factors/totals are rejected. A source
that duplicates the same physical tube with other indices is undetectable: stable
identity, non-overlapping weights and a single revision are required. Physical
validity of external weights or real fields is not tested.

Distribution is validated by installing the wheel without dependencies in a new
venv and running copied suite/fixtures outside the checkout with Python `-I`.
After installing the package, use `python -m unittest discover -s tests`.

## Stability and evidence

`sweep.allocate` and `sweep.isolated_radial_partition` are stable. Both are
methods defined by Wellkit. The angular share of an isolated radial source is
derived from radial symmetry in the section above; no page stating it was found
to cite. Hand case: arcs of 1/4, 1/2 and 1/4 turn of a 90 m3/day source carry
22.5, 45 and 22.5 m3/day, which add to 90. An exact share too long for Python to
write is rejected with `unrepresentable_result`.
