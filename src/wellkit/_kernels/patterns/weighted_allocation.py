"""Conservative allocation from rational flow shares per seed/tube.

Shares are explicit or the declared equal-seed convention; none are inferred
from tracing. The isolated-source helper has a separate analytic contract;
see specs/pattern-weighted-allocation.md and specs/pattern-sweep-allocation.md.
"""
from ..._errors import WellkitError
from ..._fractions import _fraction_text
from ..._validation import shown
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import fsum, isfinite

from .sweep_allocation import Injector, Producer, SeedTermination, InjectorBalance, ProducerBalance


class WeightedAllocationError(WellkitError):
    """Invalid shares, identities or unrepresentable allocation, with a code."""

    def __init__(self, code, message, field=None):
        super().__init__(f"{code}: {message}", code=code, field=field)


def _fail(code, message, field=None):
    raise WeightedAllocationError(code, message, field)


def _records(values, kind, name):
    try:
        values = tuple(values)
    except TypeError:
        _fail("invalid_record", f"{name} = {shown(values)}. Expected an iterable of {kind.__name__}", name)
    if any(type(value) is not kind for value in values):
        _fail("invalid_record", f"{name} holds another kind of item. Expected {kind.__name__} records", name)
    return values


def _text(value):
    try:
        return _fraction_text(value)
    except ValueError:
        _fail("unrepresentable_result", "an exact share needs more digits than Python can write; "
              "use smaller denominators", "weights")


def _units(rate_unit, rate_basis):
    if rate_unit not in ("m3/day", "bbl/day"):
        _fail("invalid_unit", f"rate_unit = {shown(rate_unit)}. Expected m3/day or bbl/day", "rate_unit")
    if rate_basis != "reservoir":
        _fail("invalid_rate_basis", f"rate_basis = {shown(rate_basis)}. Expected 'reservoir'", "rate_basis")


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "allocated rate or producer factor exceeds float range", "net_rate")
    return value


def _sum(values):
    try:
        return _finite(fsum(values))
    except OverflowError:
        _fail("nonfinite_result", "sum of allocated rates exceeds float range", "net_rate")


def _factor(rate, producer):
    return None if producer.net_rate is None or producer.net_rate == 0 else _finite(rate/-producer.net_rate)


@dataclass(frozen=True)
class SeedWeight:
    injector_id: str
    seed_index: int
    numerator: int
    denominator: int

    def __post_init__(self):
        if not isinstance(self.injector_id, str) or not self.injector_id.strip():
            _fail("invalid_identity",
                  f"injector_id = {shown(self.injector_id)}. Expected a nonblank string", "injector_id")
        if type(self.seed_index) is not int or self.seed_index < 0:
            _fail("invalid_seed_index",
                  f"seed_index = {shown(self.seed_index)}. Expected an integer of at least 0", "seed_index")
        if (type(self.numerator) is not int or type(self.denominator) is not int or
                not 0 <= self.numerator <= self.denominator or self.denominator <= 0):
            _fail("invalid_weight",
                  f"share = {shown(self.numerator)}/{shown(self.denominator)}. Expected integers "
                  f"with 0 <= numerator <= denominator and denominator > 0", "numerator")
        fraction = Fraction(self.numerator, self.denominator)
        object.__setattr__(self, "numerator", fraction.numerator)
        object.__setattr__(self, "denominator", fraction.denominator)

    @property
    def fraction(self):
        return Fraction(self.numerator, self.denominator)


@dataclass(frozen=True)
class WeightedPair:
    injector_id: str
    producer_id: str
    arrivals: int
    flow_fraction: float
    assigned_rate: float
    producer_factor: float | None
    exact_fraction: str


@dataclass(frozen=True)
class ExactInjectorShares:
    """The injector fractions as exact "numerator/denominator" strings."""

    declared_fraction: str
    assigned_fraction: str
    terminated_fraction: str
    incomplete_fraction: str
    missing_outcome_fraction: str
    unrepresented_fraction: str


@dataclass(frozen=True)
class WeightedInjectorBalance:
    balance: InjectorBalance
    weighted_seeds: int
    unweighted_seeds: int
    declared_fraction: float
    assigned_fraction: float
    terminated_fraction: float
    incomplete_fraction: float
    missing_outcome_fraction: float
    unrepresented_fraction: float
    exact: ExactInjectorShares


@dataclass(frozen=True)
class WeightedAllocation:
    pairs: tuple[WeightedPair, ...]
    injectors: tuple[WeightedInjectorBalance, ...]
    producers: tuple[ProducerBalance, ...]
    rate_unit: str
    rate_basis: str


