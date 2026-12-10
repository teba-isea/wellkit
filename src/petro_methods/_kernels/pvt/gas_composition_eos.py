"""Original Peng–Robinson EOS with explicit data; see specs/pvt-gas-composition-eos.md."""
from ..._errors import PetroMethodsError

from dataclasses import dataclass
import math


class GasCompositionEOSError(PetroMethodsError):
    """Rejected input/state; code and field are stable diagnostic attributes."""

    def __init__(self, code, field):
        self.code, self.field = code, field
        super().__init__(f"{code}: {field}")


@dataclass(frozen=True)
class PRComponent:
    name: str
    species_class: str
    mole_fraction: float
    critical_temperature_k: float
    critical_pressure_kpa: float
    acentric_factor: float
    source: str


@dataclass(frozen=True)
class PRInteraction:
    component_1: str
    component_2: str
    kij: float
    source: str


@dataclass(frozen=True)
class PRGasVolume:
    components: tuple[PRComponent, ...]
    interactions: tuple[PRInteraction, ...]
    pressure_kpa: float
    temperature_k: float
    a_reduced: float
    b_reduced: float
    z_factor: float
    molar_volume_m3_mol: float
    root_policy: str = "unique_real_root"


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise GasCompositionEOSError("INVALID_NUMBER", field)
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise GasCompositionEOSError("INVALID_NUMBER", field) from None
    if not math.isfinite(value):
        raise GasCompositionEOSError("INVALID_NUMBER", field)
    return value


def _text(value, field):
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise GasCompositionEOSError("INVALID_TEXT", field)


def _unique_root(a, b):
    # Eq. 5: z^3 + c2*z^2 + c1*z + c0. Depressed-cubic
    # discriminant D>0 means exactly one real root. Near D=0 is rejected.
    c2 = b - 1.0
    c1 = a - 3.0*b*b - 2.0*b
    c0 = -a*b + b*b + b**3
    p = c1 - c2*c2/3.0
    q = 2.0*c2**3/27.0 - c2*c1/3.0 + c0
    u, v = q*q/4.0, p**3/27.0
    d = u + v
    if abs(d) <= 1e-12 * max(abs(u), abs(v), 1e-30):
        raise GasCompositionEOSError("AMBIGUOUS_ROOT", "state")
    if d < 0.0:
        raise GasCompositionEOSError("NON_UNIQUE_ROOT", "state")

    def f(z):
        return ((z+c2)*z+c1)*z+c0

    lo, hi = b, 1.0+max(abs(c2), abs(c1), abs(c0))
    if not f(lo) < 0.0 < f(hi):
        raise GasCompositionEOSError("NUMERICAL_FAILURE", "root_bracket")
    for _ in range(100):
        mid = (lo+hi)/2.0
        if mid == lo or mid == hi:
            break
        if f(mid) > 0.0:
            hi = mid
        else:
            lo = mid
    z = (lo+hi)/2.0
    slope = (3.0*z+2.0*c2)*z+c1
    scale = abs(z**3)+abs(c2*z*z)+abs(c1*z)+abs(c0)
    if (z-b <= 1e-10*max(1.0, z) or slope <= 1e-8
            or abs(f(z)) > 1e-13*max(scale, 1e-30)):
        raise GasCompositionEOSError("NUMERICAL_FAILURE", "root")
    return z


