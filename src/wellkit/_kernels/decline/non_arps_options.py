"""Physical parameter bounds for Duong, SEPD and PLE fits."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, kw_only=True)
class _RateOptions:
    rate_bounds_bbl_day: tuple[float, float]
    method: str = "ordinary"
    loss_scale_bbl_day: float | None = None
    max_nfev: int = 500


@dataclass(frozen=True, kw_only=True)
class DuongFitOptions(_RateOptions):
    """Bounds for the instantaneous anchor rate and Duong shape coefficients."""

    anchor: date
    a_bounds: tuple[float, float]
    m_bounds: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class SEPDFitOptions(_RateOptions):
    """Bounds for initial rate, characteristic time and stretched exponent."""

    tau_bounds_days: tuple[float, float]
    n_bounds: tuple[float, float]


@dataclass(frozen=True, kw_only=True)
class PLEFitOptions(_RateOptions):
    """Bounds for initial rate, power and terminal decline, and exponent."""

    d_hat_bounds_per_day_n: tuple[float, float]
    d_infinity_bounds_per_day: tuple[float, float]
    n_bounds: tuple[float, float]


OPTIONS = (DuongFitOptions, SEPDFitOptions, PLEFitOptions)
NonArpsRateOptions = DuongFitOptions | SEPDFitOptions | PLEFitOptions
