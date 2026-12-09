"""Cellwise subtraction of explicitly aligned regular grids."""
from .subtract_aligned import GridError, subtract_aligned
from .resample import resample_bilinear

__all__ = ["GridError", "subtract_aligned", "resample_bilinear"]
