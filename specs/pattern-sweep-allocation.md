# Allocation by declared seed arrivals

## Status and scope

Exact item «Producer–injector allocation factors from the sweep»:
**partial**. This core computes accounting factors from supplied terminations
and explicit net rates. It does not execute or validate the physical sweep model.
Lines of the isotropic core can be explicitly adapted, without that completing the
general behavior of the item.

There are no real data, external code, new dependencies, anisotropy, fronts,
calendars, losses, formation-volume factors, time selection or implicit
multipliers. Rates are received already resolved in the same unit. Rates are not
inferred from the number of lines nor physical percentages calibrated.
No other item is completed.

## Rules

For each injector i, the caller declares N_i equally weighted seeds. A seed can
have only one outcome. n_ij counts confirmed arrivals at producer j:

```
f_ij = n_ij / N_i
q_assigned_ij = q_injector_i * f_ij
factor_productor_ij = q_assigned_ij / (-q_producer_j)
```

Mandatory sign convention: q_injector >= 0; q_producer <= 0. Negative producer
rates are valid and their magnitude is the positive denominator. A positive
producer rate is rejected, without correcting its sign. Zero or None at a
producer leaves the factor **undefined (None)**; the amount assigned by arrivals
is still reported. Zero/unknown is not turned into a fictitious denominator. An
injector without a known rate is rejected; a zero-rate injector is valid and
assigns zero, even with declared arrivals.

The denominator is always N_i, not only reported or successful seeds. Terminated
without arrival, incomplete and absent seeds remain in the unassigned part:

```
q_unassigned_i = q_injector_i * (N_i - sum_j n_ij) / N_i
sum_j q_assigned_ij + q_unassigned_i ~= q_injector_i
```

The code evaluates fractions first, then multiplies by rate to reduce overflow
risk. The sum of assigned rates uses math.fsum. Each producer's assigned balance
is the sum of contributions from all injectors; its total factor divides that sum
by its known non-zero production. The sum across producers matches, within float
precision, the sum of assigned parts by injectors. It is not required to match all
observed production: this operation does not close or readjust a reservoir model.

A producer factor is not a probability or fraction of seeds: it may exceed 1.
It is not clipped or normalized. Producer total factors need not sum to 1. Seed
fractions are between 0 and 1 and sum at most 1 per injector. Declaring arrivals
toward a zero-rate or None producer allows auditing input, but does not prove
physical compatibility.

## Inputs

```python
from wellkit.sweep import EqualSeeds, Injector, Producer, SeedTermination, allocate

result = allocate(
    [Injector("I", 100, 10)],
    [Producer("P1", -60), Producer("P2", -25)],
    [SeedTermination("I", 0, "arrived", "P1"),
     SeedTermination("I", 1, "arrived", "P1"),
     SeedTermination("I", 2, "arrived", "P1"),
     SeedTermination("I", 3, "arrived", "P2"),
     SeedTermination("I", 4, "arrived", "P2"),
     SeedTermination("I", 5, "terminated"),
     SeedTermination("I", 6, "incomplete"),
     SeedTermination("I", 7, "incomplete")],
    weighting=EqualSeeds(), rate_unit="m3/day", rate_basis="reservoir",
)
p1, p2 = result.pairs
assert (p1.flow_fraction, p1.assigned_rate, p1.producer_factor) == (.3, 30, .5)
assert (p2.flow_fraction, p2.assigned_rate, p2.producer_factor) == (.2, 20, .8)
assert result.injectors[0].balance.unassigned_rate == 50
assert result.injectors[0].balance.missing_seeds == 2
```

All input/output records are immutable dataclasses:

- `Injector(injector_id, net_rate, seed_count)`: finite non-negative rate and
  positive integer number of planned seeds. N_i is declared even if tracing was
  cancelled before generating all lines.
- `Producer(producer_id, net_rate)`: finite non-positive rate or None.
- `SeedTermination(injector_id, seed_index, status, producer_id=None)`:
  seed_index integer in `[0,N_i)`. status is `arrived`, `terminated` or
  `incomplete`. Only arrived admits and requires a producer identity. terminated
  states a known end without arrival; incomplete does not state the final outcome
  of that seed. A seed without a row is absent, not an arrival or a known
  physical loss.

Identities: non-empty, non-whitespace-only strings, kept literally. The caller
must qualify them if their origin has ambiguous names. Each well is declared once
and injector/producer identities are disjoint. Each `(injector_id,seed_index)`
pair appears at most once, even if outcome or target repeat or an incomplete row
is reclassified. Revisions are not merged: one coherent snapshot must be supplied.

Numbers are finite Python int or float, without bool, converted to float.
Seed quantities/indices are Python int without bool. There are no weighted seeds,
time intervals or series. `allocate(..., weighting=EqualSeeds(), rate_unit=..., rate_basis=...)`
takes copies of the three iterables. Each arrival must refer to a declared
injector and producer. No input is modified nor state kept.

`rate_unit` is required and accepts exactly `m3/day` or `bbl/day`. All rates use
the same unit and volumetric basis declared by the caller. There is no automatic
conversion when changing a label. A common positive factor applied to all rates
preserves factors and fractions, scaling assigned rates.
the two declared rate units are not mixed within a call.

## Outputs

`WeightedAllocation(pairs, injectors, producers, rate_unit, rate_basis)` contains tuples:

