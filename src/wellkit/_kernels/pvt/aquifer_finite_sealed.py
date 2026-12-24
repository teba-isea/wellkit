"""Dimensionless radial diffusion on 1<r<R with a sealed exterior.

Separate pressure-step cumulative influx and constant-rate pressure-drop modes.
Standard-library finite volumes and converged spectral evaluation; no other
boundary or dimensional-unit conversion is inferred.
"""
from ..._errors import _ValueRejection, _number_text
from dataclasses import dataclass
from functools import lru_cache
from math import exp, fsum, isfinite, log, log1p, sqrt
from ..._validation import _each

__all__ = ['SealedAnnulusError', 'SealedAnnulusSample', 'SealedAnnulusResult',
           'sealed_annulus_response']


class SealedAnnulusError(_ValueRejection):
    """Rejected domain or unfinished numerical solve, with a stable code."""


def _number(value, field):
    if type(value) not in (int, float):
        raise SealedAnnulusError(
            "invalid_number", field, value,
            "a finite real number",
            unit="dimensionless",
        )
    try:
        value = float(value)
    except OverflowError as exc:
        raise SealedAnnulusError(
            "invalid_number", field, value,
            "a finite real number",
            unit="dimensionless",
        ) from exc
    if not isfinite(value):
        raise SealedAnnulusError(
            "invalid_number", field, value,
            "a finite real number",
            unit="dimensionless",
        )
    return value


@dataclass(frozen=True)
class SealedAnnulusSample:
    time_D: float
    response_D: float
    mean_drawdown_D: float


@dataclass(frozen=True)
class SealedAnnulusResult:
    radius_ratio: float
    mode: str
    quantity: str
    capacity_D: float
    rate_late_slope_D: float
    rate_late_intercept_D: float
    samples: tuple[SealedAnnulusSample, ...]
    cells: int
    modes: int
    mesh_change_D: float
    spectral_tail_bound_D: float


def _mesh(radius, cells, mode):
    dr = (radius-1)/cells
    centers = [1+(i+.5)*dr for i in range(cells)]
    masses = [dr*r for r in centers]
    conductances = [1/log1p(dr/centers[i]) for i in range(cells-1)]
    left = 1/log1p(dr/2) if mode == 'pressure_step' else 0.
    diagonal = [((left if i == 0 else conductances[i-1])+
                 (conductances[i] if i < cells-1 else 0))/masses[i]
                for i in range(cells)]
    off = [-conductances[i]/sqrt(masses[i]*masses[i+1])
           for i in range(cells-1)]
    return masses, conductances, left, diagonal, off


