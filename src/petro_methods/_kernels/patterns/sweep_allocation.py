"""Equal-seed allocation from explicit line outcomes and signed net rates.

No tracing or physical calibration; see specs/pattern-sweep-allocation.md.
"""
from ..._errors import PetroMethodsError
from dataclasses import dataclass
from math import fsum, isfinite


class SweepAllocationError(PetroMethodsError):
    """Invalid input or unrepresentable result, with a stable code."""

    def __init__(self, code, message):
        self.code = code
        super().__init__(f"{code}: {message}")


def _fail(code, message):
    raise SweepAllocationError(code, message)


def _identity(value):
    if not isinstance(value, str) or not value.strip():
        _fail("invalid_identity", "expected a nonblank identity")


def _rate(value):
    try:
        if type(value) not in (int, float) or not isfinite(value):
            _fail("invalid_rate", "expected finite Python int or float, excluding bool")
        return float(value)
    except OverflowError:
        _fail("invalid_rate", "rate exceeds float range")


def _finite(value):
    if not isfinite(value):
        _fail("nonfinite_result", "allocation exceeds float range")
    return value


def _sum(values):
    try:
        return _finite(fsum(values))
    except OverflowError:
        _fail("nonfinite_result", "sum exceeds float range")


@dataclass(frozen=True)
class Injector:
    injector_id: str
    net_rate: float
    seed_count: int

    def __post_init__(self):
        _identity(self.injector_id)
        object.__setattr__(self, "net_rate", _rate(self.net_rate))
        if self.net_rate < 0:
            _fail("invalid_rate_sign", "injector net_rate must be nonnegative")
        if type(self.seed_count) is not int or self.seed_count <= 0:
            _fail("invalid_seed_count", "expected a positive integer")


@dataclass(frozen=True)
class Producer:
    producer_id: str
    net_rate: float | None

    def __post_init__(self):
        _identity(self.producer_id)
        if self.net_rate is not None:
            object.__setattr__(self, "net_rate", _rate(self.net_rate))
            if self.net_rate > 0:
                _fail("invalid_rate_sign", "producer net_rate must be nonpositive or None")


@dataclass(frozen=True)
class SeedTermination:
    injector_id: str
    seed_index: int
    status: str
    producer_id: str | None = None

    def __post_init__(self):
        _identity(self.injector_id)
        if type(self.seed_index) is not int or self.seed_index < 0:
            _fail("invalid_seed_index", "expected a nonnegative integer")
        if self.status not in ("arrived", "terminated", "incomplete"):
            _fail("invalid_termination", "choose arrived, terminated or incomplete")
        if self.status == "arrived":
            _identity(self.producer_id)
        elif self.producer_id is not None:
            _fail("invalid_termination", "only arrived may identify a producer")


@dataclass(frozen=True)
class PairAllocation:
    injector_id: str
    producer_id: str
    arrivals: int
    seed_fraction: float
    assigned_rate: float
    producer_factor: float | None


@dataclass(frozen=True)
class InjectorBalance:
    injector_id: str
    net_rate: float
    seed_count: int
    reported_seeds: int
    arrived_seeds: int
    terminated_seeds: int
    incomplete_seeds: int
    missing_seeds: int
    assigned_rate: float
    unassigned_rate: float


@dataclass(frozen=True)
class ProducerBalance:
    producer_id: str
    net_rate: float | None
    assigned_rate: float
    producer_factor: float | None


@dataclass(frozen=True)
class SweepAllocation:
    pairs: tuple[PairAllocation, ...]
    injectors: tuple[InjectorBalance, ...]
    producers: tuple[ProducerBalance, ...]
    rate_unit: str


def _records(values, record_type):
    try:
        values = tuple(values)
    except TypeError:
        _fail("invalid_record", "expected iterable of records")
    if any(type(value) is not record_type for value in values):
        _fail("invalid_record", f"expected {record_type.__name__}")
    return values


def _factor(rate, producer):
    if producer.net_rate is None or producer.net_rate == 0:
        return None
    return _finite(rate / -producer.net_rate)


def allocate_sweep(injectors, producers, terminations, *, rate_unit) -> SweepAllocation:
    """Allocate each injector equally over all declared seeds, including missing.

    Signed net rates share m3/day or bbl/day. Injector rates are nonnegative;
    producer rates are nonpositive or unknown (None). Factors are undefined for
    zero/unknown production. Rates assigned to those producers remain reported.
    """
    if rate_unit not in ("m3/day", "bbl/day"):
        _fail("invalid_unit", "use a common m3/day or bbl/day unit")
    injectors = _records(injectors, Injector)
    producers = _records(producers, Producer)
    terminations = _records(terminations, SeedTermination)
    by_injector = {row.injector_id: row for row in injectors}
    by_producer = {row.producer_id: row for row in producers}
    if len(by_injector) != len(injectors) or len(by_producer) != len(producers):
        _fail("duplicate_well", "each well identity must appear once per role")
    if by_injector.keys() & by_producer.keys():
        _fail("ambiguous_role", "injector and producer identities must be disjoint")
    seen, arrivals = set(), {}
    counts = {key: {"arrived": 0, "terminated": 0, "incomplete": 0} for key in by_injector}
    for row in terminations:
        if row.injector_id not in by_injector:
            _fail("unknown_injector", "termination refers to an undeclared injector")
        if row.seed_index >= by_injector[row.injector_id].seed_count:
            _fail("invalid_seed_index", "seed index exceeds declared population")
        key = row.injector_id, row.seed_index
        if key in seen:
            _fail("duplicate_seed", "one outcome per injector/seed is required")
        seen.add(key)
        counts[row.injector_id][row.status] += 1
        if row.status == "arrived":
            if row.producer_id not in by_producer:
                _fail("unknown_producer", "arrival refers to an undeclared producer")
            pair = row.injector_id, row.producer_id
            arrivals[pair] = arrivals.get(pair, 0) + 1
    pairs, balances = [], []
    for injector_id, injector in sorted(by_injector.items()):
        assigned = []
        for producer_id, producer in sorted(by_producer.items()):
            count = arrivals.get((injector_id, producer_id), 0)
            fraction = count / injector.seed_count
            rate = _finite(injector.net_rate * fraction)
            pairs.append(PairAllocation(injector_id, producer_id, count, fraction,
                                        rate, _factor(rate, producer)))
            assigned.append(rate)
        stats = counts[injector_id]
        reported = sum(stats.values())
        unassigned = _finite(injector.net_rate *
                             ((injector.seed_count - stats["arrived"]) / injector.seed_count))
        balances.append(InjectorBalance(injector_id, injector.net_rate, injector.seed_count,
                                        reported, stats["arrived"], stats["terminated"],
                                        stats["incomplete"], injector.seed_count - reported,
                                        _sum(assigned), unassigned))
    producer_rates = {key: [] for key in by_producer}
    for pair in pairs:
        producer_rates[pair.producer_id].append(pair.assigned_rate)
    produced = []
    for producer_id, producer in sorted(by_producer.items()):
        rate = _sum(producer_rates[producer_id])
        produced.append(ProducerBalance(producer_id, producer.net_rate, rate,
                                        _factor(rate, producer)))
    return SweepAllocation(tuple(pairs), tuple(balances), tuple(produced), rate_unit)