def allocate_weighted(injectors: Iterable[Injector], producers: Iterable[Producer],
                      weights: Iterable[SeedWeight], terminations: Iterable[SeedTermination], *,
                      rate_unit: str, rate_basis: str) -> WeightedAllocation:
    """Allocate q_i * sum(arriving explicit shares), without renormalization.

    Every reported outcome needs a declared weight. Undeclared flow, missing
    outcomes, incomplete lines and nonarrivals remain unassigned. Injector and
    producer records keep their signed net-rate contract.
    """
    _units(rate_unit, rate_basis)
    injectors = _records(injectors, Injector, "injectors")
    producers = _records(producers, Producer, "producers")
    weights = _records(weights, SeedWeight, "weights")
    terminations = _records(terminations, SeedTermination, "outcomes")
    by_i = {row.injector_id: row for row in injectors}
    by_p = {row.producer_id: row for row in producers}
    if len(by_i) != len(injectors) or len(by_p) != len(producers):
        _fail("duplicate_well", "injector_id or producer_id repeats. Expected each once", "injectors")
    if by_i.keys() & by_p.keys():
        _fail("ambiguous_role",
              f"well_id = {shown(min(by_i.keys() & by_p.keys()))} is both injector and producer. "
              f"Expected one role",
              "producers")

    def check_seed(row):
        if row.injector_id not in by_i:
            _fail("unknown_injector", f"injector_id = {shown(row.injector_id)}. Expected a declared injector",
                  "injector_id")
        if row.seed_index >= by_i[row.injector_id].seed_count:
            _fail("invalid_seed_index",
                  f"seed_index = {shown(row.seed_index)} of {shown(row.injector_id)}. Expected a "
                  f"value below seed_count {shown(by_i[row.injector_id].seed_count)}", "seed_index")
        return row.injector_id, row.seed_index

    declared = {key: Fraction(0) for key in by_i}
    weight_count = {key: 0 for key in by_i}
    by_seed = {}
    for row in weights:
        key = check_seed(row)
        if key in by_seed:
            _fail("duplicate_weight",
                  f"seed_index = {row.seed_index} of {shown(row.injector_id)} has two weights. "
                  f"Expected one",
                  "weights")
        by_seed[key] = row.fraction
        declared[row.injector_id] += row.fraction
        weight_count[row.injector_id] += 1
    for injector_id, share in declared.items():
        if share > 1:
            _fail("overallocated_weights",
                  f"shares of {shown(injector_id)} add to more than 1. Expected at most 1 (no "
                  f"tolerance or normalization)", "weights")

    seen, pairs = set(), {}
    counts = {key: {status: 0 for status in ("arrived", "terminated", "incomplete")} for key in by_i}
    shares = {key: {status: Fraction(0) for status in counts[key]} for key in by_i}
    for row in terminations:
        key = check_seed(row)
        if key in seen:
            _fail("duplicate_seed",
                  f"seed_index = {row.seed_index} of {shown(row.injector_id)} has two outcomes. "
                  f"Expected one",
                  "outcomes")
        seen.add(key)
        if key not in by_seed:
            _fail("missing_weight",
                  f"seed_index = {row.seed_index} of {shown(row.injector_id)} has no weight. "
                  f"Expected one for each outcome", "weights")
        counts[row.injector_id][row.status] += 1
        shares[row.injector_id][row.status] += by_seed[key]
        if row.status == "arrived":
            if row.producer_id not in by_p:
                _fail("unknown_producer",
                      f"producer_id = {shown(row.producer_id)}. Expected a declared producer",
                      "producer_id")
            pair = row.injector_id, row.producer_id
            count, fraction = pairs.get(pair, (0, Fraction(0)))
            pairs[pair] = count+1, fraction+by_seed[key]

    rows, balances, producer_rates = [], [], {key: [] for key in by_p}
    for injector_id, injector in sorted(by_i.items()):
        rates = []
        for producer_id, producer in sorted(by_p.items()):
            count, fraction = pairs.get((injector_id, producer_id), (0, Fraction(0)))
            rate = _finite(injector.net_rate*float(fraction))
            rows.append(WeightedPair(injector_id, producer_id, count, float(fraction), rate,
                                     _factor(rate, producer), _text(fraction)))
            rates.append(rate)
            producer_rates[producer_id].append(rate)
        stats, portions = counts[injector_id], shares[injector_id]
        reported = sum(stats.values())
        balance = InjectorBalance(injector_id, injector.net_rate, injector.seed_count, reported,
                                  stats["arrived"], stats["terminated"], stats["incomplete"],
                                  injector.seed_count-reported, _sum(rates),
                                  _finite(injector.net_rate*float(1-portions["arrived"])))
        declared_share = declared[injector_id]
        fractions = (declared_share, portions["arrived"], portions["terminated"],
                     portions["incomplete"], declared_share-sum(portions.values()),
                     1-declared_share)
        balances.append(WeightedInjectorBalance(
            balance, weight_count[injector_id], injector.seed_count-weight_count[injector_id],
            *map(float, fractions), exact=ExactInjectorShares(*map(_text, fractions))))
    totals = []
    for producer_id, producer in sorted(by_p.items()):
        rate = _sum(producer_rates[producer_id])
        totals.append(ProducerBalance(producer_id, producer.net_rate, rate, _factor(rate, producer)))
    return WeightedAllocation(tuple(rows), tuple(balances), tuple(totals), rate_unit, rate_basis)