def _eigenpair(masses, conductances, left, diagonal, off, index):
    # Sturm counts bracket the indexed eigenvalue of M^-1/2 L M^-1/2.
    low = 0.
    high = max(v+(abs(off[i-1]) if i else 0)+
               (abs(off[i]) if i < len(off) else 0)
               for i, v in enumerate(diagonal))
    for _ in range(75):
        mid = (low+high)/2
        if mid == low or mid == high:
            break
        pivot = diagonal[0]-mid
        count = int(pivot < 0)
        for i in range(1, len(diagonal)):
            if abs(pivot) < 1e-280:
                pivot = -1e-280  # Limit of the Sturm pivot at an exact zero.
            pivot = diagonal[i]-mid-off[i-1]**2/pivot
            count += int(pivot < 0)
        if count <= index:
            low = mid
        else:
            high = mid
    eigenvalue = (low+high)/2

    def shoot(value):
        phi, derivative = 1., 0.
        flux, flux_derivative = left, 0.
        vector = []
        for i, mass in enumerate(masses):
            vector.append(phi)
            flux_derivative -= mass*(phi+value*derivative)
            flux -= value*mass*phi
            if i < len(conductances):
                derivative += flux_derivative/conductances[i]
                phi += flux/conductances[i]
        return flux, flux_derivative, vector

    # Conservative flux shooting refines the root without subtracting O(n^2)
    # diagonal entries. Its differentiated recurrence supplies the Newton step.
    for _ in range(6):
        flux, derivative, vector = shoot(eigenvalue)
        if not isfinite(derivative) or derivative == 0:
            raise SealedAnnulusError(
                "eigensystem_not_converged", 'derivative', derivative,
                'finite and nonzero',
            )
        correction = flux/derivative
        candidate = eigenvalue-correction
        if not isfinite(candidate) or candidate <= 0 or abs(correction) > 1e-5*max(1, eigenvalue):
            raise SealedAnnulusError(
                "eigensystem_not_converged", 'eigenvalue', candidate,
                f'finite and positive with correction at most {_number_text(1e-5*max(1,eigenvalue))}',
            )
        eigenvalue = candidate
        if abs(correction) <= 2e-14*max(1, eigenvalue):
            break
    flux, derivative, vector = shoot(eigenvalue)
    if not isfinite(flux) or derivative == 0 or abs(flux/derivative) > 1e-11*max(1, eigenvalue):
        raise SealedAnnulusError(
            "eigensystem_not_converged", 'eigenvalue', eigenvalue,
            f'finite flux and correction at most {_number_text(1e-11*max(1,eigenvalue))}',
        )
    norm = sqrt(fsum(mass*v*v for mass, v in zip(masses, vector)))
    if not isfinite(norm) or norm == 0:
        raise SealedAnnulusError(
            "eigensystem_not_converged", 'eigenvector_norm', norm,
            'finite and nonzero',
        )
    normalized = tuple(v/norm for v in vector)
    residuals = []
    for i, (mass, phi) in enumerate(zip(masses, normalized)):
        net = left*phi if i == 0 else conductances[i-1]*(phi-normalized[i-1])
        if i < len(conductances):
            net += conductances[i]*(phi-normalized[i+1])
        residuals.append((net-eigenvalue*mass*phi)/sqrt(mass))
    residual = sqrt(fsum(x*x for x in residuals))
    if not isfinite(residual) or residual > 1e-7*max(1, eigenvalue):
        raise SealedAnnulusError(
            "eigensystem_not_converged", 'residual', residual,
            f'finite and at most {_number_text(1e-7*max(1,eigenvalue))}',
        )
    return eigenvalue, normalized


@lru_cache(maxsize=16)
def _spectrum(radius, cells, mode, min_time, tail_target, max_modes):
    masses, conductances, left, diagonal, off = _mesh(radius, cells, mode)
    capacity = (radius*radius-1)/2
    if mode == 'constant_rate':
        profile, pressure, cumulative_mass = [], 0., 0.
        for i, mass in enumerate(masses):
            profile.append(pressure)
            cumulative_mass += mass
            if i < len(conductances):
                pressure -= (1-cumulative_mass/capacity)/conductances[i]
        intercept = (log1p((radius-1)/(2*cells))-
                     fsum(m*p for m, p in zip(masses, profile))/capacity)
        total_weight = intercept-log1p((radius-1)/(2*cells))
    else:
        intercept = capacity
        total_weight = capacity
    coefficients = []
    start = 0 if mode == 'pressure_step' else 1  # Remove the exact Neumann zero mode.
    for index in range(start, cells):
        if len(coefficients) >= max_modes:
            raise SealedAnnulusError(
                "spectral_not_converged", 'max_modes', max_modes,
                'enough modes for the requested spectral tolerance',
            )
        value, vector = _eigenpair(masses, conductances, left, diagonal, off, index)
        tail = total_weight*exp(-value*min_time)
        if tail <= tail_target:
            return intercept, tuple(coefficients), tail
        weight = (fsum(m*v for m, v in zip(masses, vector))**2
                  if mode == 'pressure_step' else vector[0]**2/value)
        coefficients.append((value, weight))
    return intercept, tuple(coefficients), 0.  # Complete finite-dimensional spectrum.


