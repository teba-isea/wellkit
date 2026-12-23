"""Original Peng–Robinson EOS with explicit data; see specs/pvt-gas-composition-eos.md."""
from ..._errors import _ValueRejection, _number_text

from dataclasses import dataclass
from itertools import combinations
import math


class GasCompositionEOSError(_ValueRejection):
    """Rejected input/state; code and field are stable diagnostic attributes."""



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
        raise GasCompositionEOSError("invalid_number", field, value, 'a finite real number')
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise GasCompositionEOSError("invalid_number", field, value, 'a finite real number') from None
    if not math.isfinite(value):
        raise GasCompositionEOSError("invalid_number", field, value, 'a finite real number')
    return value


def _text(value, field):
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise GasCompositionEOSError(
            "invalid_text", field, value,
            'nonempty text without surrounding whitespace',
        )


_SQRT2 = math.sqrt(2.0)


def _bisect(f, lo, hi):
    """Root of f in [lo, hi], with f(lo) and f(hi) of opposite sign."""
    rising = f(hi) > 0.0
    for _ in range(100):
        mid = (lo+hi)/2.0
        if mid == lo or mid == hi:
            break
        if (f(mid) > 0.0) == rising:
            hi = mid
        else:
            lo = mid
    return (lo+hi)/2.0


def _residual_gibbs(z, a, b):
    """g_res/(RT) of the whole mixture at one root: its ln(fugacity coefficient)."""
    return (z-1.0-math.log(z-b)
            - a/(2.0*_SQRT2*b)*math.log((z+(1.0+_SQRT2)*b)/(z+(1.0-_SQRT2)*b)))


def _gas_root(a, b):
    """Return (Z, root policy): the gas root, only if no other root is more stable."""
    # Eq. 5: z^3 + c2*z^2 + c1*z + c0. A depressed-cubic discriminant D>0 means one
    # real root and D<0 means three. Near D=0 two roots coincide and is rejected.
    c2 = b - 1.0
    c1 = a - 3.0*b*b - 2.0*b
    c0 = -a*b + b*b + b**3
    p = c1 - c2*c2/3.0
    q = 2.0*c2**3/27.0 - c2*c1/3.0 + c0
    qq, ppp = (q/2.0)**2, (p/3.0)**3
    discriminant = qq + ppp
    if abs(discriminant) <= 1e-12 * max(abs(qq), abs(ppp), 1e-30):
        raise GasCompositionEOSError(
            "ambiguous_root", "discriminant", discriminant,
            'two roots of the cubic that do not coincide within numerical precision',
        )

    def f(z):
        return ((z+c2)*z+c1)*z+c0

    hi = 1.0 + max(abs(c2), abs(c1), abs(c0))
    lo, policy, liquid = b, "unique_real_root", None
    if discriminant < 0.0:
        # f(b) = -2 b^2 < 0, so one or three of the roots exceed b.
        half = math.sqrt(c2*c2 - 3.0*c1)
        maximum, minimum = (-c2-half)/3.0, (-c2+half)/3.0
        lo = max(b, minimum)
        if maximum > b and f(maximum) > 0.0:
            policy = "stable_gas_root"
            liquid = _bisect(f, b, maximum)
        else:
            policy = "single_root_above_b"
    if not f(lo) < 0.0 < f(hi):
        raise GasCompositionEOSError(
            "numerical_failure", "root_bracket", (f(lo), f(hi)),
            'opposite signs with a negative lower residual',
        )
    z = _bisect(f, lo, hi)
    slope = (3.0*z+2.0*c2)*z+c1
    scale = abs(z**3)+abs(c2*z*z)+abs(c1*z)+abs(c0)
    if (z-b <= 1e-10*max(1.0, z) or slope <= 1e-8
            or abs(f(z)) > 1e-13*max(scale, 1e-30)):
        raise GasCompositionEOSError(
            "numerical_failure", "root", z,
            'a well-conditioned root with a sufficiently small residual',
        )
    if liquid is not None:
        if liquid <= b:
            raise GasCompositionEOSError(
                "numerical_failure", "root", liquid,
                'a smallest root resolved above the covolume B',
            )
        gas_minus_liquid = _residual_gibbs(z, a, b) - _residual_gibbs(liquid, a, b)
        if not gas_minus_liquid < -1e-9:
            raise GasCompositionEOSError(
                "gas_root_not_stable", "root", z,
                'a gas (largest) root with a lower Gibbs energy than the liquid-like '
                f'(smallest) root Z = {_number_text(liquid)} of the same composition; '
                'the gas root is not the stable one. This compares two roots of one '
                'composition and is not a phase split (flash)',
            )
    return z, policy