- `WeightedPair(injector_id, producer_id, arrivals, flow_fraction, assigned_rate,
  producer_factor, exact_fraction)`: all pairs of the Cartesian product, even
  without arrival, ordered by injector and producer. Zero arrivals gives zero
  rate/fraction; zero factor if production is known non-zero, and None if zero or
  unknown.
- Each `WeightedInjectorBalance` contains `balance` of type
  `InjectorBalance(injector_id, net_rate, seed_count, reported_seeds, arrived_seeds,
  terminated_seeds, incomplete_seeds, missing_seeds, assigned_rate,
  unassigned_rate)` and exact fractions by state, as in
  [weighted allocation](pattern-weighted-allocation.md). Balances are ordered by
  identity. arrived+terminated+incomplete is reported; reported+missing is
  seed_count. assigned_rate sums the pair rows.
- `ProducerBalance(producer_id, net_rate, assigned_rate, producer_factor)`:
  ordered by identity. Keeps the declared rate to identify zero or unknown cases,
  without hiding it in factors.

Without arrivals, all pairs are zero and all injection is unassigned.
Without producers, pairs are empty and no valid arrivals can exist. Without
injectors, declared producers have zero assignment. Without any well or result,
all three tuples are empty. Input order does not change outputs.

Composition with `trace_streamlines` does not change its API. The caller can
explicitly convert `producer_reached` to arrived, copying source_id, seed_index
and target_id. A cancelled line is represented as incomplete; ungenerated seeds
have no row and count as missing. Other causes are explicitly classified
according to the caller's policy. The test uses one terminated edge case and one
cancelled case; no adapter is offered that imposes silent classifications for all
applications.

## Rejections

Allocation uses `WeightedAllocationError` and input constructors use
`SweepAllocationError`. Both expose `.code`.

| code | Condition |
| --- | --- |
| invalid_identity | Invalid identity |
| invalid_rate | Non-numeric, bool, non-finite rate or outside float range |
| invalid_rate_sign | Negative injector or positive producer |
| invalid_seed_count | Seed population outside the positive integers |
| invalid_seed_index | Non-integer or negative index or outside population |
| invalid_termination | Unadmitted status or target in status without arrival |
| invalid_unit | Unit other than m3/day or bbl/day |
| invalid_rate_basis | Basis other than reservoir |
| invalid_record | Non-iterable input or wrong record type |
| duplicate_well | Repeated identity within a role |
| ambiguous_role | Same identity as injector and producer |
| unknown_injector | Result for undeclared injector |
| unknown_producer | Arrival at undeclared producer |
| duplicate_seed | More than one row for a seed of an injector |
| nonfinite_result | Non-representable sum or factor |

An arrival without target identity produces invalid_identity. Omitting `rate_unit`
or `rate_basis` raises `TypeError`. Errors are rejected even in zero-rate rows,
without silently omitting duplicates or unknown targets.

Synthetic fixture: `specs/cases/pattern-sweep-allocation.json`. Injector I with
100 and 10 seeds: three arrive at P1, two at P2, one terminates, two are
incomplete and two are missing. Assigns 30/20 and leaves 50. Injector J with 40
and four seeds: one arrives at P1, two at P2, one terminates; assigns 10/20 and
leaves 10. Producers P1/P2 with rates -60/-25: assigned totals 40/40, factors
2/3 and 1.6. Total injection 140, assigned 80 and unassigned 60. They are analytic
counting oracles, not observed physical percentages.

Tests invoke the public API, compare fixture and closure, permute inputs, check
non-double-counting, partial results, zero/None rate, signs, factors greater than
1, common unit scaling, empty roles, overflows and composition with streamlines.
Counts and zeros exact; factors and balance with non-binary fractions compared
with relative/absolute tolerance 1e-12 per test. Distribution validation installs
the wheel in a new venv, copies suite and fixtures outside the checkout and runs
Python `-I`.

Fraction resolution is 1/N_i: few seeds do not justify high physical precision.
Equal weighting assumes the planned set represents equal portions of rate; seeds
with different weights require another contract. Arrivals may be sensitive to
step, capture disk and tracing termination. Those errors are not corrected here.
An origin that physically duplicates a line with different identities cannot be
detected from these records. The caller guarantees stable identities, a single
snapshot and coherent net rates.

Double-precision arithmetic: sums and products round; accounting closure is
interpreted with tolerance, not universal binary equality. Extreme ratios may
underflow to zero; indices/counts remain exact. Overflows in factors or totals
are rejected. There is no geological validation or external parity. Run the suite
with `python -m unittest discover -s tests` after installing the package.

## Stability and evidence

`sweep.allocate` is stable. It is a method defined by Wellkit: the share of an
injector's flow that reaches a producer is the sum of the shares of its seeds
that arrived there, and `weighting` states what each share is. There is no
default: `EqualSeeds()` is a declared assumption. The open paper
[doi:10.1007/s13202-020-01072-3](https://doi.org/10.1007/s13202-020-01072-3)
describes streamline-based allocation factors; it does not print this sum rule.

The third argument accepts traced `Streamline` records, `SeedTermination` rows or
both. A line `producer_reached` counts as arrived; `cancelled`, `max_steps`,
`stagnation` and `no_progress` as incomplete; `boundary`, `outside_bounds` and
`source_encounter` as terminated.

Hand case: an injector of 90 m3/day with three seeds, one to each of two
producers and one terminated, gives 30, 30 and 30 unassigned. For every injector
assigned plus unassigned rate equals its rate, within float rounding, also with
shared, zero-rate and unreached wells.