def sealed_annulus_response(times_D, *, radius_ratio, mode, atol=3e-5, rtol=1e-5,
                            max_cells=1024, max_modes=128):
    """Return a batch meeting the convergence checks or raise; no partial output.

    R in [1.5,3], t_D=0 or [0.001,100]. The exterior is always no-flow.
    pressure_step: unit interior drawdown -> cumulative_influx_D (Wd).
    constant_rate: unit inward rate -> pressure_drop_D at r=1.
    Mesh-change acceptance is an empirical convergence estimate, not a rigorous
    continuum error bound; the spectral tail bound applies to each finite mesh.
    """
    radius = _number(radius_ratio, "radius_ratio")
    if not 1.5 <= radius <= 3:
        raise SealedAnnulusError(
            "invalid_domain", 'radius_ratio', radius,
            'from 1.5 to 3, inclusive',
            unit='dimensionless',
        )
    if mode not in ('pressure_step', 'constant_rate'):
        raise SealedAnnulusError(
            "unsupported_inner_boundary", 'inner_boundary', mode,
            'pressure_step or constant_rate',
        )
    atol = _number(atol, "absolute_tolerance")
    rtol = _number(rtol, "relative_tolerance")
    if not 1e-10 <= atol <= 1e-3:
        raise SealedAnnulusError(
            "invalid_tolerance", 'absolute_tolerance', atol,
            'from 1e-10 to 1e-3, inclusive',
            unit='dimensionless',
        )
    if not 0 <= rtol <= 1e-3:
        raise SealedAnnulusError(
            "invalid_tolerance", "relative_tolerance", rtol,
            "from 0 to 1e-3, inclusive",
            unit="dimensionless",
        )
    if type(max_cells) is not int or max_cells not in (128, 256, 512, 1024):
        raise SealedAnnulusError("invalid_budget", 'max_cells', max_cells, 'one of 128, 256, 512, 1024')
    if type(max_modes) is not int or not 1 <= max_modes <= 128:
        raise SealedAnnulusError(
            "invalid_budget", 'max_modes', max_modes,
            'an integer from 1 to 128, inclusive',
        )
    times = _each(times_D, "times_d", lambda t: _number(t, "times_d"))
    time = next((t for t in times if t != 0 and not .001 <= t <= 100), None)
    if time is not None:
        raise SealedAnnulusError(
            "invalid_domain", 'times_d', time,
            '0 or from 0.001 to 100, inclusive',
            unit='dimensionless',
        )
    capacity = (radius*radius-1)/2
    A = radius*radius-1
    late_intercept = radius**4*log(radius)/(A*A)-(3*radius*radius-1)/(4*A)
    quantity = 'cumulative_influx_D' if mode == 'pressure_step' else 'pressure_drop_D'
    if not any(times):
        return SealedAnnulusResult(radius, mode, quantity, capacity, 1/capacity,
                                   late_intercept, tuple(SealedAnnulusSample(t, 0., 0.) for t in times),
                                   0, 0, 0., 0.)
    min_time = min(t for t in times if t > 0)
    previous = previous_delta = None
    previous_tail = 0.
    for cells in (32, 64, 128, 256, 512, 1024):
        intercept, coefficients, tail = _spectrum(radius, cells, mode, min_time, .05*atol, max_modes)
        values = tuple(0. if t == 0 else
                       (capacity if mode == 'pressure_step' else t/capacity+intercept)-
                       fsum(weight*exp(-value*t) for value, weight in coefficients)
                       for t in times)
        if any(not isfinite(v) or v < 0 or
               (mode == 'pressure_step' and v > capacity) for v in values):
            raise SealedAnnulusError(
                "eigensystem_not_converged", 'samples', values,
                f'finite and nonnegative, at most {_number_text(capacity)} for pressure_step',
                unit='dimensionless',
            )
        if previous is not None:
            delta = tuple(abs(a-b) for a, b in zip(values, previous))
            limits = tuple(atol+rtol*abs(v) for v in values)
            if previous_delta is not None and all(
                    d+tail+previous_tail <= limit and d <= .6*old+.05*limit
                    for d, old, limit in zip(delta, previous_delta, limits)):
                samples = tuple(SealedAnnulusSample(t, v,
                                v/capacity if mode == 'pressure_step' else t/capacity)
                                for t, v in zip(times, values))
                return SealedAnnulusResult(radius, mode, quantity, capacity, 1/capacity,
                                           late_intercept, samples, cells, len(coefficients),
                                           max(delta, default=0.), tail)
            previous_delta = delta
        previous, previous_tail = values, tail
        if cells >= max_cells:
            break
    raise SealedAnnulusError(
        "mesh_not_converged", 'max_cells', max_cells,
        f'enough cells to meet absolute_tolerance={_number_text(atol)} and '
        f'relative_tolerance={_number_text(rtol)}',
    )
