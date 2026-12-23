"""Unified verified instantaneous radial contract, 0.01 <= t_D <= 1e6.

The split at t_D=1 selects numerical evaluators of the same physical solution.
It does not identify a physical flow regime or provide Wd/initial accumulation.
"""
from fractions import Fraction

from .fetkovich_transient import (TransientError, RadialScales, RadialSurfaceRate, _number,
                                 _positive, _result)
from .fetkovich_transient import radial_rate as _later_rate
from .fetkovich_early_radial import early_radial_rate as _early_rate

__all__ = ['radial_rate', 'physical_rate']


def radial_rate(t_d, *, relative_tolerance=1e-8, max_evaluations=20000):
    """Instantaneous q_D on [0.01,1e6]; t_D=1 uses the #83 evaluator.

    Returns the public RadialRate type and quadrature-only estimate.
    No extrapolation, blending, rate mean or physical regime inference.
    """
    t = _number(t_d, 'time_d')
    if not .01 <= t <= 1e6:
        raise TransientError('invalid_domain', 'time_d', t, 'from 0.01 to 1e6, inclusive',
                             unit='dimensionless')
    evaluator = _early_rate if t < 1 else _later_rate
    return evaluator(t, relative_tolerance=relative_tolerance,
                     max_evaluations=max_evaluations)


def physical_rate(scales, elapsed_s, *, relative_tolerance=1e-8,
                  max_evaluations=20000):
    """Forward SI scaling via the validated RadialScales contract."""
    if not isinstance(scales, RadialScales):
        raise TransientError('invalid_scales', 'scales', scales, 'a RadialScales record', unit='')
    elapsed = _positive(elapsed_s, 'elapsed_s', 's')
    t_d = Fraction(elapsed)/Fraction(scales.time_scale_s)
    try:
        t_d = float(t_d)
    except OverflowError:
        t_d = float('inf')
    if not .01 <= t_d <= 1e6:
        raise TransientError(
            'invalid_domain', 'elapsed_s', elapsed,
            f'from {.01*scales.time_scale_s!r} to {1e6*scales.time_scale_s!r} s for these scales '
            f'(t_D from 0.01 to 1e6; this time gives t_D = {t_d!r})', unit='s')
    radial = radial_rate(t_d, relative_tolerance=relative_tolerance,
                         max_evaluations=max_evaluations)
    rate = _result(Fraction(radial.rate_d)*Fraction(scales.surface_rate_scale_m3_s),
                   'surface_rate_m3_s')
    return RadialSurfaceRate(elapsed, radial, rate)