MAX_EQUAL_SEEDS = 1000000


def allocate_equal_seeds(injectors: Iterable[Injector], producers: Iterable[Producer],
                         terminations: Iterable[SeedTermination], *, rate_unit: str,
                         rate_basis: str) -> WeightedAllocation:
    """Allocate with share 1/seed_count on every declared seed of each injector.

    Equal seed shares are a convention, not physical tube shares under interference.
    """
    injectors = _records(injectors, Injector, "injectors")
    if sum(row.seed_count for row in injectors) > MAX_EQUAL_SEEDS:
        _fail("invalid_limit",
              f"seed_count adds to more than {MAX_EQUAL_SEEDS}. Expected at most {MAX_EQUAL_SEEDS}"
              f" declared seeds",
              "seed_count")
    weights = tuple(SeedWeight(row.injector_id, index, 1, row.seed_count)
                    for row in injectors for index in range(row.seed_count))
    return allocate_weighted(injectors, producers, weights, terminations,
                             rate_unit=rate_unit, rate_basis=rate_basis)


@dataclass(frozen=True)
class IsolatedRadialPartition:
    weights: tuple[SeedWeight, ...]
    arc_rates: tuple[float, ...]
    boundaries_in_turns: tuple[float, ...]
    exact_boundaries_in_turns: tuple[str, ...]
    rate_unit: str
    rate_basis: str


def isolated_radial_partition(injector: Injector, boundaries_in_turns: Iterable[int | Fraction], *,
                              rate_unit: str, rate_basis: str) -> IsolatedRadialPartition:
    """Exact rational arc shares of one isolated isotropic radial source.

    Boundaries partition the complete circle from 0 to 1 turn. For this model
    alone, dQ=q*dtheta/(2*pi); interference or affine metric circles are outside
    this helper's contract. No weights are derived from tracer seed locations.
    """
    _units(rate_unit, rate_basis)
    if type(injector) is not Injector or injector.net_rate <= 0:
        _fail("invalid_isolated_source",
              f"injector = {shown(injector)}. Expected an Injector with net_rate above 0 "
              f"{rate_unit}", "injector")
    try:
        boundaries = tuple(boundaries_in_turns)
    except TypeError:
        _fail("invalid_partition",
              f"boundaries_in_turns = {shown(boundaries_in_turns)}. Expected an iterable of int "
              f"or Fraction", "boundaries_in_turns")
    if (len(boundaries) != injector.seed_count+1 or
            any(type(value) not in (int, Fraction) for value in boundaries)):
        _fail("invalid_partition",
              f"boundaries_in_turns holds another type or count, got {shown(boundaries)}. Expected int or Fraction values, "
              f"one more than seed_count {shown(injector.seed_count)}", "boundaries_in_turns")
    boundaries = tuple(Fraction(value) for value in boundaries)
    if (boundaries[0] != 0 or boundaries[-1] != 1 or
            any(a >= b for a, b in zip(boundaries, boundaries[1:]))):
        _fail("invalid_partition",
              "boundaries_in_turns does not rise from 0 to 1. Expected values rising strictly from "
              "0 to 1 turn",
              "boundaries_in_turns")
    weights = tuple(SeedWeight(injector.injector_id, index, (b-a).numerator, (b-a).denominator)
                    for index, (a, b) in enumerate(zip(boundaries, boundaries[1:])))
    return IsolatedRadialPartition(
        weights, tuple(injector.net_rate*float(w.fraction) for w in weights),
        tuple(map(float, boundaries)), tuple(map(_text, boundaries)), rate_unit, rate_basis)
