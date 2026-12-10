"""Petroleum engineering methods built from public sources."""
from importlib.metadata import PackageNotFoundError, version as _version

from ._errors import WellkitError

try:
    __version__ = _version("wellkit")
except PackageNotFoundError:  # running from a source tree without installation
    __version__ = "0+unknown"

__all__ = ["WellkitError", "__version__"]
