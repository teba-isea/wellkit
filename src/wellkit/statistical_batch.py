"""Removed. Importing this module says what to use."""

from ._removed import NAMES as _NAMES

raise ImportError(f"wellkit.statistical_batch was removed. Use {_NAMES['statistical_batch.forecast_batch']}",
                  name=__name__)