def gas_volume_peng_robinson1976(components, *, interactions,
                                pressure_kpa, temperature_k,
                                gas_phase_assumed) -> PRGasVolume:
    """Compute a unique real PR root for caller-assumed homogeneous gas.

    SI: absolute kPa, K; volume m³/mol. Fractions must sum exactly to 1
    under math.fsum; no normalization. Every unordered pair requires an
    explicit interaction, including zero. Data sources are retained, not
    authenticated. No phase stability, flash, transport or sour calibration.
    """
    if gas_phase_assumed is not True:
        raise GasCompositionEOSError("GAS_ASSUMPTION_REQUIRED", "gas_phase_assumed")
    pressure = _number(pressure_kpa, "pressure_kpa")
    temperature = _number(temperature_k, "temperature_k")
    if pressure <= 0.0 or temperature <= 0.0:
        raise GasCompositionEOSError("OUTSIDE_DOMAIN", "state")
    try:
        rows, pairs = tuple(components), tuple(interactions)
    except TypeError:
        raise GasCompositionEOSError("INVALID_COLLECTION", "components/interactions") from None
    if not 1 <= len(rows) <= 32:
        raise GasCompositionEOSError("OUTSIDE_DOMAIN", "component_count")
    checked, names = [], set()
    for row in rows:
        if not isinstance(row, PRComponent):
            raise GasCompositionEOSError("INVALID_COMPONENT", "components")
        _text(row.name, "name")
        _text(row.source, "source")
        if row.name in names:
            raise GasCompositionEOSError("DUPLICATE_COMPONENT", "name")
        names.add(row.name)
        if row.species_class not in ("hydrocarbon", "CO2", "H2S", "N2"):
            raise GasCompositionEOSError("UNSUPPORTED_SPECIES", "species_class")
        if row.name in ("CO2", "H2S", "N2") and row.name != row.species_class:
            raise GasCompositionEOSError("SPECIES_MISMATCH", "species_class")
        y, tc, pc, w = (_number(getattr(row, f), f) for f in (
            "mole_fraction", "critical_temperature_k", "critical_pressure_kpa", "acentric_factor"))
        if not (0.0 <= y <= 1.0 and tc > 0.0 and pc > 0.0 and -0.5 <= w <= 0.5):
            raise GasCompositionEOSError("OUTSIDE_DOMAIN", row.name)
        checked.append(PRComponent(row.name, row.species_class, y, tc, pc, w, row.source))
    checked.sort(key=lambda r: r.name)
    if math.fsum(r.mole_fraction for r in checked) != 1.0:
        raise GasCompositionEOSError("SUM_NOT_ONE", "mole_fraction")
    by_pair = {}
    for pair in pairs:
        if not isinstance(pair, PRInteraction):
            raise GasCompositionEOSError("INVALID_INTERACTION", "interactions")
        _text(pair.component_1, "component_1")
        _text(pair.component_2, "component_2")
        _text(pair.source, "interaction_source")
        if (pair.component_1 not in names or pair.component_2 not in names
                or pair.component_1 == pair.component_2):
            raise GasCompositionEOSError("INVALID_PAIR", "interactions")
        key = tuple(sorted((pair.component_1, pair.component_2)))
        if key in by_pair:
            raise GasCompositionEOSError("DUPLICATE_PAIR", "interactions")
        k = _number(pair.kij, "kij")
        if not -1.0 <= k <= 1.0:
            raise GasCompositionEOSError("OUTSIDE_DOMAIN", "kij")
        by_pair[key] = PRInteraction(*key, k, pair.source)
    if len(by_pair) != len(rows)*(len(rows)-1)//2:
        raise GasCompositionEOSError("MISSING_PAIR", "interactions")
    # Dimensionless component parameters cancel R before mixing.
    try:
        aa, bb = [], []
        for row in checked:
            tr = temperature / row.critical_temperature_k
            pr = pressure / row.critical_pressure_kpa
            kappa = 0.37464+1.54226*row.acentric_factor-0.26992*row.acentric_factor**2
            alpha_root = 1.0+kappa*(1.0-math.sqrt(tr))
            if not (0.2 <= tr <= 5.0 and alpha_root > 0.0):
                raise GasCompositionEOSError("OUTSIDE_DOMAIN", "component_reduced_temperature")
            aa.append(0.45724*pr*(alpha_root/tr)**2)
            bb.append(0.07780*pr/tr)
        a = math.fsum(ri.mole_fraction*rj.mole_fraction*math.sqrt(aa[i])*math.sqrt(aa[j])*
                      (1.0 if i == j else 1.0-by_pair[tuple(sorted((ri.name, rj.name)))].kij)
                      for i, ri in enumerate(checked) for j, rj in enumerate(checked))
        b = math.fsum(r.mole_fraction*bi for r, bi in zip(checked, bb))
        if not (1e-5 <= a <= 5.0 and 1e-5 <= b <= 0.5):
            raise GasCompositionEOSError("OUTSIDE_DOMAIN", "reduced_parameters")
        z = _unique_root(a, b)
        # R = 8.31446261815324 J/(mol K), exact 2019 SI k_B*N_A.
        volume = z * 0.00831446261815324 * temperature / pressure
        if not math.isfinite(volume) or volume <= 0.0:
            raise GasCompositionEOSError("NUMERICAL_FAILURE", "molar_volume")
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        if isinstance(exc, GasCompositionEOSError):
            raise
        raise GasCompositionEOSError("NUMERICAL_FAILURE", "state") from None
    return PRGasVolume(tuple(checked), tuple(by_pair[k] for k in sorted(by_pair)),
                       pressure, temperature, a, b, z, volume)
