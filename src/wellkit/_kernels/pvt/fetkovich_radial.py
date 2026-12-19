"""Unified verified instantaneous radial contract, 0.01 <= t_D <= 1e6.

The split at t_D=1 selects numerical evaluators of the same physical solution.
It does not identify a physical flow regime or provide Wd/initial accumulation.
"""
from fractions import Fraction
from math import isfinite

from .fetkovich_transient import TransientError, RadialScales, PhysicalRate
from .fetkovich_transient import radial_rate as _later_rate
from .fetkovich_early_radial import early_radial_rate as _early_rate

__all__ = ['radial_rate', 'physical_rate']


def _number(value):
    if type(value) not in (int, float):
        raise TransientError('invalid_number')
    try:
        out = float(value)
    except OverflowError:
        raise TransientError('invalid_number') from None
    if not isfinite(out):
        raise TransientError('invalid_number')
    return out


def radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000):
    """Instantaneous q_D on [0.01,1e6]; t_D=1 uses the #83 evaluator.

    Returns the unchanged public RadialRate type and quadrature-only estimate.
    No extrapolation, blending, rate mean or physical regime inference.
    """
    t = _number(t_d)
    if not .01 <= t <= 1e6:
        raise TransientError('outside_time_domain')
    evaluator = _early_rate if t < 1 else _later_rate
    return evaluator(t, relative_tolerance=relative_tolerance,
                     max_evaluations=max_evaluations)


def physical_rate(scales, elapsed_s, *, relative_tolerance=1e-8,
                  max_evaluations=20000):
    """Forward SI scaling via the existing validated RadialScales contract."""
    if not isinstance(scales, RadialScales):
        raise TransientError('invalid_scales')
    elapsed = _number(elapsed_s)
    if elapsed <= 0:
        raise TransientError('positive_required')
    try:
        t_d = float(Fraction(elapsed)/Fraction(scales.time_scale_s))
        radial = radial_rate(t_d, relative_tolerance=relative_tolerance,
                             max_evaluations=max_evaluations)
        rate = float(Fraction(radial.q_d)*Fraction(scales.surface_rate_scale_m3_s))
    except OverflowError:
        raise TransientError('numeric_range') from None
    if not isfinite(rate) or rate <= 0:
        raise TransientError('numeric_range')
    return PhysicalRate(elapsed, radial, rate)