def gas_volume_peng_robinson1976(components, *, interactions,
                                pressure_kpa, temperature_k,
                                gas_phase_assumed) -> PRGasVolume:
    """Compute the PR gas root for caller-assumed homogeneous gas.

    SI: absolute kPa, K; volume m³/mol. Fractions must sum exactly to 1
    under math.fsum; no normalization. Every unordered pair requires an
    explicit interaction, including zero. Data sources are retained, not
    authenticated. With three roots above B the largest is used only when its
    Gibbs energy is below that of the smallest at the same composition. That is
    not a phase-stability test or a flash. No transport or sour calibration.
    """
    if gas_phase_assumed is not True:
        raise GasCompositionEOSError(
            "gas_assumption_required", "gas_phase_assumed", gas_phase_assumed,
            'True',
        )
    pressure = _number(pressure_kpa, "pressure_kpa")
    temperature = _number(temperature_k, "temperature_k")
    for field, value in (("pressure_kpa", pressure), ("temperature_k", temperature)):
        if value <= 0.0:
            raise GasCompositionEOSError("invalid_domain", field, value, 'greater than 0')
    try:
        rows, pairs = tuple(components), tuple(interactions)
    except TypeError:
        raise GasCompositionEOSError(
            "invalid_collection", "components/interactions", (components, interactions),
            'iterable collections',
        ) from None
    if not 1 <= len(rows) <= 32:
        raise GasCompositionEOSError(
            "invalid_domain", "component_count", len(rows),
            'from 1 to 32, inclusive',
        )
    checked, names = [], set()
    for row in rows:
        if not isinstance(row, PRComponent):
            raise GasCompositionEOSError("invalid_component", "components", row, 'a PRComponent')
        _text(row.name, "name")
        _text(row.source, "source")
        if row.name in names:
            raise GasCompositionEOSError("duplicate_component", "name", row.name, 'a unique component name')
        names.add(row.name)
        if row.species_class not in ("hydrocarbon", "CO2", "H2S", "N2"):
            raise GasCompositionEOSError(
                "unsupported_species", "species_class", row.species_class,
                'hydrocarbon, CO2, H2S or N2, matching the species name where applicable',
            )
        if row.name in ("CO2", "H2S", "N2") and row.name != row.species_class:
            raise GasCompositionEOSError(
                "species_mismatch", "species_class", row.species_class,
                'hydrocarbon, CO2, H2S or N2, matching the species name where applicable',
            )
        y, tc, pc, w = (_number(getattr(row, f), f) for f in (
            "mole_fraction", "critical_temperature_k", "critical_pressure_kpa", "acentric_factor"))
        for field, value, valid, expected in (
                ("mole_fraction", y, 0.0 <= y <= 1.0, 'from 0 to 1, inclusive'),
                ("critical_temperature_k", tc, tc > 0.0, 'greater than 0'),
                ("critical_pressure_kpa", pc, pc > 0.0, 'greater than 0'),
                ("acentric_factor", w, -0.5 <= w <= 0.5, 'from -0.5 to 0.5, inclusive')):
            if not valid:
                raise GasCompositionEOSError(
                    "invalid_domain", f"{row.name}.{field}", value, expected)
        checked.append(PRComponent(row.name, row.species_class, y, tc, pc, w, row.source))
    checked.sort(key=lambda r: r.name)
    total = math.fsum(r.mole_fraction for r in checked)
    if total != 1.0:
        raise GasCompositionEOSError("sum_not_one", "mole_fraction", total, "exactly 1")
    by_pair = {}
    for pair in pairs:
        if not isinstance(pair, PRInteraction):
            raise GasCompositionEOSError("invalid_interaction", "interactions", pair, 'a PRInteraction')
        _text(pair.component_1, "component_1")
        _text(pair.component_2, "component_2")
        _text(pair.source, "interaction_source")
        if (pair.component_1 not in names or pair.component_2 not in names
                or pair.component_1 == pair.component_2):
            raise GasCompositionEOSError(
                "invalid_pair", "interactions", pair,
                'two distinct names in components',
            )
        key = tuple(sorted((pair.component_1, pair.component_2)))
        if key in by_pair:
            raise GasCompositionEOSError("duplicate_pair", "interactions", key, 'a unique component pair')
        k = _number(pair.kij, "kij")
        if not -1.0 <= k <= 1.0:
            raise GasCompositionEOSError("invalid_domain", "kij", k, 'from -1.0 to 1.0, inclusive')
        by_pair[key] = PRInteraction(*key, k, pair.source)
    missing = [pair for pair in combinations(sorted(names), 2) if pair not in by_pair]
    if missing:
        listed = ", ".join(f"{first}/{second}" for first, second in missing[:5])
        raise GasCompositionEOSError(
            "missing_pair", "interactions", len(by_pair),
            f'exactly {len(rows) * (len(rows) - 1) // 2} interactions, zeros included; '
            f'missing kij for {listed}' + (' and others' if len(missing) > 5 else ''),
        )
    # Dimensionless component parameters cancel R before mixing.
    try:
        aa, bb = [], []
        for row in checked:
            tr = temperature / row.critical_temperature_k
            pr = pressure / row.critical_pressure_kpa
            kappa = 0.37464+1.54226*row.acentric_factor-0.26992*row.acentric_factor**2
            alpha_root = 1.0+kappa*(1.0-math.sqrt(tr))
            if not (0.2 <= tr <= 5.0 and alpha_root > 0.0):
                raise GasCompositionEOSError(
                    "invalid_domain", "component_reduced_temperature", tr,
                    'from 0.2 to 5, inclusive, with positive alpha root',
                )
            aa.append(0.45724*pr*(alpha_root/tr)**2)
            bb.append(0.07780*pr/tr)
        a = math.fsum(ri.mole_fraction*rj.mole_fraction*math.sqrt(aa[i])*math.sqrt(aa[j])*
                      (1.0 if i == j else 1.0-by_pair[tuple(sorted((ri.name, rj.name)))].kij)
                      for i, ri in enumerate(checked) for j, rj in enumerate(checked))
        b = math.fsum(r.mole_fraction*bi for r, bi in zip(checked, bb))
        if not (1e-5 <= a <= 5.0 and 1e-5 <= b <= 0.5):
            raise GasCompositionEOSError(
                "invalid_domain", "reduced_parameters", (a, b),
                'A from 1e-5 to 5 and B from 1e-5 to 0.5',
            )
        z, policy = _gas_root(a, b)
        # R = 8.31446261815324 J/(mol K), exact 2019 SI k_B*N_A.
        volume = z * 0.00831446261815324 * temperature / pressure
        if not math.isfinite(volume) or volume <= 0.0:
            raise GasCompositionEOSError(
                "numerical_failure", "molar_volume", volume,
                'finite and greater than 0', unit="m³/mol"
            )
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        if isinstance(exc, GasCompositionEOSError):
            raise
        raise GasCompositionEOSError(
            "numerical_failure", "state", (pressure, temperature),
            'a representable gas state in kPa and K',
        ) from None
    return PRGasVolume(tuple(checked), tuple(by_pair[k] for k in sorted(by_pair)),
                       pressure, temperature, a, b, z, volume, policy)
